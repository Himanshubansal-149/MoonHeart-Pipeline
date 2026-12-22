"""Wikipedia reader interest: a free, real, global demand signal (English + Hindi)."""
from __future__ import annotations

import urllib.parse
from datetime import date, timedelta

from . import http

SKIP_PREFIX = ("Special:", "Wikipedia:", "File:", "Portal:", "Help:", "Category:", "Template:", "Talk:")
SKIP_EXACT = {"Main_Page", "-", "Undefined"}


def resolve(title: str) -> tuple[str | None, str | None]:
    """English canonical title (following redirects) and the Hindi article title, if one exists."""
    q = urllib.parse.urlencode({"action": "query", "titles": title, "prop": "langlinks", "lllang": "hi",
                                "redirects": 1, "format": "json"})
    d = http.get_json(f"https://en.wikipedia.org/w/api.php?{q}") or {}
    pages = (d.get("query") or {}).get("pages") or {}
    for pid, p in pages.items():
        if pid == "-1" or "missing" in p:
            return None, None
        hi = next((l.get("*") for l in p.get("langlinks", []) if l.get("lang") == "hi"), None)
        return p.get("title"), hi
    return None, None


def pageviews(title: str, project: str = "en.wikipedia", days: int = 90, today: date | None = None) -> dict | None:
    end = (today or date.today()) - timedelta(days=2)        # data lags 1-2 days
    start = end - timedelta(days=days - 1)
    art = urllib.parse.quote(title.replace(" ", "_"), safe="")
    url = (f"https://wikimedia.org/api/rest_v1/metrics/pageviews/per-article/{project}/all-access/user/"
           f"{art}/daily/{start:%Y%m%d}/{end:%Y%m%d}")
    d = http.get_json(url)
    if not d or not d.get("items"):
        return None
    views = [i["views"] for i in d["items"]]
    last30, prev = sum(views[-30:]), views[:-30]
    prev_avg30 = (sum(prev) / len(prev) * 30) if prev else 0
    return {
        "total_90d": sum(views),
        "daily_avg": round(sum(views) / len(views), 1),
        "last_30d": last30,
        "trend": round(last30 / prev_avg30, 2) if prev_avg30 else None,   # >1 rising, <1 falling
        "peak_day": max(views),
    }


def trending(today: date | None = None, days: int = 3, limit: int = 60) -> list[dict]:
    """Most-read English Wikipedia articles over the last few days: what the world is curious about now."""
    agg: dict[str, int] = {}
    base = (today or date.today()) - timedelta(days=2)
    for k in range(days):
        d = base - timedelta(days=k)
        data = http.get_json(f"https://wikimedia.org/api/rest_v1/metrics/pageviews/top/en.wikipedia/all-access/"
                             f"{d:%Y/%m/%d}")
        for a in ((data or {}).get("items") or [{}])[0].get("articles", []):
            name = a["article"]
            if name in SKIP_EXACT or name.startswith(SKIP_PREFIX):
                continue
            agg[name] = agg.get(name, 0) + a["views"]
    top = sorted(agg.items(), key=lambda kv: kv[1], reverse=True)[:limit]
    return [{"article": n.replace("_", " "), "views": v} for n, v in top]


def interest(articles: list[str], today: date | None = None) -> dict:
    """Combined English + Hindi interest for a candidate's articles."""
    en_total, hi_total, trends, found, hi_found, errors = 0, 0, [], [], [], []
    for a in articles[:3]:
        try:
            canon, hi = resolve(a)
        except http.HttpError as e:          # one bad article must not lose the others
            errors.append(f"{a}: {e.status}")
            continue
        if not canon:
            errors.append(f"{a}: no such article")
            continue
        found.append(canon)
        try:
            pv = pageviews(canon, today=today)
        except http.HttpError as e:
            errors.append(f"{canon} views: {e.status}")
            pv = None
        if pv:
            en_total += pv["total_90d"]
            if pv["trend"] is not None:
                trends.append((pv["trend"], pv["total_90d"]))
        if hi:
            hi_found.append(hi)
            try:
                hpv = pageviews(hi, project="hi.wikipedia", today=today)
            except http.HttpError as e:
                errors.append(f"{hi} (hi) views: {e.status}")
                hpv = None
            if hpv:
                hi_total += hpv["total_90d"]
    w = sum(t[1] for t in trends)
    trend = round(sum(t[0] * t[1] for t in trends) / w, 2) if w else None
    if not found and errors:
        raise http.HttpError(None, "wikipedia", "; ".join(errors))
    return {"articles_found": found, "hindi_articles": hi_found, "en_views_90d": en_total,
            "hi_views_90d": hi_total, "trend": trend, "lookup_errors": errors}
