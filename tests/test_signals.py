from datetime import datetime, timezone

from ytp import ranking
from ytp.signals import http, youtube

from .conftest import topic


def test_youtube_competition_metrics(monkeypatch):
    now = datetime(2026, 12, 22, tzinfo=timezone.utc)

    def fake(url, ttl_s=86400, timeout=20):
        if "/search?" in url:
            return {"items": [{"id": {"videoId": v}} for v in ("a", "b", "c")]}
        if "/videos?" in url:
            mk = lambda vid, views, ch, date: {"id": vid, "statistics": {"viewCount": str(views)},  # noqa: E731
                                               "snippet": {"title": f"t{vid}", "channelId": ch, "publishedAt": date}}
            return {"items": [mk("a", 1_000_000, "big", "2020-01-01T00:00:00Z"),
                              mk("b", 500_000, "small", "2026-06-01T00:00:00Z"),
                              mk("c", 2_000, "small", "2026-11-01T00:00:00Z")]}
        if "/channels?" in url:
            return {"items": [{"id": "big", "statistics": {"subscriberCount": "5000000"}},
                              {"id": "small", "statistics": {"subscriberCount": "10000"}}]}
        raise AssertionError(url)

    monkeypatch.setattr(http, "get_json", fake)
    r = youtube.competition("how gps works", "KEY", now=now)
    assert r["videos"] == 3 and r["median_views"] == 500_000 and r["max_views"] == 1_000_000
    assert r["best_outlier"] == 50.0 and r["best_outlier_title"] == "tb"   # small channel, big views
    assert r["uploads_last_12m"] == 2


def test_api_key_never_in_redacted_url():
    assert "SECRET" not in http.redact("https://x.googleapis.com/v3/search?q=a&key=SECRET")


def test_private_addresses_refused():
    assert not http.is_public_http_url("http://127.0.0.1/admin")
    assert not http.is_public_http_url("http://localhost:8080/")
    assert not http.is_public_http_url("file:///etc/passwd")
    assert not http.is_public_http_url("http://10.0.0.5/")


def _sig(**by_cid):
    return {"candidates": {cid: v for cid, v in by_cid.items()}}


def test_ranking_uses_measured_data_and_renormalises():
    w = ranking.DEFAULT_WEIGHTS
    a, b = topic(1), topic(2)            # visualisable, no penalties
    b["scores"] = dict(a["scores"])
    sig = _sig(c01={"wikipedia": {"en_views_90d": 100, "hi_views_90d": 0, "trend": 0.8}},
               c02={"wikipedia": {"en_views_90d": 90000, "hi_views_90d": 5000, "trend": 1.6}})
    (sa, ba), (sb, bb) = ranking.rank([a, b], sig, w)
    assert sb > sa                        # more real interest wins
    assert "yt_outlier" not in ba         # no YouTube data: weight dropped, not counted as zero
    assert abs(sum(v for k, v in ba.items() if not k.startswith("penalty")) - sa) < 0.5


def test_ranking_penalties():
    w = ranking.DEFAULT_WEIGHTS
    t = topic(3)                          # i % 3 == 0 -> not visualisable
    t["confidence"] = "low"
    t["_sources_loading"] = 0
    (_, br), = ranking.rank([t], {"candidates": {}}, w)
    assert br["penalty_not_visualisable"] == -15 and br["penalty_low_confidence"] == -5
    assert br["penalty_no_loading_source"] == -10


def test_weights_file_created_and_merged(tmp_path):
    p = tmp_path / "w.json"
    w = ranking.load_weights(p)
    assert p.exists() and w["measured"]["wiki_interest"] == 0.10
    p.write_text('{"judgement": {"demand": 0.5}}')
    w2 = ranking.load_weights(p)
    assert w2["judgement"]["demand"] == 0.5 and "curiosity_gap" in w2["judgement"] and "penalties" in w2
