"""Measured signals for research candidates. Pure code: no LLM, no quota, free sources only."""
from __future__ import annotations

import logging
from datetime import date, datetime, timezone

from . import http, wiki, youtube

log = logging.getLogger("ytp")


def enrich(candidates: list, youtube_key: str | None, today: date | None = None) -> dict:
    out: dict = {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "coverage": {"wikipedia": True, "youtube": bool(youtube_key)},
        "candidates": {},
        "errors": [],
    }
    yt_ok = bool(youtube_key)
    for c in candidates:
        rec: dict = {}
        try:
            rec["wikipedia"] = wiki.interest(c.wikipedia_articles, today=today)
        except http.HttpError as e:
            out["errors"].append(f"{c.id} wikipedia: {e}")
        if yt_ok and c.youtube_queries:
            try:
                rec["youtube"] = youtube.competition(c.youtube_queries[0], youtube_key)
            except http.HttpError as e:
                out["errors"].append(f"{c.id} youtube: {e}")
                if e.status in (400, 403):          # bad key or daily quota used up: stop asking
                    yt_ok = False
                    out["coverage"]["youtube"] = "partial"
        out["candidates"][c.id] = rec
    if not any(r.get("wikipedia") for r in out["candidates"].values()):
        out["coverage"]["wikipedia"] = False
    for e in out["errors"]:
        log.warning("signals: %s", e)
    return out


def trending_now(today: date | None = None) -> list[dict]:
    try:
        return wiki.trending(today=today)
    except http.HttpError as e:
        log.warning("trending unavailable: %s", e)
        return []
