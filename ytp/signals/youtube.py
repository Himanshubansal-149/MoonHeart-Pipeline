"""YouTube competition data via the free YouTube Data API v3 (API key, read-only, ~102 quota units/query).

Daily free quota is 10,000 units, so one research run (~20 queries) uses about 2,000.
"""
from __future__ import annotations

import statistics
import urllib.parse
from datetime import datetime, timezone

from . import http

API = "https://www.googleapis.com/youtube/v3"


def _get(path: str, key: str, **params) -> dict:
    params["key"] = key
    return http.get_json(f"{API}/{path}?{urllib.parse.urlencode(params)}") or {}


def competition(query: str, key: str, max_results: int = 15, now: datetime | None = None) -> dict:
    now = now or datetime.now(timezone.utc)
    s = _get("search", key, part="snippet", type="video", q=query, maxResults=max_results,
             order="relevance", relevanceLanguage="en", safeSearch="moderate")
    ids = [i["id"]["videoId"] for i in s.get("items", []) if i.get("id", {}).get("videoId")]
    if not ids:
        return {"query": query, "videos": 0}
    v = _get("videos", key, part="statistics,snippet,contentDetails", id=",".join(ids))
    vids = v.get("items", [])
    ch_ids = sorted({x["snippet"]["channelId"] for x in vids})
    c = _get("channels", key, part="statistics", id=",".join(ch_ids))
    subs = {x["id"]: int(x["statistics"].get("subscriberCount", 0) or 0) for x in c.get("items", [])}

    rows = []
    for x in vids:
        views = int(x["statistics"].get("viewCount", 0) or 0)
        pub = datetime.fromisoformat(x["snippet"]["publishedAt"].replace("Z", "+00:00"))
        ch_subs = subs.get(x["snippet"]["channelId"], 0)
        rows.append({
            "title": x["snippet"]["title"][:120],
            "views": views,
            "age_days": max((now - pub).days, 1),
            "channel_subs": ch_subs,
            "outlier": round(views / max(ch_subs, 1000), 2),   # views per subscriber; floor avoids tiny-channel noise
        })
    views = [r["views"] for r in rows]
    recent = [r for r in rows if r["age_days"] <= 365]
    best = max(rows, key=lambda r: r["outlier"])
    return {
        "query": query,
        "videos": len(rows),
        "median_views": int(statistics.median(views)),
        "max_views": max(views),
        "best_outlier": best["outlier"],
        "best_outlier_title": best["title"],
        "uploads_last_12m": len(recent),
        "median_views_per_day": int(statistics.median(r["views"] / r["age_days"] for r in rows)),
        "median_age_days": int(statistics.median(r["age_days"] for r in rows)),
        "top_titles": [r["title"] for r in sorted(rows, key=lambda r: r["views"], reverse=True)[:5]],
    }
