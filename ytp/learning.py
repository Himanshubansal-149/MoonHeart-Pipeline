"""The research ledger: every idea, its prediction, the owner's choice and (later) real results.
This is what lets research learn the owner's taste and, after analytics, what actually gets views."""
from __future__ import annotations

import json
from collections import Counter
from datetime import datetime, timedelta, timezone

from .db import DB, now

LEDGER_SCHEMA = """
CREATE TABLE IF NOT EXISTS topic_ideas (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    job_id       TEXT NOT NULL,
    candidate_id TEXT NOT NULL,
    title        TEXT NOT NULL,
    category     TEXT,
    stage        TEXT NOT NULL,          -- candidate | final
    rank         INTEGER,
    score        REAL,
    evergreen    INTEGER,
    timely_until TEXT,
    data         TEXT NOT NULL DEFAULT '{}',
    picked       INTEGER NOT NULL DEFAULT 0,
    pick_reason  TEXT,
    outcome      TEXT,                   -- filled by analytics in phase 4
    created_at   TEXT NOT NULL,
    UNIQUE(job_id, candidate_id, stage)
);
"""


def ensure(db: DB) -> None:
    db.conn.executescript(LEDGER_SCHEMA)


def record_research(db: DB, job_id: str, candidates: list[dict], finals: list[dict]) -> None:
    ensure(db)
    with db.tx() as c:
        for cand in candidates:
            c.execute("INSERT OR IGNORE INTO topic_ideas(job_id, candidate_id, title, category, stage, data, created_at)"
                      " VALUES (?,?,?,?,?,?,?)",
                      (job_id, cand["id"], cand["title_idea"], cand.get("category"), "candidate",
                       json.dumps(cand), now()))
        for i, t in enumerate(finals, 1):
            c.execute("INSERT OR REPLACE INTO topic_ideas(job_id, candidate_id, title, category, stage, rank, score,"
                      " evergreen, timely_until, data, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                      (job_id, t["candidate_id"], t["title_idea"], t["category"], "final", i, t["rank_score"],
                       int(t["evergreen"]), t.get("timely_until"),
                       json.dumps({k: t[k] for k in ("scores", "measured", "rank_breakdown", "confidence")}), now()))


def record_pick(db: DB, job_id: str, candidate_id: str, reason: str | None) -> int | None:
    ensure(db)
    with db.tx() as c:
        c.execute("UPDATE topic_ideas SET picked=0 WHERE job_id=? AND stage='final'", (job_id,))
        c.execute("UPDATE topic_ideas SET picked=1, pick_reason=? WHERE job_id=? AND candidate_id=? AND stage='final'",
                  (reason, job_id, candidate_id))
        r = c.execute("SELECT rank FROM topic_ideas WHERE job_id=? AND candidate_id=? AND stage='final'",
                      (job_id, candidate_id)).fetchone()
    return r["rank"] if r else None


def summary(db: DB, exclude_job: str | None = None, bench_days: int = 120) -> dict:
    """What research should know before ideating: owner's past picks, the bench, category balance."""
    ensure(db)
    rows = db.conn.execute("SELECT * FROM topic_ideas WHERE stage='final' AND job_id != ? ORDER BY id",
                           (exclude_job or "",)).fetchall()
    picked = [r for r in rows if r["picked"]]
    picked_jobs = {r["job_id"] for r in picked}
    cutoff = (datetime.now(timezone.utc) - timedelta(days=bench_days)).isoformat()
    today = datetime.now(timezone.utc).date().isoformat()
    bench = [r for r in rows if not r["picked"] and r["created_at"] >= cutoff
             and (not r["timely_until"] or r["timely_until"] >= today)]
    bench.sort(key=lambda r: r["score"] or 0, reverse=True)
    return {
        "owner_picks": [{"title": r["title"], "category": r["category"], "ranked": r["rank"],
                         "reason": r["pick_reason"], "outcome": json.loads(r["outcome"]) if r["outcome"] else None}
                        for r in picked[-10:]],
        "picked_rank_pattern": dict(Counter(r["rank"] for r in picked)),
        "categories_already_made": dict(Counter(r["category"] for r in picked)),
        "research_runs_so_far": len({r["job_id"] for r in rows}),
        "videos_picked_so_far": len(picked_jobs),
    }


# ---------------------------------------------------------------- never suggest again / already suggested
def _avoid_file(settings) -> "Path":
    return settings.root / "data" / "avoid_topics.json"


def avoid_list(settings) -> list[dict]:
    p = _avoid_file(settings)
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []


def add_avoid(settings, title: str, reason: str = "") -> None:
    items = avoid_list(settings)
    if not any(i["title"].lower() == title.lower() for i in items):
        items.append({"title": title, "reason": reason, "at": now()})
        p = _avoid_file(settings)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(items, indent=1, ensure_ascii=False), encoding="utf-8")


def already_suggested(db: DB, settings, exclude_job: str | None = None) -> list[str]:
    """Every topic shown to the owner before (picked or not). Research must not offer them again."""
    titles = []
    for p in sorted(settings.jobs_dir.glob("*/topics.json")):
        if p.parent.name == exclude_job:
            continue
        try:
            titles += [t["title_idea"] for t in json.loads(p.read_text(encoding="utf-8")).get("topics", [])]
        except (OSError, ValueError, KeyError):
            continue
    ensure(db)
    titles += [r["title"] for r in db.conn.execute(
        "SELECT title FROM topic_ideas WHERE stage='final' AND job_id != ?", (exclude_job or "",))]
    return list(dict.fromkeys(titles))
