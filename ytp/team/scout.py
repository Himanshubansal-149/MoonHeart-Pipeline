"""Scout (code, no LLM): keeps a catalog of trending Shorts and videos in the channel's niche.

Every run (cloud schedule every 3 hours, or `python -m ytp scout`), official YouTube Data API only:
  - 4 rotating searches for Shorts from the last 3 weeks, most viewed first, English and Hindi   400 units
  - 1 rotating search for longer videos                                                           100 units
  - newest uploads of a watch list of channels that win in this niche (seeded from the owner's
    reference Shorts in refrence/ref.md, grown automatically from breakout channels)             ~1 unit each
  - fresh view counts for everything tracked, so the Picker sees which ones are speeding up       ~1 unit per 50
Only niche-relevant videos are kept; everything older than 30 days is dropped (references stay).
"""
from __future__ import annotations

import gzip
import json
import math
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

from ..intel.scan import Api, ScanError, duration_s

KEEP_DAYS = 30
SEARCH_DAYS = 21
SNAPS_PER_ITEM = 24
MAX_WATCH = 40
SHORT_MAX_S = 180

NICHES = {
    "space": {
        "label": "Space & astronomy",
        "shorts_queries": [
            ("en", "space facts"), ("en", "universe facts"), ("en", "black hole"), ("en", "neutron star"),
            ("en", "solar system facts"), ("en", "planet size comparison"), ("en", "space mysteries"),
            ("en", "james webb telescope"), ("en", "sun facts"), ("en", "moon facts"), ("en", "mars"),
            ("en", "jupiter"), ("en", "galaxy"), ("en", "astronomy"), ("en", "rare space events"),
            ("en", "scale of the universe"), ("en", "time dilation"), ("en", "dark matter"), ("en", "exoplanet"),
            ("en", "pulsar"), ("hi", "अंतरिक्ष के रहस्य"), ("hi", "ब्रह्मांड"), ("hi", "ब्लैक होल"),
            ("hi", "space facts in hindi"), ("hi", "सौर मंडल"),
        ],
        "long_queries": [("en", "universe documentary"), ("en", "how big is the universe"),
                         ("en", "black holes explained"), ("hi", "ब्रह्मांड के रहस्य"), ("en", "space facts compilation")],
        "words": ["space", "universe", "cosmos", "cosmic", "galaxy", "galaxies", "planet", "solar system", "sun",
                  "moon", "mars", "jupiter", "saturn", "venus", "mercury", "neptune", "uranus", "pluto", "earth",
                  "star", "stars", "black hole", "neutron star", "pulsar", "quasar", "nebula", "supernova",
                  "comet", "asteroid", "meteor", "eclipse", "orbit", "gravity", "spacetime", "astronomy",
                  "astrophysics", "nasa", "isro", "telescope", "james webb", "hubble", "exoplanet", "light year",
                  "light-year", "dark matter", "dark energy", "big bang", "multiverse", "cosmology", "astronaut",
                  "अंतरिक्ष", "ब्रह्मांड", "ब्रह्माण्ड", "ग्रह", "तारा", "तारे", "सूर्य", "चंद्रमा", "आकाशगंगा",
                  "ब्लैक होल", "पृथ्वी"],
        "generic": ["sun", "moon", "earth", "star", "stars", "gravity", "orbit", "space", "mercury", "planet"],
        "exclude": ["astrology", "horoscope", "zodiac", "rashifal", "राशिफल", "ज्योतिष", "tarot", "manifest",
                    "gameplay", "minecraft", "roblox", "fortnite", "space engineers", "kerbal", "lyrics",
                    "official video", "song", "trailer", "prank", "asmr", "space bar", "storage space",
                    "parking space", "office space", "space heater"],
    },
}


def niche_regex(words: list[str]) -> re.Pattern:
    return re.compile(r"(?<![\w])(" + "|".join(re.escape(w) for w in sorted(words, key=len, reverse=True)) +
                      r")(?:s|es)?(?![\w])", re.I)


def relevant(niche: dict, title: str, description: str, tags: list[str]) -> tuple[bool, str]:
    text = f" {title} {' '.join(tags or [])} {description[:400]} ".lower()
    for x in niche["exclude"]:
        if x in text:
            return False, f"excluded: {x}"
    rx = niche_regex(niche["words"])
    hits = {m.lower() for m in rx.findall(f"{title} {' '.join(tags or [])} {description[:400]}")}
    strong_title = {m.lower() for m in rx.findall(title)} - set(niche.get("generic", []))
    if strong_title or len(hits) >= 2:
        return True, "kept"
    return False, "not about the niche"


def reference_ids(root: Path) -> list[str]:
    p = root / "refrence" / "ref.md"
    if not p.exists():
        return []
    return list(dict.fromkeys(re.findall(r"(?:shorts/|v=|youtu\.be/)([\w-]{11})", p.read_text(encoding="utf-8"))))


# ---------------------------------------------------------------- storage
def catalog_path(d: Path) -> Path:
    return d / "scout" / "catalog.json.gz"


def load(d: Path) -> dict:
    p = catalog_path(d)
    if not p.exists():
        return {"items": {}, "channels": {}, "runs": 0}
    with gzip.open(p, "rt", encoding="utf-8") as f:
        return json.load(f)


def save(d: Path, cat: dict) -> None:
    p = catalog_path(d)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    with gzip.open(tmp, "wt", encoding="utf-8") as f:
        json.dump(cat, f, ensure_ascii=False, separators=(",", ":"))
    tmp.replace(p)


def _iso(now: datetime) -> str:
    return now.strftime("%Y-%m-%dT%H:%M:%SZ")


def _age_h(published: str, now: datetime) -> float:
    t = datetime.fromisoformat(published.replace("Z", "+00:00"))
    return max(1.0, (now - t).total_seconds() / 3600)


# ---------------------------------------------------------------- the run
def run(d: Path, root: Path, api_key: str, niche_key: str = "space", now: datetime | None = None) -> dict:
    now = now or datetime.now(timezone.utc)
    if not api_key:
        raise ScanError("No YouTube API key: set YOUTUBE_API_KEY.")
    niche = NICHES[niche_key]
    api = Api(api_key)
    cat = load(d)
    cat.setdefault("channels", {})
    k = cat.get("runs", 0)
    refs = reference_ids(root)
    found: dict[str, str] = {}          # video id -> how we found it

    # 1. searches (rotating so every query runs about once a day)
    sq, lq = niche["shorts_queries"], niche["long_queries"]
    plan = [(sq[(k * 4 + i) % len(sq)], "short") for i in range(4)] + [(lq[k % len(lq)], "medium")]
    after = _iso(now - timedelta(days=SEARCH_DAYS))
    errors = []
    for (lang, q), dur in plan:
        try:
            res = api.get("search", part="id", q=q, type="video", videoDuration=dur, order="viewCount",
                          publishedAfter=after, relevanceLanguage=lang, maxResults=50, safeSearch="none")
            for it in res.get("items", []):
                vid = it.get("id", {}).get("videoId")
                if vid:
                    found.setdefault(vid, f"search: {q}")
        except ScanError as e:
            errors.append(str(e))
            if "quota" in str(e).lower():
                break

    # 2. watch-list channels' newest uploads
    for ref in refs:
        found.setdefault(ref, "owner reference")
    for cid, ch in list(cat["channels"].items()):
        if not ch.get("watch"):
            continue
        try:
            res = api.get("playlistItems", part="contentDetails", playlistId="UU" + cid[2:], maxResults=10)
        except Exception:
            continue
        for it in res.get("items", []):
            cd = it.get("contentDetails", {})
            if cd.get("videoPublishedAt", "9") >= _iso(now - timedelta(days=KEEP_DAYS)):
                found.setdefault(cd.get("videoId", ""), f"watched channel: {ch.get('name', cid)}")
    found.pop("", None)

    # 3. details for new videos + fresh numbers for everything tracked
    items = cat["items"]
    ids = list(dict.fromkeys(list(found) + list(items)))
    seen = kept = 0
    dropped: dict[str, int] = {}
    for i in range(0, len(ids), 50):
        batch = ids[i:i + 50]
        res = api.get("videos", part="snippet,contentDetails,statistics,player", id=",".join(batch), maxHeight=1080)
        for v in res.get("items", []):
            sn, st, cd, pl = v.get("snippet", {}), v.get("statistics", {}), v.get("contentDetails", {}), v.get("player", {})
            vid = v["id"]
            views = int(st.get("viewCount", 0) or 0)
            snap = [_iso(now), views, int(st["likeCount"]) if "likeCount" in st else None,
                    int(st["commentCount"]) if "commentCount" in st else None]
            if vid in items:
                it = items[vid]
                it["snaps"] = (it.get("snaps", []) + [snap])[-SNAPS_PER_ITEM:]
                continue
            seen += 1
            ok, why = relevant(niche, sn.get("title", ""), sn.get("description", ""), sn.get("tags", []))
            is_ref = vid in refs
            if not ok and not is_ref:
                dropped[why.split(":")[0]] = dropped.get(why.split(":")[0], 0) + 1
                continue
            secs = duration_s(cd.get("duration", ""))
            w, h = int(pl.get("embedWidth") or 0), int(pl.get("embedHeight") or 0)
            vertical = bool(w and h and h > w)
            items[vid] = {
                "id": vid, "title": sn.get("title", ""), "description": sn.get("description", "")[:2000],
                "tags": sn.get("tags", [])[:40], "channel_id": sn.get("channelId"), "channel": sn.get("channelTitle"),
                "published": sn.get("publishedAt"), "seconds": secs, "vertical": vertical,
                "short": bool(vertical and secs and secs <= SHORT_MAX_S),
                "lang": sn.get("defaultAudioLanguage") or sn.get("defaultLanguage"),
                "found_by": found.get(vid, "tracked"), "reference": is_ref, "snaps": [snap],
            }
            kept += 1

    # 4. channel sizes (new channels only) and the watch list
    new_ch = sorted({it["channel_id"] for it in items.values() if it.get("channel_id")} - set(cat["channels"]))
    for i in range(0, len(new_ch), 50):
        res = api.get("channels", part="snippet,statistics", id=",".join(new_ch[i:i + 50]))
        for c in res.get("items", []):
            stt = c.get("statistics", {})
            cat["channels"][c["id"]] = {"name": c.get("snippet", {}).get("title"),
                                        "subs": int(stt.get("subscriberCount", 0) or 0),
                                        "videos": int(stt.get("videoCount", 0) or 0), "watch": False}
    for it in items.values():
        ch = cat["channels"].get(it.get("channel_id"))
        if not ch:
            continue
        if it.get("reference") and not ch.get("watch"):
            ch.update(watch=True, why="made one of the owner's reference Shorts")
        views = it["snaps"][-1][1]
        if (not ch.get("watch") and it.get("short") and views >= 200_000 and views / max(ch["subs"], 1000) >= 3
                and sum(1 for c in cat["channels"].values() if c.get("watch")) < MAX_WATCH):
            ch.update(watch=True, why=f"breakout Short: {views:,} views with {ch['subs']:,} subscribers")

    # 5. forget what is old or no longer relevant (references stay)
    cutoff = now - timedelta(days=KEEP_DAYS)
    for vid in [v for v, it in items.items() if not it.get("reference")
                and datetime.fromisoformat(it["published"].replace("Z", "+00:00")) < cutoff]:
        del items[vid]
    cat["runs"] = k + 1
    cat["last_run"] = _iso(now)
    save(d, cat)
    status = {"at": _iso(now), "ok": not errors or bool(kept), "quota_used": api.units, "new_videos_seen": seen,
              "kept": kept, "dropped": dropped, "errors": errors[:3],
              "tracked": len(items), "shorts": sum(1 for it in items.values() if it.get("short")),
              "watched_channels": sum(1 for c in cat["channels"].values() if c.get("watch")),
              "searches": [q for (_, q), _ in plan]}
    (d / "scout").mkdir(parents=True, exist_ok=True)
    (d / "scout" / "status.json").write_text(json.dumps(status, indent=1, ensure_ascii=False), encoding="utf-8")
    return status


# ---------------------------------------------------------------- numbers the Picker uses
def metrics(it: dict, channels: dict, now: datetime) -> dict:
    snaps = it.get("snaps") or [[None, 0, None, None]]
    views = snaps[-1][1] or 0
    age_h = _age_h(it["published"], now)
    recent = None
    if len(snaps) >= 2:
        a, b = snaps[0], snaps[-1]
        for s in snaps[:-1]:                      # the snapshot closest to 24 h before the newest
            dt = (datetime.fromisoformat(b[0].replace("Z", "+00:00")) -
                  datetime.fromisoformat(s[0].replace("Z", "+00:00"))).total_seconds() / 3600
            if dt >= 1:
                a = s
                if dt <= 26:
                    break
        dt = (datetime.fromisoformat(b[0].replace("Z", "+00:00")) -
              datetime.fromisoformat(a[0].replace("Z", "+00:00"))).total_seconds() / 3600
        if dt >= 1:
            recent = max(0.0, (b[1] - a[1]) / dt)
    subs = (channels.get(it.get("channel_id")) or {}).get("subs") or 0
    likes, comments = snaps[-1][2], snaps[-1][3]
    return {"views": views, "age_days": round(age_h / 24, 1), "views_per_hour": round(views / age_h),
            "recent_views_per_hour": round(recent) if recent is not None else None,
            "channel_subs": subs, "views_per_sub": round(views / max(subs, 1000), 1),
            "like_rate": round(likes / views, 4) if likes is not None and views else None,
            "comment_rate": round(comments / views, 5) if comments is not None and views else None,
            "log_views": round(math.log10(views + 1), 2)}
