"""Read-only sync of the channel into data/youtube_snapshot.json for the dashboard.

Every section is fetched separately, so one failing call (for example analytics on a brand-new
channel) is recorded under `errors` and the rest of the snapshot still arrives.
"""
from __future__ import annotations

import json
import os
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable

from ..config import Settings
from .auth import credentials

WINDOW_DAYS = 28
CORE_METRICS = ("views,estimatedMinutesWatched,averageViewDuration,averageViewPercentage,"
                "subscribersGained,subscribersLost,likes,comments,shares")


def snapshot_file(s: Settings) -> Path:
    return s.root / "data" / "youtube_snapshot.json"


def load_snapshot(s: Settings) -> dict | None:
    p = snapshot_file(s)
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


def _rows(resp: dict) -> list[dict]:
    """Analytics responses come as headers + rows; turn them into dicts."""
    names = [h["name"] for h in resp.get("columnHeaders", [])]
    return [dict(zip(names, r)) for r in resp.get("rows", []) or []]


def sync(s: Settings) -> dict:
    from googleapiclient.discovery import build

    creds = credentials(s)
    yt = build("youtube", "v3", credentials=creds, cache_discovery=False)
    ya = build("youtubeAnalytics", "v2", credentials=creds, cache_discovery=False)
    snap: dict[str, Any] = {"synced_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "errors": {}}

    def section(name: str, fn: Callable[[], Any]) -> Any:
        try:
            snap[name] = fn()
        except Exception as e:  # keep going; show the problem on the dashboard
            snap[name] = None
            snap["errors"][name] = f"{e.__class__.__name__}: {str(e)[:300]}"
        return snap[name]

    def channel():
        items = yt.channels().list(
            part="snippet,statistics,brandingSettings,status,contentDetails,localizations",
            mine=True).execute().get("items", [])
        return items[0] if items else None

    ch = section("channel", channel)
    uploads = (ch or {}).get("contentDetails", {}).get("relatedPlaylists", {}).get("uploads")

    def videos():
        if not uploads:
            return []
        ids, token = [], None
        while len(ids) < 200:
            r = yt.playlistItems().list(part="contentDetails", playlistId=uploads,
                                        maxResults=50, pageToken=token).execute()
            ids += [i["contentDetails"]["videoId"] for i in r.get("items", [])]
            token = r.get("nextPageToken")
            if not token:
                break
        out = []
        for k in range(0, len(ids), 50):
            out += yt.videos().list(part="snippet,statistics,contentDetails,status,localizations",
                                    id=",".join(ids[k:k + 50])).execute().get("items", [])
        return out

    section("videos", videos)
    section("playlists", lambda: yt.playlists().list(part="snippet,contentDetails,status", mine=True,
                                                     maxResults=50).execute().get("items", []))

    end = date.today()
    start = end - timedelta(days=WINDOW_DAYS - 1)
    born = ((ch or {}).get("snippet", {}).get("publishedAt") or str(start))[:10]

    def report(**kw):
        return _rows(ya.reports().query(ids="channel==MINE", **kw).execute())

    window = {"startDate": str(start), "endDate": str(end)}
    snap["window"] = window
    section("daily", lambda: report(metrics=CORE_METRICS, dimensions="day", sort="day", **window))
    section("totals_28d", lambda: (report(metrics=CORE_METRICS, **window) or [None])[0])
    section("totals_lifetime", lambda: (report(metrics=CORE_METRICS, startDate=born, endDate=str(end)) or [None])[0])
    section("countries", lambda: report(metrics="views,estimatedMinutesWatched", dimensions="country",
                                        sort="-views", maxResults=15, **window))
    section("traffic_sources", lambda: report(metrics="views,estimatedMinutesWatched",
                                              dimensions="insightTrafficSourceType", sort="-views", **window))
    section("devices", lambda: report(metrics="views,estimatedMinutesWatched", dimensions="deviceType",
                                      sort="-views", **window))
    section("top_videos", lambda: report(metrics="views,estimatedMinutesWatched,averageViewDuration,"
                                                 "averageViewPercentage,likes,subscribersGained",
                                         dimensions="video", sort="-views", maxResults=25, **window))

    p = snapshot_file(s)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(snap, indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, p)
    return snap
