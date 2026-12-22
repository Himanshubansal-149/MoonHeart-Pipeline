import json
import urllib.parse
from datetime import datetime, timedelta, timezone

import pytest

from ytp.intel import analyse, run, scan, store, taxonomy as tx
from ytp.signals import http

NOW = datetime(2026, 12, 22, 9, 0, tzinfo=timezone.utc)

# a little fake YouTube: (id, title, lang, ytcat, channel, views, age_days, seconds)
VIDEOS = [
    ("v01", "Why black holes are scarier than you think", "en", "28", "chA", 900_000, 5, 720),
    ("v02", "How big is the universe? Explained", "en", "27", "chB", 400_000, 10, 840),
    ("v03", "What if the Moon disappeared?", "en", "28", "chSmall", 300_000, 3, 610),
    ("v04", "ब्लैक होल का रहस्य क्या है", "hi", "27", "chHi", 500_000, 4, 660),
    ("v05", "How volcanoes work", "en", "28", "chA", 120_000, 12, 480),
    ("v06", "Why earthquakes happen #shorts", "en", "28", "chB", 800_000, 2, 45),
    ("v07", "How the internet works", "en", "28", "chSmall", 50_000, 20, 900),
    ("v08", "Official Music Video - Starlight", "en", "10", "chMusic", 9_000_000, 2, 200),
    ("v09", "Minecraft space gameplay", "en", "20", "chGame", 2_000_000, 2, 1500),
    ("v10", "Explicación del universo", "es", "27", "chEs", 100_000, 3, 700),
    ("v11", "My morning vlog", "en", "22", "chVlog", 70_000, 1, 600),
    ("v12", "How the brain stores memory", "en", "27", "chB", 200_000, 6, 1300),
    ("v13", "iPhone 18 review: worth it?", "en", "28", "chTech", 3_000_000, 4, 900),
    ("v14", "Nursery rhymes for kids", "en", "27", "chKids", 5_000_000, 2, 300),
]
CHANNELS = {"chA": 2_000_000, "chB": 800_000, "chSmall": 20_000, "chHi": 300_000, "chMusic": 5_000_000,
            "chGame": 1_000_000, "chEs": 50_000, "chVlog": 10_000, "chTech": 9_000_000, "chKids": 10_000_000}


def _item(v, now):
    vid, title, lang, cat, ch, views, age, secs = v
    return {"id": vid, "snippet": {"title": title, "channelId": ch, "channelTitle": ch.upper(),
                                   "categoryId": cat, "defaultAudioLanguage": lang,
                                   "publishedAt": (now - timedelta(days=age)).strftime("%Y-%m-%dT%H:%M:%SZ"),
                                   "tags": [], "description": ""},
            "statistics": {"viewCount": str(views), "likeCount": str(views // 30), "commentCount": str(views // 500)},
            "contentDetails": {"duration": f"PT{secs // 60}M{secs % 60}S"}, "status": {"madeForKids": "kids" in title.lower()}}


def fake_youtube(now, bad_key=False, own=True):
    def get_json(url, ttl_s=86400, timeout=20):
        u = urllib.parse.urlsplit(url)
        q = dict(urllib.parse.parse_qsl(u.query))
        path = u.path.rsplit("/", 1)[-1]
        if bad_key:
            raise http.HttpError(400, url)
        if path == "videoCategories":
            return {"items": []}
        if path == "videos" and q.get("chart"):
            if q["regionCode"] in ("US", "IN"):
                return {"items": [_item(v, now) for v in VIDEOS[:7] + VIDEOS[7:9] + VIDEOS[12:]]}
            return {"items": []}
        if path == "search":
            return {"items": [{"id": {"videoId": v[0]}} for v in VIDEOS]}
        if path == "videos":
            ids = q["id"].split(",")
            if "own1" in ids:
                return {"items": [{"id": "own1", "snippet": {"title": "Our first video", "publishedAt": "2026-12-20T10:00:00Z"},
                                   "statistics": {"viewCount": "120"}, "contentDetails": {"duration": "PT9M"}}]}
            return {"items": [_item(v, now) for v in VIDEOS if v[0] in ids]}
        if path == "channels":
            if q.get("id") == "UCown":
                return {"items": [{"statistics": {"subscriberCount": "12", "viewCount": "150", "videoCount": "1"},
                                   "contentDetails": {"relatedPlaylists": {"uploads": "UUown"}}}]} if own else {"items": []}
            return {"items": [{"id": c, "snippet": {"title": c.upper()},
                               "statistics": {"subscriberCount": str(CHANNELS[c]), "videoCount": "100", "viewCount": "1"}}
                              for c in q["id"].split(",") if c in CHANNELS]}
        if path == "playlistItems":
            return {"items": [{"contentDetails": {"videoId": "own1"}}]}
        raise AssertionError(url)
    return get_json


@pytest.fixture
def yt(monkeypatch):
    def use(now=NOW, **kw):
        monkeypatch.setattr(http, "get_json", fake_youtube(now, **kw))
    return use


# ---------------------------------------------------------------- relevance
def test_irrelevant_videos_are_discarded_not_stored(yt):
    yt()
    r = scan.scan("k", "UCown", now=NOW)
    ids = {v["id"] for v in r["videos"]}
    assert ids == {"v01", "v02", "v03", "v04", "v05", "v06", "v07", "v12"}
    assert r["dropped"] == {"off-niche YouTube category": 2, "not about science or technology": 1, "not English or Hindi": 1,
                            "format we never make": 1, "made for kids": 1}
    assert r["seen"] == 14 and r["kept"] == 8
    assert r["quota_used"] == 1 + 20 + 4 * 100 + 1 + 1 + 3   # check, trending, searches, new-video details, channels, own
    assert next(v for v in r["videos"] if v["id"] == "v06")["short"] is True
    assert next(v for v in r["videos"] if v["id"] == "v04")["lang"] == "hi"
    assert r["own"]["subs"] == 12 and r["own"]["recent"][0]["t"] == "Our first video"


def test_classifier_examples():
    assert tx.classify("How do black holes form?", [], "28")[0] == "space"
    assert tx.classify("Why is the sky blue", [], "22")[0] is None          # generic words only, off-niche cat
    assert tx.classify("Why is the sky blue", [], "27")[0] == "everyday_life"
    assert tx.classify("Flat earth proof", [], "27") == (None, "format we never make")
    assert tx.language("ज्वालामुखी कैसे फटता है", None, None) == "hi"
    assert tx.language("Volcano facts", None, None) == "en"
    assert tx.language("Volcán", "es", None) is None
    assert scan.duration_s("PT1H2M3S") == 3723 and scan.duration_s("PT45S") == 45


def test_every_query_rotates_through_in_a_day():
    seen = set()
    for h in range(0, 24, 3):
        seen |= {q for q in scan.rotation(NOW + timedelta(hours=h))}
    assert len(seen) == len(tx.QUERIES) or len(seen) >= 8 * scan.QUERIES_PER_RUN
    assert {c for c, _, _ in tx.QUERIES} == set(tx.LABELS)


# ---------------------------------------------------------------- run, store, analyse
def test_run_stores_analyses_and_recommends(tmp_path, yt):
    for i in range(3):
        yt(NOW + timedelta(hours=3 * i))
        st = run.run_once(tmp_path, "k", "UCown", now=NOW + timedelta(hours=3 * i))
        assert st["ok"] and st["kept"] == 8
    assert len(list((tmp_path / "scans").rglob("*.json.gz"))) == 3
    r = json.loads((tmp_path / "insights.json").read_text(encoding="utf-8"))
    c = r["coverage"]
    assert c["videos"] == 8 and c["channels"] == 4 and c["scans"] == 3 and c["discarded"] == 18
    assert c["languages"] == {"en": 7, "hi": 1}
    cats = {x["category"]: x for x in r["categories"]}
    assert cats["space"]["videos"] == 4 and cats["space"]["newcomer_wins"] == 1      # v03 from a 20k channel
    assert [x["score"] for x in r["categories"]] == sorted((x["score"] for x in r["categories"]), reverse=True)
    assert r["top_videos"][0]["title"].startswith("Why black holes") and r["top_shorts"][0]["short"]
    assert r["small_channel_breakouts"][0]["channel"] == "CHSMALL"
    assert r["recommendations"] and r["recommendations"][0]["title"].startswith("Best category right now")
    assert r["own"]["latest"]["subs"] == 12 and len(r["own"]["history"]) == 3
    assert r["for_agents"]["category_ranking"][0]["category"] == r["categories"][0]["category"]
    assert json.loads((tmp_path / "status.json").read_text())["ok"] is True


def test_bad_key_stores_nothing_and_says_what_to_do(tmp_path, yt):
    yt(bad_key=True)
    st = run.run_once(tmp_path, "bad", now=NOW)
    assert st["ok"] is False and "API key" in st["problem"]
    assert not (tmp_path / "scans").exists() and not (tmp_path / "insights.json").exists()


def test_old_raw_scans_roll_into_daily_summaries(tmp_path, yt):
    old = NOW - timedelta(days=20)
    yt(old)
    run.run_once(tmp_path, "k", now=old)
    yt(NOW)
    st = run.run_once(tmp_path, "k", now=NOW)
    assert st["pruned"]["rolled_days"] == 1
    days = [p.name for p in (tmp_path / "scans").iterdir()]
    assert days == [NOW.date().isoformat()]
    daily = json.loads((tmp_path / "daily" / f"{old.date().isoformat()}.json").read_text(encoding="utf-8"))
    assert daily["videos"] == 8 and "space" in daily["categories"] and daily["top"]
    r = json.loads((tmp_path / "insights.json").read_text(encoding="utf-8"))
    assert r["coverage"]["days_of_history"] == 1 and r["history"][0]["day"] == old.date().isoformat()


def test_momentum_compares_with_the_week_before(tmp_path, yt):
    yt(NOW - timedelta(days=9))
    run.run_once(tmp_path, "k", now=NOW - timedelta(days=9))
    yt(NOW)
    run.run_once(tmp_path, "k", now=NOW)
    r = json.loads((tmp_path / "insights.json").read_text(encoding="utf-8"))
    assert all(x["momentum"] is not None for x in r["categories"])


# ---------------------------------------------------------------- research uses it
def test_research_ranking_uses_market_scores(settings, db, monkeypatch, yt):
    yt()
    run.run_once(settings.intel_dir, "k", now=NOW)
    from ytp.signals import http as h
    from .conftest import fake_get_json
    monkeypatch.setattr(h, "get_json", fake_get_json)
    from .test_pipeline import research_done
    _, r, _, job = research_done(settings, db)
    assert "market_intelligence" in r.calls[0]["prompt"] and "category_ranking" in r.calls[0]["prompt"]
    sig = json.loads((settings.jobs_dir / job.id / "signals.json").read_text(encoding="utf-8"))
    assert sig["coverage"]["market"] and any("market" in c for c in sig["candidates"].values())
    rep = json.loads((settings.jobs_dir / job.id / "topics.json").read_text(encoding="utf-8"))
    assert "market_category" in rep["topics"][0]["rank_breakdown"]
