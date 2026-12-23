"""Settings and paths. `.env` is read into a dict, never into os.environ,
so secrets cannot leak into the `claude -p` subprocess environment."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import dotenv_values

DEFAULT_ROOT = Path(__file__).resolve().parent.parent


@dataclass
class Settings:
    root: Path
    phase: int = 1
    niche: str = "how the world works: science and technology explainers"
    channel_name: str = ""
    language: str = "en"
    claude_bin: str | None = None
    claude_model: str | None = None
    youtube_api_key: str | None = field(default=None, repr=False)
    gemini_api_key: str | None = field(default=None, repr=False)
    channel_id: str | None = None
    llm_timeout_s: int = 1200
    upload_audited: bool = False    # Google audited our API project: API uploads are no longer locked private
    media_dir: Path | None = None   # big files (footage, render work): keep it OUTSIDE OneDrive/Dropbox
    secret_values: list[str] = field(default_factory=list, repr=False)

    # ---- paths
    @property
    def db_path(self) -> Path:
        return self.root / "data" / "ytp.db"

    @property
    def jobs_dir(self) -> Path:
        return self.root / "jobs"

    @property
    def briefs_dir(self) -> Path:
        return self.root / "agents"

    @property
    def pause_file(self) -> Path:
        return self.root / "PAUSE"

    @property
    def limit_file(self) -> Path:
        return self.root / "data" / "usage_limit_until"

    @property
    def insights_file(self) -> Path:
        return self.root / "data" / "insights.json"

    @property
    def media(self) -> Path:
        """Where footage and render work live (data/ unless YTP_MEDIA_DIR is set)."""
        return self.media_dir or self.root / "data"

    @property
    def intel_dir(self) -> Path:
        return self.root / "data" / "intel"

    @property
    def log_file(self) -> Path:
        return self.root / "logs" / "pipeline.log"

    def job_dir(self, job_id: str) -> Path:
        d = self.jobs_dir / job_id
        d.mkdir(parents=True, exist_ok=True)
        return d

    def ensure_dirs(self) -> None:
        for d in ("data", "jobs", "logs", "secrets"):
            (self.root / d).mkdir(parents=True, exist_ok=True)


def load_settings(root: Path | None = None) -> Settings:
    root = Path(root or os.environ.get("YTP_ROOT") or DEFAULT_ROOT)
    env = {k: v for k, v in dotenv_values(root / ".env").items() if v is not None}
    s = Settings(
        root=root,
        phase=int(env.get("YTP_PHASE", "1")),
        niche=env.get("YTP_NICHE", Settings.niche),
        channel_name=env.get("YTP_CHANNEL_NAME", ""),
        language=env.get("YTP_LANGUAGE", "en"),
        claude_bin=env.get("CLAUDE_BIN") or None,
        claude_model=env.get("CLAUDE_MODEL") or None,
        llm_timeout_s=int(env.get("LLM_TIMEOUT_S", "1200")),
        # the cloud schedule has no .env: it passes these two as environment variables
        youtube_api_key=env.get("YOUTUBE_API_KEY") or os.environ.get("YOUTUBE_API_KEY") or None,
        channel_id=env.get("YTP_CHANNEL_ID") or os.environ.get("YTP_CHANNEL_ID") or None,
        gemini_api_key=env.get("GEMINI_API_KEY") or None,
        media_dir=Path(env["YTP_MEDIA_DIR"]) if env.get("YTP_MEDIA_DIR") else None,
        upload_audited=env.get("YTP_UPLOAD_AUDITED", "") == "1",
    )
    if s.youtube_api_key and s.youtube_api_key not in env.values():
        env["YOUTUBE_API_KEY"] = s.youtube_api_key      # so logs redact it too
    # Anything that looks secret is remembered only so logs can redact it.
    s.secret_values = [
        v for k, v in env.items()
        if v and len(v) >= 8 and any(t in k.upper() for t in ("KEY", "SECRET", "TOKEN", "PASSWORD"))
    ]
    s.ensure_dirs()
    return s
