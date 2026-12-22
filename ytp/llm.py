"""Headless `claude -p` runner on the owner's subscription.

Safety rules enforced here:
- ANTHROPIC_API_KEY / auth tokens are stripped from the child env (no API billing).
- Each call gets only the tools named by the agent; no shell, no file writes, no MCP servers.
- Runs in an empty temp dir so no project CLAUDE.md or files are visible.
- A usage limit raises UsageLimitReached so the orchestrator can stop cleanly and resume later.
- Flags are taken from `claude --help` at runtime, never assumed.
"""
from __future__ import annotations

import base64
import json
import os
import re
import shutil
import subprocess
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol

STRIP_ENV = (
    "ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_BASE_URL",
    "CLAUDE_CODE_USE_BEDROCK", "CLAUDE_CODE_USE_VERTEX", "AWS_BEARER_TOKEN_BEDROCK",
)
# Tools an agent may never receive, whatever it asks for.
FORBIDDEN_TOOLS = {"Bash", "PowerShell", "Write", "Edit", "MultiEdit", "NotebookEdit", "Task", "Agent"}
DENY_LIST = sorted(FORBIDDEN_TOOLS | {"Read", "Glob", "Grep", "KillShell", "BashOutput"})

LIMIT_RE = re.compile(r"usage limit|limit reached|limit will reset|out of (extra )?usage|5-hour limit|weekly limit",
                      re.I)
TRANSIENT_RE = re.compile(r"overloaded|529|ECONNRESET|ETIMEDOUT|network error|503|502", re.I)


class LLMError(Exception):
    pass


class UsageLimitReached(LLMError):
    def __init__(self, msg: str, reset_epoch: int | None = None):
        super().__init__(msg)
        self.reset_epoch = reset_epoch


class TransientLLMError(LLMError):
    pass


@dataclass
class LLMResult:
    text: str
    session_id: str | None = None
    raw: dict[str, Any] = field(default_factory=dict)


class Runner(Protocol):
    def run(self, prompt: str, *, tools: list[str], max_turns: int,
            resume: str | None = None, images: list[Path] | None = None) -> LLMResult: ...


IMAGE_TYPES = {b"\xff\xd8\xff": "image/jpeg", b"\x89PNG": "image/png", b"RIFF": "image/webp"}


def image_message(prompt: str, images: list[Path]) -> str:
    """One stream-json user turn carrying the images inline, so the model sees them with NO file tool."""
    content: list[dict] = []
    for p in images:
        data = Path(p).read_bytes()
        mt = next((t for magic, t in IMAGE_TYPES.items() if data.startswith(magic)), None)
        if mt is None:
            raise LLMError(f"not an image: {Path(p).name}")
        content.append({"type": "image", "source": {"type": "base64", "media_type": mt,
                                                    "data": base64.b64encode(data).decode()}})
    content.append({"type": "text", "text": prompt})
    return json.dumps({"type": "user", "message": {"role": "user", "content": content}}) + "\n"


def clean_env() -> dict[str, str]:
    env = {k: v for k, v in os.environ.items() if k.upper() not in STRIP_ENV}
    return env


# Windows: give console programs a hidden console. Without one, `claude -p` exits with code 129 when the
# pipeline runs from the hourly scheduled task (windowless pythonw).
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def find_claude(explicit: str | None = None) -> str | None:
    if explicit:
        return explicit if os.path.exists(explicit) or shutil.which(explicit) else None
    return shutil.which("claude")


class ClaudeRunner:
    def __init__(self, exe: str, model: str | None = None, timeout_s: int = 1200):
        self.exe = exe
        self.model = model
        self.timeout_s = timeout_s
        self._help: str | None = None

    # -- flag discovery
    def help_text(self) -> str:
        if self._help is None:
            p = subprocess.run([self.exe, "--help"], capture_output=True, text=True, encoding="utf-8",
                               errors="replace", env=clean_env(), timeout=60,
                               stdin=subprocess.DEVNULL, creationflags=NO_WINDOW)
            self._help = (p.stdout or "") + (p.stderr or "")
        return self._help

    def supports(self, flag: str) -> bool:
        return re.search(rf"(^|\s){re.escape(flag)}([\s,=<]|$)", self.help_text(), re.M) is not None

    def required_flags_missing(self) -> list[str]:
        return [f for f in ("--print", "--output-format", "--allowedTools") if not self.supports(f)]

    # -- command
    def build_cmd(self, tools: list[str], max_turns: int, resume: str | None, images: bool = False) -> list[str]:
        bad = FORBIDDEN_TOOLS.intersection(tools)
        if bad:
            raise LLMError(f"agent asked for forbidden tools: {sorted(bad)}")
        if images:   # pictures travel inside the prompt itself (stream-json), never through a file tool
            if not self.supports("--input-format"):
                raise LLMError("this claude version cannot take images in headless mode")
            cmd = [self.exe, "-p", "--input-format", "stream-json", "--output-format", "stream-json", "--verbose"]
        else:
            cmd = [self.exe, "-p", "--output-format", "json"]
        if self.supports("--tools"):                       # restricts the tool set itself
            cmd += ["--tools", ",".join(tools)]
        cmd += ["--allowedTools", ",".join(tools) if tools else ""]
        if self.supports("--disallowedTools"):
            cmd += ["--disallowedTools", ",".join(t for t in DENY_LIST if t not in tools)]
        if self.supports("--strict-mcp-config") and self.supports("--mcp-config"):
            cmd += ["--strict-mcp-config", "--mcp-config", '{"mcpServers":{}}']
        if self.supports("--max-turns"):
            cmd += ["--max-turns", str(max_turns)]
        if self.model and self.supports("--model"):
            cmd += ["--model", self.model]
        if resume and self.supports("--resume"):
            cmd += ["--resume", resume]
        return cmd

    def run(self, prompt: str, *, tools: list[str], max_turns: int, resume: str | None = None,
            images: list[Path] | None = None) -> LLMResult:
        cmd = self.build_cmd(tools, max_turns, resume, images=bool(images))
        stdin = image_message(prompt, images) if images else prompt
        with tempfile.TemporaryDirectory(prefix="ytp-llm-") as cwd:
            try:
                p = subprocess.run(cmd, input=stdin, capture_output=True, text=True, encoding="utf-8",
                                   errors="replace", env=clean_env(), cwd=cwd, timeout=self.timeout_s,
                                   creationflags=NO_WINDOW)
            except subprocess.TimeoutExpired as e:
                raise TransientLLMError(f"claude timed out after {self.timeout_s}s") from e
        return parse_output(p.stdout, p.stderr, p.returncode)


def parse_output(stdout: str, stderr: str, returncode: int) -> LLMResult:
    blob = f"{stdout}\n{stderr}"
    data: dict[str, Any] = {}
    try:
        data = json.loads(stdout.strip().splitlines()[-1]) if stdout.strip() else {}
    except (json.JSONDecodeError, IndexError):
        try:
            data = json.loads(stdout)
        except json.JSONDecodeError:
            data = {}
    result_text = str(data.get("result", "")) if isinstance(data, dict) else ""
    is_error = bool(data.get("is_error")) if isinstance(data, dict) else True
    if LIMIT_RE.search(result_text if data else blob) and (is_error or returncode != 0 or not data):
        m = re.search(r"\|(\d{10})", blob)
        raise UsageLimitReached(result_text or blob[-300:], int(m.group(1)) if m else None)
    if returncode != 0 or not data or is_error:
        if TRANSIENT_RE.search(blob):
            raise TransientLLMError(blob[-500:])
        if data.get("subtype") == "error_max_turns":
            raise LLMError("agent ran out of turns before answering")
        raise LLMError(f"claude failed (rc={returncode}): {blob[-500:]}")
    return LLMResult(text=result_text, session_id=data.get("session_id"), raw=data)


def extract_json(text: str) -> Any:
    """Pull the JSON object out of the model's final message (tolerates ``` fences and prose)."""
    fence = re.search(r"```(?:json)?\s*(\{.*\})\s*```", text, re.S)
    if fence:
        return json.loads(fence.group(1))
    dec = json.JSONDecoder()
    for i, ch in enumerate(text):
        if ch == "{":
            try:
                obj, _ = dec.raw_decode(text[i:])
                return obj
            except json.JSONDecodeError:
                continue
    raise ValueError("no JSON object found in the answer")
