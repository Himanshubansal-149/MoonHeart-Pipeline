"""Everything the dashboard shows, as plain JSON-able dicts. Read-only except pause/resume."""
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

from dotenv import dotenv_values

from .. import comms
from ..config import Settings
from ..db import DB
from ..youtube import auth as yauth
from ..youtube.sync import load_snapshot

TEXT_SUFFIXES = {".json", ".txt", ".md", ".srt", ".log", ".csv"}


def _rows(db: DB, sql: str, *args) -> list[dict]:
    return [dict(r) for r in db.conn.execute(sql, args).fetchall()]


def _json(v):
    try:
        return json.loads(v) if isinstance(v, str) else v
    except ValueError:
        return v


def overview(s: Settings, db: DB) -> dict:
    env = dotenv_values(s.root / ".env")
    states = {r["state"]: r["n"] for r in _rows(db, "SELECT state, COUNT(*) n FROM jobs GROUP BY state")}
    last_run = _rows(db, "SELECT * FROM agent_runs ORDER BY id DESC LIMIT 1")
    open_owner = db.conn.execute(
        "SELECT COUNT(*) FROM messages WHERE recipient='owner' AND resolved_at IS NULL").fetchone()[0]
    snap = load_snapshot(s) or {}
    stats = (snap.get("channel") or {}).get("statistics", {})
    limit = s.limit_file.read_text(encoding="utf-8").strip() if s.limit_file.exists() else None
    return {
        "channel": {"name": s.channel_name, "handle": env.get("YTP_CHANNEL_HANDLE"),
                    "id": env.get("YTP_CHANNEL_ID"), "niche": s.niche, "languages": s.language},
        "pipeline": {"phase": s.phase, "paused": s.pause_file.exists(),
                     "usage_limit_until": _epoch(limit), "jobs_by_state": states,
                     "jobs_total": sum(states.values()), "owner_messages_open": open_owner,
                     "last_run": last_run[0] if last_run else None,
                     "llm_model": s.claude_model or "default (subscription)"},
        "youtube": {**yauth.status(s), "synced_at": snap.get("synced_at"),
                    "subscribers": stats.get("subscriberCount"), "views": stats.get("viewCount"),
                    "videos": stats.get("videoCount"), "errors": snap.get("errors") or {}},
    }


def _epoch(v: str | None):
    if not v:
        return None
    try:
        return datetime.fromtimestamp(int(float(v))).isoformat(timespec="minutes")
    except ValueError:
        return v


def youtube(s: Settings) -> dict:
    return {"status": yauth.status(s), "snapshot": load_snapshot(s)}


def jobs(db: DB) -> list[dict]:
    out = []
    for r in _rows(db, "SELECT * FROM jobs ORDER BY created_at DESC"):
        d = _json(r["data"]) or {}
        out.append({"id": r["id"], "state": r["state"], "reason": r["reason"],
                    "title": d.get("chosen_title"), "created_at": r["created_at"], "updated_at": r["updated_at"]})
    return out


def job_detail(s: Settings, db: DB, job_id: str) -> dict | None:
    row = db.conn.execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone()
    if not row:
        return None
    jd = s.job_dir(job_id) if (s.jobs_dir / job_id).exists() else None
    files = []
    if jd:
        for p in sorted(jd.rglob("*")):
            if p.is_file() and not p.name.endswith(".tmp"):
                files.append({"path": p.relative_to(jd).as_posix(), "bytes": p.stat().st_size,
                              "modified": datetime.fromtimestamp(p.stat().st_mtime).isoformat(timespec="seconds")})
    return {
        "job": {**dict(row), "data": _json(row["data"])},
        "transitions": _rows(db, "SELECT * FROM transitions WHERE job_id=? ORDER BY id", job_id),
        "runs": _rows(db, "SELECT * FROM agent_runs WHERE job_id=? ORDER BY id", job_id),
        "messages": _rows(db, "SELECT * FROM messages WHERE job_id=? ORDER BY id", job_id),
        "files": files,
    }


def job_file(s: Settings, job_id: str, rel: str) -> tuple[Path, bool] | None:
    """Resolve an artifact path safely inside jobs/<id>/. Returns (path, is_text)."""
    base = (s.jobs_dir / job_id).resolve()
    p = (base / rel).resolve()
    if base not in p.parents or not p.is_file():
        return None
    return p, p.suffix.lower() in TEXT_SUFFIXES


def messages(db: DB) -> list[dict]:
    return _rows(db, "SELECT * FROM messages ORDER BY id DESC LIMIT 500")


def ideas(db: DB) -> list[dict]:
    try:
        rows = _rows(db, "SELECT * FROM topic_ideas ORDER BY job_id DESC, stage DESC, rank, id")
    except Exception:
        return []
    for r in rows:
        r["data"] = _json(r["data"])
    return rows


def team(s: Settings, db: DB) -> list[dict]:
    stats = {r["agent"]: r for r in _rows(
        db, "SELECT agent, COUNT(*) runs, SUM(status='ok') ok, SUM(status!='ok' AND status!='running') failed, "
            "MAX(started_at) last_run FROM agent_runs GROUP BY agent")}
    out = []
    for r in comms.TEAM:
        brief = s.briefs_dir / r.brief
        out.append({"name": r.name, "does": r.does, "consumes": r.consumes, "produces": r.produces,
                    "downstream_needs": r.downstream_needs,
                    "brief": brief.read_text(encoding="utf-8") if brief.exists() else "",
                    "independent_of": sorted(comms.INDEPENDENCE.get(r.name, [])),
                    "stats": stats.get(r.name)})
    return out


def logs(s: Settings, lines: int = 400) -> list[str]:
    if not s.log_file.exists():
        return []
    return s.log_file.read_text(encoding="utf-8", errors="replace").splitlines()[-lines:]


def set_paused(s: Settings, paused: bool) -> bool:
    if paused:
        s.pause_file.write_text("paused from dashboard\n", encoding="utf-8")
    else:
        s.pause_file.unlink(missing_ok=True)
    return s.pause_file.exists()
