"""Topic deep-dive: for ONE topic, pull up to ~300 YouTube videos and learn what the winners do with
titles, tags, descriptions and length. The writer uses this to write the description and tags.

Quota: ~100 units per search (max 6) + ~1 per 50 videos/channels  ->  about 610 units per topic.
"""
from __future__ import annotations

import re
import statistics
from collections import Counter
from datetime import datetime, timedelta, timezone

from . import taxonomy as tx
from .scan import Api, ScanError, _chunks, duration_s

MAX_SEARCHES = 6
TOP_SHARE = 0.2
STOP = set("""a an the and or of to in on for with is are was were be by at as it its this that how why what when
where who which you your we our they their i my do does did can will not no vs than so if but about from into
video videos explained explain science facts fact shorts short full part new top best real really most more
amazing hindi english hd 4k episode official channel subscribe like share watch kya kaise kyon hai ka ki ke
http https www com org net youtube instagram facebook twitter tiktok follow link links""".split())
WORD = re.compile(r"[a-z][a-z0-9']{2,}|[\u0900-\u097F]{2,}")
TIMESTAMP = re.compile(r"(?m)^\s*\(?\d{1,2}:\d{2}(?::\d{2})?\)?\s+\S")
HASHTAG = re.compile(r"#([\w\u0900-\u097F]{2,40})")
LINK = re.compile(r"https?://")


def _med(xs):
    xs = [x for x in xs if x is not None]
    return statistics.median(xs) if xs else None


def _words(s: str) -> list[str]:
    return [w for w in WORD.findall(s.lower()) if w not in STOP]


def queries_for(title: str, phrasing: list[str] | None = None, phrasing_hi: list[str] | None = None) -> list[tuple[str, str, str]]:
    """(query, language, order). Several angles so we see both the classics and the fresh videos."""
    en = list(dict.fromkeys([q for q in (phrasing or []) if q] + [title]))[:3]
    out = [(q, "en", "relevance") for q in en]
    out.append((en[0], "en", "viewCount"))
    out += [(q, "hi", "relevance") for q in (phrasing_hi or [])[:2]]
    return out[:MAX_SEARCHES]


def collect(api: Api, queries: list[tuple[str, str, str]], now: datetime) -> tuple[list[dict], dict, dict]:
    ids: list[str] = []
    for q, lang, order in queries:
        params = dict(part="id", type="video", q=q, maxResults=50, order=order, relevanceLanguage=lang,
                      safeSearch="moderate")
        if order == "date":
            params["publishedAfter"] = (now - timedelta(days=365)).strftime("%Y-%m-%dT%H:%M:%SZ")
        s = api.get("search", **params)
        ids += [i["id"]["videoId"] for i in s.get("items", []) if i.get("id", {}).get("videoId")]
    ids = list(dict.fromkeys(ids))
    vids, dropped = [], Counter()
    for chunk in _chunks(ids):
        for x in api.get("videos", part="snippet,statistics,contentDetails", id=",".join(chunk)).get("items", []):
            sn, st = x.get("snippet", {}), x.get("statistics", {})
            title = sn.get("title", "")
            lang = tx.language(title, sn.get("defaultAudioLanguage"), sn.get("defaultLanguage"))
            if lang is None:
                dropped["not English or Hindi"] += 1
                continue
            if any(e in " " + title.lower() + " " for e in tx.EXCLUDE) or sn.get("categoryId") in tx.EXCLUDE_YT_CATEGORIES:
                dropped["off-topic format"] += 1
                continue
            pub = datetime.fromisoformat(sn["publishedAt"].replace("Z", "+00:00"))
            views = int(st.get("viewCount", 0) or 0)
            age = max((now - pub).total_seconds() / 86400, 1)
            dur = duration_s(x.get("contentDetails", {}).get("duration"))
            vids.append({"id": x["id"], "title": title, "channel_id": sn.get("channelId"), "channel": sn.get("channelTitle", ""),
                         "description": sn.get("description") or "", "tags": sn.get("tags") or [], "lang": lang,
                         "published": sn["publishedAt"], "age_days": age, "views": views, "vpd": views / age,
                         "likes": int(st.get("likeCount", 0) or 0), "comments": int(st.get("commentCount", 0) or 0),
                         "dur": dur, "short": dur <= 60})
    subs = {}
    for chunk in _chunks(sorted({v["channel_id"] for v in vids if v["channel_id"]})):
        for c in api.get("channels", part="statistics", id=",".join(chunk)).get("items", []):
            st = c.get("statistics", {})
            subs[c["id"]] = None if st.get("hiddenSubscriberCount") else int(st.get("subscriberCount", 0) or 0)
    for v in vids:
        v["subs"] = subs.get(v["channel_id"])
        v["outlier"] = v["views"] / max(v["subs"] or 0, 1000) if v["subs"] is not None else None
    return vids, dict(dropped), {"searches": len(queries), "found": len(ids)}


def _tag_table(vids: list[dict], top: list[dict], channel_names: set[str]) -> list[dict]:
    all_c, top_c, vpd = Counter(), Counter(), {}
    for v in vids:
        tags = {t.strip().lower() for t in v["tags"] if 2 <= len(t.strip()) <= 60}
        tags -= channel_names
        all_c.update(tags)
        for t in tags:
            vpd.setdefault(t, []).append(v["vpd"])
    top_ids = {v["id"] for v in top}
    for v in vids:
        if v["id"] in top_ids:
            top_c.update({t.strip().lower() for t in v["tags"]} - channel_names)
    n_all, n_top = max(1, len(vids)), max(1, len(top))
    rows = []
    for t, n in all_c.items():
        if n < 2:
            continue
        in_top = top_c.get(t, 0)
        lift = (in_top / n_top) / (n / n_all)
        rows.append({"tag": t, "videos": n, "in_top_videos": in_top, "lift": round(lift, 2),
                     "median_vpd": round(_med(vpd[t]) or 0), "score": round(in_top * 2 + n * 0.5 + lift, 2)})
    rows.sort(key=lambda r: r["score"], reverse=True)
    return rows[:40]


def analyse(vids: list[dict], topic: str) -> dict:
    if not vids:
        return {"empty": True}
    vids = sorted(vids, key=lambda v: v["vpd"], reverse=True)
    long_ = [v for v in vids if not v["short"]]
    top = vids[: max(3, int(len(vids) * TOP_SHARE))]
    rest = vids[len(top):]
    channel_names = {v["channel"].strip().lower() for v in vids}
    tags = _tag_table(vids, top, channel_names)

    def desc_stats(vs):
        return {"median_chars": round(_med(len(v["description"]) for v in vs) or 0),
                "with_timestamps": round(sum(1 for v in vs if TIMESTAMP.search(v["description"])) / max(1, len(vs)), 2),
                "with_hashtags": round(sum(1 for v in vs if HASHTAG.search(v["description"])) / max(1, len(vs)), 2),
                "with_links": round(sum(1 for v in vs if LINK.search(v["description"])) / max(1, len(vs)), 2),
                "median_tags": round(_med(len(v["tags"]) for v in vs) or 0)}
    hashtags = Counter()
    for v in top:
        hashtags.update({h.lower() for h in HASHTAG.findall(v["description"])})
    first_words = Counter()
    for v in top:
        first_words.update(set(_words(v["description"][:200])))
    title_words = Counter()
    for v in top:
        title_words.update(set(_words(v["title"])))
    topic_words = set(_words(topic))

    by_ch = Counter()
    for v in vids:
        by_ch[v["channel"]] += v["views"]
    total = sum(by_ch.values()) or 1
    year = [v for v in vids if v["age_days"] <= 365]
    small_wins = [v for v in vids if v["subs"] is not None and v["subs"] < 100_000 and (v["outlier"] or 0) >= 2]
    top_long = [v for v in top if not v["short"]]
    d_top, d_rest = desc_stats(top), desc_stats(rest or top)

    out = {
        "topic": topic,
        "coverage": {"videos": len(vids), "channels": len(by_ch), "long": len(long_), "shorts": len(vids) - len(long_),
                     "english": sum(1 for v in vids if v["lang"] == "en"), "hindi": sum(1 for v in vids if v["lang"] == "hi"),
                     "total_views": sum(v["views"] for v in vids)},
        "competition": {
            "uploaded_last_12_months": len(year),
            "median_views_per_day": round(_med(v["vpd"] for v in vids) or 0),
            "top_views_per_day": round(top[0]["vpd"]),
            "top3_channels_share": round(sum(x for _, x in by_ch.most_common(3)) / total, 2),
            "small_channel_wins": len(small_wins),
            "median_age_of_top_days": round(_med(v["age_days"] for v in top) or 0),
            "biggest_channels": [{"name": n, "views": x} for n, x in by_ch.most_common(6)],
        },
        "tags": tags,
        "description": {"top": d_top, "rest": d_rest, "common_hashtags": [h for h, _ in hashtags.most_common(10)],
                        "words_in_first_lines_of_top": [w for w, _ in first_words.most_common(20)]},
        "titles": {"words_in_top_titles": [w for w, _ in title_words.most_common(20)],
                   "median_length_chars": round(_med(len(v["title"]) for v in top) or 0),
                   "question_share_top": round(sum(1 for v in top if "?" in v["title"] or re.match(r"\s*(how|why|what)\b", v["title"].lower())) / len(top), 2),
                   "number_share_top": round(sum(1 for v in top if re.search(r"\d", v["title"])) / len(top), 2),
                   "uses_topic_words": sorted(topic_words & set(title_words))},
        "length": {"median_minutes_top_long": round((_med(v["dur"] for v in top_long) or 0) / 60, 1),
                   "median_minutes_all_long": round((_med(v["dur"] for v in long_) or 0) / 60, 1)},
        "top_videos": [{"id": v["id"], "title": v["title"], "channel": v["channel"], "subs": v["subs"], "views": v["views"],
                        "vpd": round(v["vpd"]), "minutes": round(v["dur"] / 60, 1), "lang": v["lang"],
                        "tags": v["tags"][:15], "age_days": round(v["age_days"])} for v in vids[:15]],
        "small_channel_breakouts": [{"id": v["id"], "title": v["title"], "channel": v["channel"], "subs": v["subs"],
                                     "views": v["views"], "outlier": round(v["outlier"], 1)} for v in
                                    sorted(small_wins, key=lambda v: v["outlier"], reverse=True)[:8]],
    }
    out["blueprint"] = blueprint(out)
    out["recommendations"] = recommendations(out)
    return out


def blueprint(a: dict) -> dict:
    """What the writer must follow. Numbers come straight from the analysis."""
    d = a["description"]["top"]
    rec_tags = [t["tag"] for t in a["tags"] if t["in_top_videos"] >= 1][:15] or [t["tag"] for t in a["tags"][:15]]
    return {
        "recommended_tags": rec_tags,
        "min_recommended_tags_to_use": min(5, len(rec_tags)),
        "description_min_chars": max(250, min(1500, int(d["median_chars"] * 0.7))) if d["median_chars"] else 250,
        "description_use_chapters": d["with_timestamps"] >= 0.3,
        "hashtags": a["description"]["common_hashtags"][:3],
        "first_lines_keywords": a["description"]["words_in_first_lines_of_top"][:8],
        "title_keywords": a["titles"]["words_in_top_titles"][:8],
        "title_max_chars": max(40, min(70, a["titles"]["median_length_chars"] + 5)) if a["titles"]["median_length_chars"] else 60,
        "target_minutes": a["length"]["median_minutes_top_long"] or None,
    }


def _fmt(n):
    n = float(n or 0)
    return f"{n / 1e6:.1f}M" if n >= 1e6 else f"{n / 1e3:.1f}K" if n >= 1e4 else f"{n:.0f}"


def recommendations(a: dict) -> list[str]:
    c, b, d = a["competition"], a["blueprint"], a["description"]
    out = []
    if c["small_channel_wins"]:
        out.append(f"{c['small_channel_wins']} videos from small channels (<100K subs) got 2x+ their subscribers in views: "
                   "a new channel can win here.")
    else:
        out.append("No small channel has broken out on this topic yet: you need a clearly better or different angle.")
    if c["top3_channels_share"] >= 0.6:
        out.append(f"Three channels take {c['top3_channels_share'] * 100:.0f}% of the views: avoid copying their angle.")
    if c["median_age_of_top_days"] >= 730:
        out.append(f"The best videos are about {c['median_age_of_top_days'] // 365} years old: a fresh, up-to-date video has room.")
    if b["recommended_tags"]:
        out.append("Tags the best videos share: " + ", ".join(b["recommended_tags"][:8]) + ".")
    out.append(f"Top videos write descriptions of about {d['top']['median_chars']} characters"
               + (f"; {d['top']['with_timestamps'] * 100:.0f}% list chapters with times" if d['top']['with_timestamps'] else "")
               + (f"; common hashtags: {', '.join('#' + h for h in b['hashtags'])}" if b["hashtags"] else "") + ".")
    if b["target_minutes"]:
        out.append(f"Winning long videos run about {b['target_minutes']} minutes.")
    if a["titles"]["question_share_top"] >= 0.5:
        out.append("Most top titles ask a question (how/why/what).")
    out.append(f"Typical video here gets {_fmt(c['median_views_per_day'])} views a day; the best gets {_fmt(c['top_views_per_day'])}.")
    return out


def deep_dive(api_key: str | None, topic: str, phrasing: list[str] | None = None, phrasing_hi: list[str] | None = None,
              now: datetime | None = None) -> dict:
    if not api_key:
        raise ScanError("No YouTube API key. Save it as YOUTUBE_API_KEY in .env first.")
    now = now or datetime.now(timezone.utc)
    api = Api(api_key)
    qs = queries_for(topic, phrasing, phrasing_hi)
    vids, dropped, meta = collect(api, qs, now)
    out = analyse(vids, topic)
    out.update({"generated_at": now.isoformat(timespec="seconds"), "queries": [q for q, _, _ in qs],
                "quota_used": api.units, "discarded": dropped, "found": meta["found"]})
    return out


def for_job(settings, job_id: str, topic: dict, force: bool = False) -> dict | None:
    """The deep-dive for a picked topic, stored in jobs/<id>/topic_intel.json (made once, reused)."""
    import json
    from dotenv import dotenv_values
    p = settings.jobs_dir / job_id / "topic_intel.json"
    if p.exists() and not force:
        try:
            return json.loads(p.read_text(encoding="utf-8"))
        except ValueError:
            pass
    key = dotenv_values(settings.root / ".env").get("YOUTUBE_API_KEY") or settings.youtube_api_key
    if not key:
        return None
    out = deep_dive(key, topic.get("title_idea", ""), topic.get("search_phrasing"), topic.get("search_phrasing_hi"))
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    return out
