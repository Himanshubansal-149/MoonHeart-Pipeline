"""One market scan with the free YouTube Data API key (public data only, no sign-in needed).

Per run, about 450 of the 10,000 free daily quota units (8 runs a day = ~3,600):
  - trending lists for Education and Science & Technology in 10 countries   20 units
  - 4 niche searches (rotating; every category in English and Hindi daily)   400 units
  - video details, channel sizes, our own channel                            ~25 units
"""
from __future__ import annotations

import logging
import re
import urllib.parse
from datetime import datetime, timedelta, timezone

from ..signals import http
from . import taxonomy as tx

log = logging.getLogger("ytp")
API = "https://www.googleapis.com/youtube/v3"
QUERIES_PER_RUN = 4
SEARCH_DAYS = 30
COST = {"search": 100}


class ScanError(RuntimeError):
    """A problem the owner must fix (bad key, no quota). Message is plain English."""


class Api:
    def __init__(self, key: str):
        self.key = key
        self.units = 0

    def get(self, path: str, strict: bool = True, **params) -> dict:
        """strict=False lets the caller handle HTTP errors itself (e.g. a region without a chart)."""
        params["key"] = self.key
        self.units += COST.get(path, 1)
        try:
            return http.get_json(f"{API}/{path}?{urllib.parse.urlencode(params)}", ttl_s=0) or {}
        except http.HttpError as e:
            if not strict:
                raise
            if e.status == 400:
                raise ScanError("YouTube rejected the API key (it is not valid). Create a new key in "
                                "Google Cloud and save it as YOUTUBE_API_KEY.") from None
            if e.status == 403:
                raise ScanError("YouTube refused the request: either today's free quota is used up "
                                "(it resets at midnight Pacific time) or the key is restricted to the "
                                "wrong API. Check the key allows 'YouTube Data API v3'.") from None
            raise


_DUR = re.compile(r"P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?")


def duration_s(iso: str | None) -> int:
    m = _DUR.fullmatch(iso or "")
    if not m:
        return 0
    d, h, mi, s = (int(x or 0) for x in m.groups())
    return ((d * 24 + h) * 60 + mi) * 60 + s


def _chunks(xs: list, n: int = 50):
    for i in range(0, len(xs), n):
        yield xs[i:i + n]


def rotation(now: datetime) -> list[tuple[str, str, str]]:
    slot = int(now.timestamp() // (3 * 3600))
    return [tx.QUERIES[(slot * QUERIES_PER_RUN + i) % len(tx.QUERIES)] for i in range(QUERIES_PER_RUN)]


def _video_record(x: dict, src: str) -> tuple[dict | None, str]:
    sn, st, cd = x.get("snippet", {}), x.get("statistics", {}), x.get("contentDetails", {})
    title = sn.get("title", "")
    lang = tx.language(title, sn.get("defaultAudioLanguage"), sn.get("defaultLanguage"))
    if lang is None:
        return None, "not English or Hindi"
    if x.get("status", {}).get("madeForKids") or "kids" in (sn.get("title", "").lower()):
        return None, "made for kids"
    cat, why = tx.classify(title, sn.get("tags"), sn.get("categoryId"))
    if cat is None:
        return None, why
    dur = duration_s(cd.get("duration"))
    desc = (sn.get("description") or "")[:300].lower()
    is_short = dur <= 60 or (dur <= 180 and ("#short" in title.lower() or "#short" in desc))
    return {
        "id": x["id"], "t": title[:140], "ch": sn.get("channelId"), "cn": sn.get("channelTitle", "")[:80],
        "cat": cat, "yc": sn.get("categoryId"), "lang": lang, "pub": sn.get("publishedAt"), "dur": dur,
        "short": is_short, "expl": tx.is_explainer(title),
        "v": int(st.get("viewCount", 0) or 0), "l": int(st.get("likeCount", 0) or 0),
        "c": int(st.get("commentCount", 0) or 0), "src": [src],
    }, "kept"


def scan(api_key: str, channel_id: str | None = None, now: datetime | None = None) -> dict:
    if not api_key:
        raise ScanError("No YouTube API key. Create one in Google Cloud and save it as YOUTUBE_API_KEY.")
    now = now or datetime.now(timezone.utc)
    api = Api(api_key)
    kept: dict[str, dict] = {}
    dropped: dict[str, int] = {}
    seen: set[str] = set()
    errors: list[str] = []

    def take(items: list[dict], src: str) -> None:
        for x in items:
            vid = x.get("id")
            if not vid:
                continue
            if vid in kept:
                if src not in kept[vid]["src"]:
                    kept[vid]["src"].append(src)
                continue
            if vid in seen:
                continue
            seen.add(vid)
            rec, why = _video_record(x, src)
            if rec:
                kept[vid] = rec
            else:
                dropped[why] = dropped.get(why, 0) + 1

    api.get("videoCategories", part="id", regionCode="US")   # 1 unit: proves the key works

    # 1) trending lists (1 unit each)
    regions_done = []
    for region in tx.TREND_REGIONS:
        for cat in ("28", "27"):
            try:
                r = api.get("videos", strict=False, part="snippet,statistics,contentDetails,status",
                            chart="mostPopular",
                            regionCode=region, videoCategoryId=cat, maxResults=50)
            except http.HttpError as e:   # some regions do not offer every category
                if e.status not in (400, 404):
                    errors.append(f"trending {region}/{cat}: HTTP {e.status}")
                continue
            take(r.get("items", []), f"trend:{region}")
        regions_done.append(region)

    # 2) niche searches (100 units each): best performers of the last 30 days
    queries = rotation(now)
    after = (now - timedelta(days=SEARCH_DAYS)).strftime("%Y-%m-%dT%H:%M:%SZ")
    for cat, lang, q in queries:
        try:
            s = api.get("search", part="id", type="video", q=q, order="viewCount", publishedAfter=after,
                        maxResults=50, relevanceLanguage=lang, safeSearch="moderate")
        except ScanError as e:
            errors.append(str(e))
            break
        ids = [i["id"]["videoId"] for i in s.get("items", []) if i.get("id", {}).get("videoId")]
        ids = [i for i in ids if i not in kept and i not in seen]
        for chunk in _chunks(ids):
            v = api.get("videos", part="snippet,statistics,contentDetails,status", id=",".join(chunk))
            take(v.get("items", []), f"search:{lang}:{cat}")

    # 3) channel sizes for everything we kept
    channels: dict[str, dict] = {}
    for chunk in _chunks(sorted({v["ch"] for v in kept.values() if v["ch"]})):
        c = api.get("channels", part="snippet,statistics", id=",".join(chunk))
        for x in c.get("items", []):
            st, sn = x.get("statistics", {}), x.get("snippet", {})
            channels[x["id"]] = {
                "id": x["id"], "n": sn.get("title", "")[:80],
                "subs": None if st.get("hiddenSubscriberCount") else int(st.get("subscriberCount", 0) or 0),
                "vids": int(st.get("videoCount", 0) or 0), "views": int(st.get("viewCount", 0) or 0),
                "country": sn.get("country"), "created": sn.get("publishedAt"),
            }

    # 4) our own channel (public numbers; works without sign-in)
    own = None
    if channel_id:
        try:
            own = own_channel(api, channel_id)
        except http.HttpError as e:
            errors.append(f"own channel: HTTP {e.status}")

    return {
        "at": now.strftime("%Y-%m-%dT%H:%M:%SZ"), "quota_used": api.units, "regions": regions_done,
        "queries": [{"category": c, "language": l, "q": q} for c, l, q in queries],
        "seen": len(seen), "kept": len(kept), "dropped": dropped, "errors": errors,
        "videos": list(kept.values()), "channels": list(channels.values()), "own": own,
    }


def own_channel(api: Api, channel_id: str) -> dict | None:
    c = api.get("channels", part="statistics,contentDetails", id=channel_id).get("items", [])
    if not c:
        return None
    st = c[0].get("statistics", {})
    own = {"subs": int(st.get("subscriberCount", 0) or 0), "views": int(st.get("viewCount", 0) or 0),
           "videos": int(st.get("videoCount", 0) or 0), "recent": []}
    uploads = c[0].get("contentDetails", {}).get("relatedPlaylists", {}).get("uploads")
    if uploads and own["videos"]:
        p = api.get("playlistItems", part="contentDetails", playlistId=uploads, maxResults=50)
        ids = [i["contentDetails"]["videoId"] for i in p.get("items", [])]
        if ids:
            v = api.get("videos", part="snippet,statistics,contentDetails", id=",".join(ids))
            for x in v.get("items", []):
                st = x.get("statistics", {})
                own["recent"].append({"id": x["id"], "t": x["snippet"]["title"][:140],
                                      "pub": x["snippet"]["publishedAt"],
                                      "dur": duration_s(x.get("contentDetails", {}).get("duration")),
                                      "v": int(st.get("viewCount", 0) or 0), "l": int(st.get("likeCount", 0) or 0),
                                      "c": int(st.get("commentCount", 0) or 0)})
    return own
