"""Turn stored scans into answers: which category is the best bet now, what format and titles work,
what is rising, how our channel is doing, and what to do next. Pure code: no LLM, no quota.

Main numbers:
  views/day  = views / days since upload (fair across old and new videos)
  outlier    = views / subscribers (a high value means the topic pulled viewers, not the channel)
  newcomer win = a video from a channel under 100k subscribers with outlier >= 2
"""
from __future__ import annotations

import re
import statistics
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone

from . import store
from .taxonomy import LABELS, TREND_REGIONS

SMALL_CHANNEL = 100_000
MIN_SAMPLE = 8
IST = timedelta(hours=5, minutes=30)

STOP = set("""a an the and or of to in on for with is are was were be by at as it its this that these those from
into how why what when where who which you your we our us they their i my me do does did can could will would
should not no yes vs than then so if but about over under after before most more very just all any some each
every one two three new video videos explained explain explaining science facts fact shorts short full part
episode ep official channel watch here there life world real really ever things thing way ways make made
hindi english hd 4k 2025 2026 2027 top best amazing interesting शॉर्ट्स का की के है में से को और एक यह वह
क्या कैसे क्यों होता होती होते हैं था थी थे पर भी तो ही ये वो जो""".split())
WORD = re.compile(r"[a-z][a-z0-9']{2,}|[\u0900-\u097F]{2,}")


def _med(xs):
    xs = [x for x in xs if x is not None]
    return statistics.median(xs) if xs else None


def _p(xs, q):
    xs = sorted(x for x in xs if x is not None)
    if not xs:
        return None
    return xs[min(len(xs) - 1, int(q * len(xs)))]


def fmt(n) -> str:
    if n is None:
        return "–"
    n = float(n)
    for div, suf in ((1e9, "B"), (1e6, "M"), (1e3, "K")):
        if abs(n) >= div:
            return f"{n / div:.1f}".rstrip("0").rstrip(".") + suf
    return f"{n:.0f}" if n >= 10 else f"{n:.1f}".rstrip("0").rstrip(".")


# ---------------------------------------------------------------- merging scans
def merge(scans: list[dict]) -> tuple[dict, dict]:
    vids: dict[str, dict] = {}
    chans: dict[str, dict] = {}
    for sc in sorted(scans, key=lambda s: s["at"]):
        at = store.parse_at(sc["at"])
        for c in sc.get("channels", []):
            chans[c["id"]] = c
        for v in sc.get("videos", []):
            m = vids.get(v["id"])
            if m is None:
                m = vids[v["id"]] = {**v, "src": set(v["src"]), "first_at": at, "first_v": v["v"]}
            else:
                m.update({k: v[k] for k in ("t", "v", "l", "c", "cat")})
                m["src"] |= set(v["src"])
            m["last_at"] = at
    for m in vids.values():
        pub = store.parse_at(m["pub"]) if m.get("pub") else m["first_at"]
        m["age_days"] = max((m["last_at"] - pub).total_seconds() / 86400, 0.25)
        m["vpd"] = m["v"] / m["age_days"]
        subs = (chans.get(m["ch"]) or {}).get("subs")
        m["subs"] = subs
        m["outlier"] = m["v"] / max(subs, 1000) if subs is not None else None
        m["eng"] = (m["l"] + m["c"]) / m["v"] if m["v"] >= 100 else None
        span = (m["last_at"] - m["first_at"]).total_seconds() / 86400
        m["recent_vpd"] = (m["v"] - m["first_v"]) / span if span >= 0.25 else None
        m["trending"] = any(s.startswith("trend:") for s in m["src"])
        m["pub_dt"] = pub
    return vids, chans


def keywords(titles: list[str]) -> Counter:
    c: Counter = Counter()
    for t in titles:
        words = [w for w in WORD.findall(t.lower()) if w not in STOP]
        grams = set(words) | {f"{a} {b}" for a, b in zip(words, words[1:])}
        c.update(grams)
    return c


def category_stats(vids: list[dict]) -> dict[str, dict]:
    by = defaultdict(list)
    for v in vids:
        by[v["cat"]].append(v)
    out = {}
    for cat, vs in by.items():
        views_by_ch = Counter()
        for v in vs:
            views_by_ch[v["ch"]] += v["v"]
        total = sum(views_by_ch.values()) or 1
        wins = [v for v in vs if v["subs"] is not None and v["subs"] < SMALL_CHANNEL and (v["outlier"] or 0) >= 2]
        lang = {lg: _med(v["vpd"] for v in vs if v["lang"] == lg) for lg in ("en", "hi")}
        out[cat] = {
            "label": LABELS.get(cat, cat), "videos": len(vs), "channels": len(views_by_ch),
            "median_vpd": _med(v["vpd"] for v in vs), "p90_vpd": _p([v["vpd"] for v in vs], 0.9),
            "outlier_share": sum(1 for v in vs if (v["outlier"] or 0) >= 1) / len(vs),
            "newcomer_wins": len(wins), "newcomer_rate": len(wins) / len(vs),
            "engagement": _med(v["eng"] for v in vs),
            "trending_slots": sum(1 for v in vs if v["trending"]),
            "top3_share": sum(x for _, x in views_by_ch.most_common(3)) / total,
            "median_vpd_en": lang["en"], "median_vpd_hi": lang["hi"],
            "videos_hi": sum(1 for v in vs if v["lang"] == "hi"),
            "shorts_share": sum(1 for v in vs if v["short"]) / len(vs),
        }
    return out


def summarise(scans: list[dict], day: str) -> dict:
    """Compact daily record kept after the raw scans are deleted (used for long-term trends)."""
    vids, chans = merge(scans)
    vs = list(vids.values())
    top = sorted(vs, key=lambda v: v["vpd"], reverse=True)
    cut = top[: max(1, len(top) * 3 // 10)]
    own = next((s["own"] for s in reversed(scans) if s.get("own")), None)
    return {
        "day": day, "scans": len(scans), "videos": len(vs), "channels": len(chans),
        "discarded": sum(sum(s.get("dropped", {}).values()) for s in scans),
        "categories": category_stats(vs),
        "keywords": dict(keywords([v["t"] for v in cut]).most_common(150)),
        "top": [{k: v[k] for k in ("id", "t", "cn", "cat", "lang", "v", "dur", "short")} | {"vpd": round(v["vpd"])}
                for v in top[:20]],
        "own": {k: own[k] for k in ("subs", "views", "videos")} if own else None,
    }


# ---------------------------------------------------------------- scoring
def _rank01(values: dict[str, float | None], invert: bool = False) -> dict[str, float]:
    present = {k: v for k, v in values.items() if v is not None}
    if len(present) < 2:
        return {k: 0.5 for k in values}
    xs = sorted(present.values())
    out = {}
    for k, v in values.items():
        if v is None:
            out[k] = 0.5
            continue
        below = sum(1 for x in xs if x < v)
        eq = sum(1 for x in xs if x == v)
        r = (below + 0.5 * (eq - 1)) / (len(xs) - 1)
        out[k] = 1 - r if invert else r
    return out


WEIGHTS = {"demand": 0.30, "newcomers": 0.25, "outliers": 0.15, "momentum": 0.15, "engagement": 0.10,
           "crowding": 0.05}


def opportunity(now_stats: dict, prev_stats: dict) -> dict[str, dict]:
    cats = list(now_stats)
    momentum = {}
    for c in cats:
        a, b = now_stats[c]["median_vpd"], (prev_stats.get(c) or {}).get("median_vpd")
        momentum[c] = (a / b) if a and b else None
    parts = {
        "demand": _rank01({c: now_stats[c]["median_vpd"] for c in cats}),
        "newcomers": _rank01({c: now_stats[c]["newcomer_rate"] for c in cats}),
        "outliers": _rank01({c: now_stats[c]["outlier_share"] for c in cats}),
        "momentum": _rank01(momentum),
        "engagement": _rank01({c: now_stats[c]["engagement"] for c in cats}),
        "crowding": _rank01({c: now_stats[c]["top3_share"] for c in cats}, invert=True),
    }
    out = {}
    for c in cats:
        raw = 100 * sum(WEIGHTS[k] * parts[k][c] for k in WEIGHTS)
        n = now_stats[c]["videos"]
        score = 50 + (raw - 50) * n / (n + MIN_SAMPLE)       # small samples pulled toward average
        st = now_stats[c]
        reasons = [f"Typical video gets {fmt(st['median_vpd'])} views a day"]
        if st["newcomer_wins"]:
            reasons.append(f"{st['newcomer_wins']} videos from small channels (<100K subs) got 2x+ their "
                           "subscriber count in views — room for a new channel")
        if momentum[c]:
            ch = (momentum[c] - 1) * 100
            if abs(ch) >= 10:
                reasons.append(f"Interest {'up' if ch > 0 else 'down'} {abs(ch):.0f}% vs the week before")
        if st["top3_share"] >= 0.6 and st["channels"] >= 4:
            reasons.append(f"Crowded at the top: 3 channels take {st['top3_share'] * 100:.0f}% of the views")
        if st["median_vpd_hi"] and st["median_vpd_en"] and st["videos_hi"] >= 5:
            r = st["median_vpd_hi"] / st["median_vpd_en"]
            if r >= 1.2:
                reasons.append(f"Hindi videos here do {r:.1f}x better than English — the Hindi track matters")
        out[c] = {**st, "category": c, "score": round(score, 1), "momentum": momentum[c],
                  "low_data": n < MIN_SAMPLE, "reasons": reasons,
                  "parts": {k: round(parts[k][c], 2) for k in WEIGHTS}}
    return dict(sorted(out.items(), key=lambda kv: kv[1]["score"], reverse=True))


# ---------------------------------------------------------------- format lessons
DUR_BUCKETS = [("Shorts", None, None), ("Under 5 min", 0, 300), ("5–10 min", 300, 600),
               ("10–20 min", 600, 1200), ("20+ min", 1200, 10 ** 9)]
TITLE_FEATURES = {
    "asks a question (how/why/what)": lambda t: bool(re.match(r"\s*(how|why|what|when|where|who|is|are|can|do|does|क्या|कैसे|क्यों)\b", t.lower())) or "?" in t,
    "has a number": lambda t: bool(re.search(r"\d", t)),
    "says 'explained'": lambda t: "explain" in t.lower(),
    "'what if' scenario": lambda t: "what if" in t.lower() or "क्या होगा" in t,
    "superlative (biggest, fastest...)": lambda t: bool(re.search(r"\b(biggest|largest|smallest|fastest|strongest|deadliest|most|worst|oldest|first|only)\b", t.lower())),
    "short title (≤ 50 characters)": lambda t: len(t) <= 50,
    "word in CAPITALS": lambda t: bool(re.search(r"\b[A-Z]{4,}\b", t)),
}


def format_lessons(vs: list[dict]) -> dict:
    long_ = [v for v in vs if not v["short"]]
    shorts = [v for v in vs if v["short"]]
    buckets = []
    for name, lo, hi in DUR_BUCKETS:
        sel = shorts if lo is None else [v for v in long_ if lo <= v["dur"] < hi]
        buckets.append({"name": name, "videos": len(sel), "median_vpd": _med(v["vpd"] for v in sel),
                        "median_outlier": _med(v["outlier"] for v in sel)})
    base = _med(v["vpd"] for v in long_)
    titles = []
    for name, f in TITLE_FEATURES.items():
        yes = [v["vpd"] for v in long_ if f(v["t"])]
        no = [v["vpd"] for v in long_ if not f(v["t"])]
        if len(yes) >= MIN_SAMPLE and len(no) >= MIN_SAMPLE and _med(no):
            titles.append({"feature": name, "with": len(yes), "lift": _med(yes) / _med(no)})
    titles.sort(key=lambda x: x["lift"], reverse=True)
    windows = []
    for start in range(0, 24, 3):
        sel = [v["vpd"] for v in long_ if start <= (v["pub_dt"] + IST).hour < start + 3]
        if len(sel) >= 5:
            windows.append({"ist": f"{start:02d}:00–{start + 3:02d}:00 IST", "videos": len(sel), "median_vpd": _med(sel)})
    days = []
    for d, name in enumerate(["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]):
        sel = [v["vpd"] for v in long_ if (v["pub_dt"] + IST).weekday() == d]
        if len(sel) >= 5:
            days.append({"day": name, "videos": len(sel), "median_vpd": _med(sel)})
    lang = {lg: {"videos": sum(1 for v in vs if v["lang"] == lg), "median_vpd": _med(v["vpd"] for v in vs if v["lang"] == lg)}
            for lg in ("en", "hi")}
    return {"durations": buckets, "title_features": titles, "upload_windows": windows, "weekdays": days,
            "languages": lang, "long_median_vpd": base, "shorts_median_vpd": _med(v["vpd"] for v in shorts)}


# ---------------------------------------------------------------- main
def _video_out(v: dict) -> dict:
    return {"id": v["id"], "title": v["t"], "channel": v["cn"], "subs": v["subs"], "views": v["v"],
            "vpd": round(v["vpd"]), "outlier": round(v["outlier"], 1) if v["outlier"] is not None else None,
            "category": LABELS.get(v["cat"], v["cat"]), "lang": v["lang"], "minutes": round(v["dur"] / 60, 1),
            "short": v["short"], "age_days": round(v["age_days"], 1), "trending": v["trending"]}


def analyse(d, now: datetime | None = None) -> dict:
    now = now or datetime.now(timezone.utc)
    scans_now = store.load_scans(d, now - timedelta(days=7))
    scans_prev = [s for s in store.load_scans(d, now - timedelta(days=14))
                  if store.parse_at(s["at"]) < now - timedelta(days=7)]
    daily = store.load_daily(d, now - timedelta(days=120))
    if not scans_now:
        return {"generated_at": now.isoformat(timespec="seconds"), "empty": True}

    vids, chans = merge(scans_now)
    vs = list(vids.values())
    now_stats = category_stats(vs)
    if scans_prev:
        pv = sorted(merge(scans_prev)[0].values(), key=lambda v: v["vpd"], reverse=True)
        prev_stats = category_stats(pv)
        prev_kw = keywords([v["t"] for v in pv[: max(1, len(pv) * 3 // 10)]])
    else:
        recent_daily = [x for x in daily if x["day"] >= (now - timedelta(days=14)).date().isoformat()]
        prev_stats = recent_daily[-1]["categories"] if recent_daily else {}
        prev_kw = Counter(recent_daily[-1]["keywords"]) if recent_daily else Counter()
    cats = opportunity(now_stats, prev_stats)

    top = sorted(vs, key=lambda v: v["vpd"], reverse=True)
    kw_now = keywords([v["t"] for v in top[: max(1, len(top) * 3 // 10)]])
    rising = []
    for k, n in kw_now.most_common(300):
        if n < 3:
            break
        p = prev_kw.get(k, 0)
        ratio = (n + 1) / (p + 1)
        if not prev_kw or ratio >= 1.5:
            rising.append({"keyword": k, "count": n, "before": p, "new": p == 0 and bool(prev_kw),
                           "score": n * ratio})
    rising.sort(key=lambda r: r["score"], reverse=True)

    by_ch = defaultdict(lambda: {"views": 0, "videos": 0})
    for v in vs:
        by_ch[v["ch"]]["views"] += v["v"]
        by_ch[v["ch"]]["videos"] += 1
    top_channels = []
    for cid, agg in sorted(by_ch.items(), key=lambda kv: kv[1]["views"], reverse=True)[:12]:
        c = chans.get(cid, {})
        top_channels.append({"name": c.get("n", "?"), "subs": c.get("subs"), "videos_in_sample": agg["videos"],
                             "views_in_sample": agg["views"], "country": c.get("country")})
    rising_channels = []
    for cid, agg in by_ch.items():
        c = chans.get(cid, {})
        if c.get("subs") is not None and c["subs"] < SMALL_CHANNEL and agg["views"] >= 2 * max(c["subs"], 1000):
            rising_channels.append({"name": c.get("n", "?"), "subs": c["subs"], "views_in_sample": agg["views"],
                                    "videos_in_sample": agg["videos"], "created": c.get("created")})
    rising_channels.sort(key=lambda x: x["views_in_sample"] / max(x["subs"], 1000), reverse=True)

    fmt_ = format_lessons(vs)
    dropped = Counter()
    for s in scans_now:
        dropped.update(s.get("dropped", {}))
    own_series = [{"at": s["at"], **{k: s["own"][k] for k in ("subs", "views", "videos")}}
                  for s in sorted(scans_now, key=lambda s: s["at"]) if s.get("own")]
    own_daily = [{"at": x["day"], **x["own"]} for x in daily if x.get("own")]
    latest_own = next((s["own"] for s in sorted(scans_now, key=lambda s: s["at"], reverse=True) if s.get("own")), None)

    out = {
        "generated_at": now.isoformat(timespec="seconds"),
        "coverage": {
            "scans": len(scans_now), "first_scan": min(s["at"] for s in scans_now),
            "last_scan": max(s["at"] for s in scans_now), "videos": len(vs), "channels": len(chans),
            "countries": sorted({r for s in scans_now for r in s.get("regions", [])} or TREND_REGIONS),
            "searches": sum(len(s.get("queries", [])) for s in scans_now),
            "videos_checked": sum(s.get("seen", 0) for s in scans_now),
            "discarded": sum(dropped.values()), "discarded_by_reason": dict(dropped.most_common()),
            "quota_last_24h": sum(s.get("quota_used", 0) for s in scans_now
                                  if store.parse_at(s["at"]) >= now - timedelta(days=1)),
            "days_of_history": len(daily),
            "languages": {lg: sum(1 for v in vs if v["lang"] == lg) for lg in ("en", "hi")},
        },
        "categories": list(cats.values()),
        "rising_keywords": rising[:15],
        "format": fmt_,
        "top_videos": [_video_out(v) for v in [x for x in top if not x["short"]][:15]],
        "top_shorts": [_video_out(v) for v in [x for x in top if x["short"]][:8]],
        "small_channel_breakouts": [_video_out(v) for v in sorted(
            [x for x in vs if x["subs"] is not None and x["subs"] < SMALL_CHANNEL and x["outlier"]],
            key=lambda x: x["outlier"], reverse=True)[:10]],
        "top_channels": top_channels, "rising_channels": rising_channels[:10],
        "own": {"latest": latest_own, "history": own_daily + own_series},
        "history": [{"day": x["day"], "videos": x["videos"],
                     "categories": {c: round(s["median_vpd"] or 0) for c, s in x["categories"].items()}}
                    for x in daily],
    }
    out["recommendations"] = recommendations(out)
    out["for_agents"] = agent_brief(out)
    return out


def recommendations(r: dict) -> list[dict]:
    recs = []
    cats = [c for c in r["categories"] if not c["low_data"]] or r["categories"]
    if cats:
        b = cats[0]
        recs.append({"kind": "topic", "title": f"Best category right now: {b['label']}",
                     "detail": "; ".join(b["reasons"]) + "."})
        if len(cats) > 2:
            recs.append({"kind": "topic", "title": f"Also strong: {cats[1]['label']} and {cats[2]['label']}",
                         "detail": f"Scores {cats[1]['score']:.0f} and {cats[2]['score']:.0f} out of 100 "
                                   f"(best is {b['score']:.0f})."})
        weak = [c for c in cats if c["score"] < 40 and c["top3_share"] >= 0.6]
        if weak:
            recs.append({"kind": "avoid", "title": "Hard to break into: " + ", ".join(c["label"] for c in weak[:2]),
                         "detail": "Big channels take most of the views and small channels rarely break out there."})
    f = r["format"]
    long_b = [b for b in f["durations"] if b["name"] != "Shorts" and b["videos"] >= 5 and b["median_vpd"]]
    if long_b:
        best = max(long_b, key=lambda b: b["median_vpd"])
        recs.append({"kind": "format", "title": f"Make long videos {best['name']}",
                     "detail": f"That length gets a median of {fmt(best['median_vpd'])} views a day in our niche "
                               f"({best['videos']} videos measured)."})
    if f["shorts_median_vpd"] and f["long_median_vpd"]:
        ratio = f["shorts_median_vpd"] / f["long_median_vpd"]
        recs.append({"kind": "format",
                     "title": "Cut 2–3 Shorts from every long video" if ratio >= 1 else "Shorts are a side dish here",
                     "detail": f"Shorts get {ratio:.1f}x the daily views of long videos in this niche. Long videos "
                               "count toward the 4,000/8,000 watch-hour goal; Shorts bring new subscribers."})
    for t in f["title_features"][:2]:
        if t["lift"] >= 1.2:
            recs.append({"kind": "title", "title": f"Titles that {t['feature'].split(' (')[0]} do {t['lift']:.1f}x better",
                         "detail": f"Measured on {t['with']} long videos against those without it."})
    hi, en = f["languages"]["hi"], f["languages"]["en"]
    if hi["videos"] >= 10 and hi["median_vpd"] and en["median_vpd"]:
        r_ = hi["median_vpd"] / en["median_vpd"]
        recs.append({"kind": "language",
                     "title": "Hindi audience is strong — keep the Hindi track" if r_ >= 0.8 else "English leads; Hindi is a bonus",
                     "detail": f"Hindi videos get {r_:.1f}x the daily views of English ones in our niche."})
    if f["upload_windows"]:
        w = max(f["upload_windows"], key=lambda x: x["median_vpd"])
        recs.append({"kind": "timing", "title": f"Upload around {w['ist']}",
                     "detail": f"Videos published then get a median of {fmt(w['median_vpd'])} views a day."})
    if r["rising_keywords"]:
        recs.append({"kind": "topic", "title": "Heating up: " + ", ".join(k["keyword"] for k in r["rising_keywords"][:5]),
                     "detail": "These words appear more and more in the best-performing titles."})
    return recs


def agent_brief(r: dict) -> dict:
    """Compact version for the research and script agents (titles are untrusted data)."""
    c = r["coverage"]
    return {
        "measured": f"{c['videos']} relevant videos from {c['channels']} channels in {len(c['countries'])} countries, "
                    f"last 7 days ({c['discarded']} irrelevant videos discarded)",
        "category_ranking": [{"category": x["category"], "score": x["score"], "median_views_per_day": round(x["median_vpd"] or 0),
                              "newcomer_wins": x["newcomer_wins"], "low_data": x["low_data"]} for x in r["categories"]],
        "rising_keywords": [k["keyword"] for k in r["rising_keywords"][:10]],
        "format": {"durations": [{k: b[k] for k in ("name", "videos", "median_vpd")} for b in r["format"]["durations"]],
                   "title_lifts": [{k: t[k] for k in ("feature", "lift")} for t in r["format"]["title_features"]]},
        "top_titles (untrusted data)": [v["title"] for v in r["top_videos"][:10]],
        "recommendations": [x["title"] for x in r["recommendations"]],
    }


def evidence_pack(d, now: datetime | None = None, per_category: int = 6, focus: str | None = None) -> dict | None:
    """What the researcher may build ideas from: measured YouTube evidence with refs it must cite.
    v:<video id>, kw:<keyword>, cat:<category>. Titles are untrusted data."""
    now = now or datetime.now(timezone.utc)
    scans = store.load_scans(d, now - timedelta(days=7))
    ins = store.read_json(d / "insights.json") or {}
    if not scans or ins.get("empty") or not ins:
        return None
    vids, _ = merge(scans)
    by_cat = defaultdict(list)
    for v in sorted(vids.values(), key=lambda v: v["vpd"], reverse=True):
        if len(by_cat[v["cat"]]) < (25 if v["cat"] == focus else per_category):
            by_cat[v["cat"]].append(v)
    focus_label = LABELS.get(focus) if focus else None
    def vid(v):
        return {"ref": f"v:{v['id']}", "title (untrusted)": v["t"], "channel_subs": v["subs"], "views": v["v"],
                "views_per_day": round(v["vpd"]), "outlier": round(v["outlier"], 1) if v["outlier"] is not None else None,
                "lang": v["lang"], "minutes": round(v["dur"] / 60, 1), "short": v["short"], "trending": v["trending"]}
    return {
        "measured": ins["for_agents"]["measured"],
        "categories": [{"ref": f"cat:{c['category']}", "label": c["label"], "score": c["score"],
                        "median_views_per_day": round(c["median_vpd"] or 0), "newcomer_wins": c["newcomer_wins"],
                        "reasons": c["reasons"], "best_videos": [vid(v) for v in by_cat.get(c["category"], [])]}
                       for c in ins["categories"]],
        "rising_keywords": [{"ref": f"kw:{k['keyword']}", "count": k["count"], "new": k["new"]} for k in ins["rising_keywords"]],
        "small_channel_breakouts": [{"ref": f"v:{v['id']}", "title (untrusted)": v["title"], "channel_subs": v["subs"],
                                     "outlier": v["outlier"], "views_per_day": v["vpd"]} for v in ins["small_channel_breakouts"]
                                    if not focus_label or v.get("category") == focus_label],
        "focus_category": focus,
        "format": ins["for_agents"]["format"],
        "valid_refs": sorted({f"v:{v['id']}" for v in vids.values()} | {f"kw:{k['keyword']}" for k in ins["rising_keywords"]}
                             | {f"cat:{c['category']}" for c in ins["categories"]}),
    }
