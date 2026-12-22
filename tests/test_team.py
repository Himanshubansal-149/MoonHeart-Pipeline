import json
import urllib.parse
from datetime import datetime, timedelta, timezone

import pytest

from ytp.agents.base import Ctx
from ytp.signals import http
from ytp.team import picker, scout

from .conftest import FakeRunner

NOW = datetime(2026, 12, 23, 12, 0, tzinfo=timezone.utc)


def iso(dt):
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


# id, title, seconds, vertical, views, channel, hours old
VIDS = [(f"short{i:06d}", f"What if a black hole hit Earth part {i}?", 30, True, 100_000 * (i + 1), f"UCch{i % 5:03d}", 24 * (1 + i % 9))
        for i in range(30)]
VIDS += [
    ("longvid0001", "How big is the universe? Full documentary", 1200, False, 900_000, "UCch000", 72),
    ("astro000001", "Daily horoscope: zodiac signs and the moon", 30, True, 2_000_000, "UCch001", 10),
    ("gamevid0001", "Minecraft space station gameplay", 40, True, 3_000_000, "UCch002", 10),
    ("oldvid00001", "Neutron star facts", 20, True, 5_000_000, "UCch003", 24 * 60),
    ("reference01", "Does the Sun Really Pull the Planets?", 12, True, 858_000, "UCref01", 24 * 90),
    ("bengali0001", "কেন প্রতি বছর Black Hole এ পড়ে যায়", 40, True, 9_000_000, "UCch004", 20),
]
SUBS = {f"UCch{i:03d}": 10_000 * (i + 1) for i in range(5)} | {"UCref01": 34_700}


def fake_api(now, growth=1.0):
    by_id = {v[0]: v for v in VIDS}

    def get_json(url, ttl_s=0, timeout=20):
        u = urllib.parse.urlsplit(url)
        q = dict(urllib.parse.parse_qsl(u.query))
        path = u.path.rsplit("/", 1)[-1]
        if path == "search":
            return {"items": [{"id": {"videoId": v[0]}} for v in VIDS if v[0] != "reference01"]}
        if path == "playlistItems":
            return {"items": [{"contentDetails": {"videoId": "short000001", "videoPublishedAt": iso(now)}}]}
        if path == "videos":
            out = []
            for vid in q["id"].split(","):
                if vid not in by_id:
                    continue
                _, title, secs, vert, views, ch, age = by_id[vid]
                out.append({"id": vid, "snippet": {"title": title, "description": "space facts", "tags": ["space"],
                                                   "channelId": ch, "channelTitle": ch,
                                                   "publishedAt": iso(NOW - timedelta(hours=age))},
                            "contentDetails": {"duration": f"PT{secs}S"},
                            "statistics": {"viewCount": str(int(views * growth)), "likeCount": str(views // 50),
                                           "commentCount": "100"},
                            "player": {"embedWidth": "608" if vert else "1920", "embedHeight": "1080"}})
            return {"items": out}
        if path == "channels":
            return {"items": [{"id": c, "snippet": {"title": c}, "statistics": {"subscriberCount": str(SUBS[c]),
                                                                              "videoCount": "50"}}
                              for c in q["id"].split(",") if c in SUBS]}
        raise AssertionError(url)
    return get_json


@pytest.fixture
def scouted(settings, monkeypatch):
    (settings.root / "refrence").mkdir()
    (settings.root / "refrence" / "ref.md").write_text("https://www.youtube.com/shorts/reference01\n", encoding="utf-8")
    monkeypatch.setattr(http, "get_json", fake_api(NOW))
    st = scout.run(settings.intel_dir, settings.root, "key", now=NOW)
    return settings, st


def test_scout_keeps_niche_shorts_and_drops_the_rest(scouted):
    settings, st = scouted
    cat = scout.load(settings.intel_dir)
    items = cat["items"]
    assert "astro000001" not in items and "gamevid0001" not in items         # astrology and games dropped
    assert "oldvid00001" not in items                                         # older than 30 days forgotten
    assert items["reference01"]["reference"]                                  # owner's reference always kept
    assert items["short000003"]["short"] and not items["longvid0001"]["short"]  # vertical <= 3 min = Short
    assert cat["channels"]["UCref01"]["watch"]                                # reference channel watched
    assert st["quota_used"] >= 500 and st["dropped"]["excluded"] == 2
    assert json.loads((settings.intel_dir / "scout" / "status.json").read_text())["kept"] == st["kept"]


def test_scout_tracks_speed_across_runs(scouted, monkeypatch):
    settings, _ = scouted
    later = NOW + timedelta(hours=6)
    monkeypatch.setattr(http, "get_json", fake_api(later, growth=1.5))
    scout.run(settings.intel_dir, settings.root, "key", now=later)
    cat = scout.load(settings.intel_dir)
    it = cat["items"]["short000009"]
    assert len(it["snaps"]) == 2
    m = scout.metrics(it, cat["channels"], later)
    assert m["recent_views_per_hour"] == round(1_000_000 * 0.5 / 6)            # growth between the two runs
    assert m["views_per_sub"] == round(1_500_000 / 50_000, 1)


def test_scout_needs_a_key(settings):
    from ytp.intel.scan import ScanError
    with pytest.raises(ScanError):
        scout.run(settings.intel_dir, settings.root, "", now=NOW)


def picks(ids, best=None, subject=lambda i: f"subject {i}"):
    return {"top10": [{"id": v, "rank": i + 1, "subject": subject(i), "hook": "What if a black hole hit Earth?",
                       "why_it_works": "fast growth and a strong what-if hook with 3x its subscribers",
                       "our_better_version": "escalate step by step and end on a looping twist",
                       "animated_visual_plan": "3D animated black hole approaching an animated Earth"}
                      for i, v in enumerate(ids)],
            "best_id": best or ids[0], "best_reason": "highest speed and the cleanest hook to animate",
            "messages": [], "self_check": []}


def test_picker_ranks_by_numbers_and_skips_unreadable(scouted):
    settings, _ = scouted
    ranked = picker.rank(settings.intel_dir, NOW)
    ids = [r["id"] for r in ranked]
    assert "bengali0001" not in ids and "reference01" not in ids and "longvid0001" not in ids
    assert ranked[0]["score"] >= ranked[-1]["score"]


def test_picker_choice_is_checked_and_saved(scouted, db):
    settings, _ = scouted
    ranked = [r["id"] for r in picker.rank(settings.intel_dir, NOW)]
    bad = picks(["notacandida"] + ranked[1:10], subject=lambda i: "black holes")
    good = picks(ranked[:10], best=ranked[2])
    r = FakeRunner([bad, good])
    out = picker.PickerAgent().pick(Ctx(settings, db, r), now=NOW)
    assert "not in the candidates" in r.calls[1]["prompt"] and "same subject" in r.calls[1]["prompt"]
    assert r.calls[0]["tools"] == [] and "owner_reference_shorts" in r.calls[0]["prompt"]
    assert out["best"]["id"] == ranked[2] and len(out["top10"]) == 10
    assert out["top10"][0]["description"] and out["top10"][0]["tags"] == ["space"]
    saved = picker.latest(settings.root)
    assert saved["best"]["id"] == ranked[2]
    # the best pick is never offered again
    r2 = FakeRunner([picks(ranked[:10], best=ranked[2]), picks([x for x in ranked if x != ranked[2]][:10])])
    out2 = picker.PickerAgent().pick(Ctx(settings, db, r2), now=NOW + timedelta(hours=1))
    assert ranked[2] not in r2.calls[0]["prompt"].split("never_pick_again")[0]
    assert out2["best"]["id"] != ranked[2]


def test_picker_waits_for_enough_data(settings, db):
    from ytp.agents.base import AgentFailed
    with pytest.raises(AgentFailed, match="Scout needs to run first"):
        picker.PickerAgent().pick(Ctx(settings, db, FakeRunner([])), now=NOW)


def test_dashboard_shows_top_shorts(scouted):
    from ytp.dashboard import views
    settings, _ = scouted
    d = views.shorts(settings)
    assert d["shorts"] >= 30 and d["picks"] is None and d["channels_watched"] >= 1
    with pytest.raises(ValueError):
        views.team_run(settings, "rm -rf")
