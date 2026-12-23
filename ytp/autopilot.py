"""Autopilot: the hourly heartbeat (Windows Task Scheduler runs `python -m ytp autopilot tick`).

Each tick, in order, and only when autopilot is on and nothing is paused:
  1. refresh data: the cloud's market scan, and our channel's analytics when connected
  2. start a new video if the weekly budget allows and nothing else is mid-work
  3. run the agents; when research finishes, pick its top-ranked topic (in the focus category)
     and run again so the writer and fact-checker start on it straight away
Nothing is ever published: uploads still need the owner's approval.
"""
from __future__ import annotations

import json
import logging
import os
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .config import Settings
from .db import DB
from .states import State

log = logging.getLogger("ytp")
TASK_NAME = "MoonHeart autopilot"
DEFAULTS = {"enabled": False, "focus": None, "per_week": 2, "auto_pick": True, "require_note": False,
            "max_waiting": 2}


# ---------------------------------------------------------------- settings
def _file(s: Settings) -> Path:
    return s.root / "data" / "autopilot.json"


def load(s: Settings) -> dict:
    try:
        cfg = json.loads(_file(s).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        cfg = {}
    return {**DEFAULTS, **cfg}


def save(s: Settings, patch: dict) -> dict:
    from .intel.taxonomy import LABELS
    cfg = load(s)
    if "enabled" in patch:
        cfg["enabled"] = bool(patch["enabled"])
    if "focus" in patch:
        f = patch["focus"] or None
        if f is not None and f not in LABELS:
            raise ValueError(f"unknown category {f!r}")
        cfg["focus"] = f
    if "per_week" in patch:
        n = int(patch["per_week"])
        if not 1 <= n <= 14:
            raise ValueError("videos per week must be 1-14")
        cfg["per_week"] = n
    if "max_waiting" in patch:
        n = int(patch["max_waiting"])
        if not 1 <= n <= 10:
            raise ValueError("finished Shorts waiting for you must be 1-10")
        cfg["max_waiting"] = n
    for k in ("auto_pick", "require_note"):
        if k in patch:
            cfg[k] = bool(patch[k])
    _file(s).parent.mkdir(parents=True, exist_ok=True)
    _file(s).write_text(json.dumps(cfg, indent=1), encoding="utf-8")
    return cfg


def focus(s: Settings) -> str | None:
    return load(s).get("focus")


# ---------------------------------------------------------------- activity log (shown on the dashboard)
def _log_file(s: Settings) -> Path:
    return s.root / "data" / "autopilot_log.jsonl"


def record(s: Settings, entry: dict) -> None:
    p = _log_file(s)
    p.parent.mkdir(parents=True, exist_ok=True)
    lines = p.read_text(encoding="utf-8").splitlines()[-199:] if p.exists() else []
    lines.append(json.dumps(entry, ensure_ascii=False))
    p.write_text("\n".join(lines) + "\n", encoding="utf-8")


def history(s: Settings, n: int = 30) -> list[dict]:
    p = _log_file(s)
    if not p.exists():
        return []
    out = []
    for line in p.read_text(encoding="utf-8").splitlines()[-n:]:
        try:
            out.append(json.loads(line))
        except ValueError:
            continue
    return list(reversed(out))


# ---------------------------------------------------------------- lock (one tick at a time)
def _lock(s: Settings) -> Path:
    return s.root / "data" / "autopilot.lock"


def _acquire(s: Settings) -> bool:
    p = _lock(s)
    if p.exists():
        try:
            age = datetime.now().timestamp() - p.stat().st_mtime
        except OSError:
            age = 0
        if age < 3 * 3600:          # a tick can take a while (LLM work); a stale lock expires
            return False
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(str(os.getpid()))
    return True


def _release(s: Settings) -> None:
    _lock(s).unlink(missing_ok=True)


# ---------------------------------------------------------------- decisions
def started_this_week(db: DB) -> int:
    cutoff = (datetime.now(timezone.utc) - timedelta(days=7)).isoformat(timespec="seconds")
    return sum(1 for j in db.list_jobs() if j.created_at >= cutoff and j.state != State.REJECTED)


def busy_job(s: Settings, db: DB, ctx=None) -> str | None:
    """A job an active agent can still work on (so a new one should wait). A job parked until an agent
    that is not built yet (e.g. the video editor) does not hold up the next video."""
    from .agents import agents_for_phase
    active = agents_for_phase(s.phase)
    for j in db.list_jobs():
        if j.state in (State.MEASURED, State.REJECTED, State.FAILED) or j.state not in active:
            continue
        if ctx is not None and any("next agent to be built" in b for b in active[j.state].blockers(j, ctx)):
            continue
        return j.id
    return None


def auto_pick(s: Settings, db: DB) -> list[str]:
    """Pick the top-ranked topic for every finished research list nobody has picked from."""
    from .dashboard import views
    picked = []
    for j in db.list_jobs({State.RESEARCHED}):
        if j.data.get("chosen_topic"):
            continue
        p = s.jobs_dir / j.id / "topics.json"
        if not p.exists():
            continue
        topics = json.loads(p.read_text(encoding="utf-8")).get("topics", [])
        f = focus(s)
        order = [i for i, t in enumerate(topics, 1) if not f or t.get("category") == f]
        if not order:   # nothing in the focus: research again instead of making an off-focus video
            views.discard(s, db, j.id, f"autopilot: no topic in the focus category {f}")
            picked.append(f"discarded a list with no {f} topic; researching again")
            continue
        result = views.pick(s, db, j.id, order[0], "picked by autopilot: top-ranked topic"
                            + (f" in {f}" if f else ""))
        picked.append(result)
    return picked


def tick(s: Settings, db: DB, runner=None) -> dict:
    cfg = load(s)
    entry = {"at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "did": []}
    if not cfg["enabled"]:
        entry["did"].append("autopilot is off")
        return entry
    if s.pause_file.exists():
        entry["did"].append("pipeline is paused: nothing ran")
        record(s, entry)
        return entry
    if not _acquire(s):
        entry["did"].append("the previous hour's work is still running")
        record(s, entry)
        return entry
    try:
        from .intel import run as irun
        try:
            entry["did"].append("market data: " + irun.pull(s.root, s.intel_dir))
        except Exception as e:  # offline: work with what we have
            entry["did"].append(f"market data: not refreshed ({e.__class__.__name__})")
        from .youtube import auth as yauth
        if yauth.status(s)["token_file"]:
            try:
                from .youtube.sync import sync
                sync(s)
                entry["did"].append("channel analytics refreshed")
            except Exception as e:
                entry["did"].append(f"channel analytics: not refreshed ({str(e)[:120]})")

        from .llm import ClaudeRunner, find_claude
        from .orchestrator import Orchestrator
        if runner is None:
            exe = find_claude(s.claude_bin)
            if not exe:
                entry["did"].append("Claude Code not found: set CLAUDE_BIN in .env")
                return entry
            runner = ClaudeRunner(exe, model=s.claude_model, timeout_s=s.llm_timeout_s)
        orch = Orchestrator(s, db, runner)
        busy = busy_job(s, db, orch.ctx)
        n = started_this_week(db)
        if orch.limited_until() is not None:
            entry["did"].append("Claude usage limit: waiting for it to reset")
        elif busy is None and n < cfg["per_week"]:
            job = orch.new_job()
            entry["did"].append(f"started a new video ({n + 1} of {cfg['per_week']} this week)")
        elif busy is None:
            entry["did"].append(f"weekly limit reached ({n} of {cfg['per_week']}); no new video")
        rep = orch.run(auto_new=False)
        entry["did"] += rep.progressed + [f"FAILED {x}" for x in rep.failed]
        if cfg["auto_pick"] and not rep.stopped:
            picked = auto_pick(s, db)
            for t in picked:
                entry["did"].append(f"picked topic: {t}")
            if picked:
                rep2 = Orchestrator(s, db, runner).run(auto_new=False)
                entry["did"] += rep2.progressed + [f"FAILED {x}" for x in rep2.failed]
                rep = rep2
        if rep.stopped:
            entry["did"].append(rep.stopped)
        entry["waiting"] = rep.waiting[:10]
    finally:
        _release(s)
    record(s, entry)
    return entry


# ---------------------------------------------------------------- Windows Task Scheduler
def install(s: Settings) -> str:
    """Hourly task for this Windows user; runs even after a missed hour (laptop asleep), no console window."""
    if sys.platform != "win32":
        raise RuntimeError("automatic install is for Windows; use cron elsewhere")
    pyw = Path(sys.executable).with_name("pythonw.exe")
    exe = pyw if pyw.exists() else Path(sys.executable)
    ps = (
        f"$a = New-ScheduledTaskAction -Execute '{exe}' -Argument '-m ytp autopilot tick' -WorkingDirectory '{s.root}';"
        "$t = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(2) -RepetitionInterval (New-TimeSpan -Hours 1);"
        "$o = New-ScheduledTaskSettingsSet -StartWhenAvailable -DontStopIfGoingOnBatteries -AllowStartIfOnBatteries "
        "-ExecutionTimeLimit (New-TimeSpan -Hours 3) -MultipleInstances IgnoreNew;"
        f"Register-ScheduledTask -TaskName '{TASK_NAME}' -Action $a -Trigger $t -Settings $o "
        "-Description 'MoonHeart pipeline: hourly autopilot tick' -Force | Out-Null; 'ok'"
    )
    r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", ps],
                       capture_output=True, text=True, timeout=60, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if r.returncode != 0 or "ok" not in r.stdout:
        raise RuntimeError((r.stderr or r.stdout).strip()[-400:])
    return f"installed: '{TASK_NAME}' runs every hour"


def uninstall() -> str:
    r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command",
                        f"Unregister-ScheduledTask -TaskName '{TASK_NAME}' -Confirm:$false; 'ok'"],
                       capture_output=True, text=True, timeout=60, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    return "removed" if "ok" in r.stdout else (r.stderr or "not installed").strip()[-300:]


def installed() -> bool:
    if sys.platform != "win32":
        return False
    r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command",
                        f"if (Get-ScheduledTask -TaskName '{TASK_NAME}' -ErrorAction SilentlyContinue) {{ 'yes' }}"],
                       capture_output=True, text=True, timeout=30, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    return "yes" in r.stdout
