import json
import urllib.parse
from datetime import datetime, timedelta, timezone

import pytest

from ytp.intel import deepdive
from ytp.signals import http
from ytp.states import State

NOW = datetime(2026, 12, 22, 9, 0, tzinfo=timezone.utc)
GOOD_DESC = ("Why do black holes bend light? In this video we explain gravity, light and event horizons.\n\n"
             "0:00 Intro\n1:20 Gravity\n4:10 Light\n\nSources: https://nasa.gov\n#blackhole #space #science " + "x" * 600)


def make_videos():
    vids = []
    for i in range(40):
        good = i < 8                                       # the 8 best share tags and long descriptions
        vids.append({
            "id": f"d{i:02d}", "views": (2_000_000 if good else 20_000) // (1 + i % 3),
            "title": f"How black holes bend light {i}" if good else f"Black hole facts part {i}",
            "tags": ["black hole", "space", "astronomy", "gravity"] if good else ["space", "facts", f"misc{i}"],
            "desc": GOOD_DESC if good else "short description",
            "lang": "hi" if i % 10 == 0 else "en", "subs": 30_000 if i == 2 else 900_000,
            "secs": 720 if good else 300, "age": 30 + i,
        })
    vids.append({"id": "song1", "views": 9_000_000, "title": "Black Hole Sun official music video", "tags": [],
                 "desc": "", "lang": "en", "subs": 5_000_000, "secs": 300, "age": 10})
    return vids


def fake(now=NOW):
    vids = {v["id"]: v for v in make_videos()}

    def get_json(url, ttl_s=0, timeout=20):
        if "googleapis.com/youtube" not in url:
            from .conftest import fake_get_json
            return fake_get_json(url)
        u = urllib.parse.urlsplit(url)
        q = dict(urllib.parse.parse_qsl(u.query))
        path = u.path.rsplit("/", 1)[-1]
        if path == "search":
            return {"items": [{"id": {"videoId": k}} for k in vids]}
        if path == "videos":
            out = []
            for k in q["id"].split(","):
                v = vids[k]
                out.append({"id": k, "snippet": {"title": v["title"], "channelId": f"ch{k}", "channelTitle": f"Chan {k}",
                                                 "description": v["desc"], "tags": v["tags"], "defaultAudioLanguage": v["lang"],
                                                 "categoryId": "10" if k == "song1" else "28",
                                                 "publishedAt": (now - timedelta(days=v["age"])).strftime("%Y-%m-%dT%H:%M:%SZ")},
                            "statistics": {"viewCount": str(v["views"]), "likeCount": "10", "commentCount": "1"},
                            "contentDetails": {"duration": f"PT{v['secs'] // 60}M{v['secs'] % 60}S"}})
            return {"items": out}
        if path == "channels":
            return {"items": [{"id": c, "statistics": {"subscriberCount": str(vids[c[2:]]["subs"])}} for c in q["id"].split(",")]}
        raise AssertionError(url)
    return get_json


@pytest.fixture
def yt(monkeypatch):
    monkeypatch.setattr(http, "get_json", fake())


def test_deep_dive_learns_tags_descriptions_and_competition(yt):
    a = deepdive.deep_dive("k", "how black holes bend light", ["black hole light"], ["ब्लैक होल"], now=NOW)
    assert a["coverage"]["videos"] == 40 and a["discarded"] == {"off-topic format": 1}
    assert a["queries"] == ["black hole light", "how black holes bend light", "black hole light", "ब्लैक होल"]
    assert a["quota_used"] == 4 * 100 + 1 + 1                     # 4 searches, 1 videos call, 1 channels call
    top_tags = [t["tag"] for t in a["tags"][:4]]
    assert "black hole" in top_tags and "gravity" in top_tags
    assert "misc3" not in [t["tag"] for t in a["tags"]]           # tags used once are noise
    d = a["description"]["top"]
    assert d["median_chars"] > 600 and d["with_timestamps"] == 1.0 and a["description"]["rest"]["with_timestamps"] == 0
    assert "blackhole" in a["description"]["common_hashtags"]
    b = a["blueprint"]
    assert b["min_recommended_tags_to_use"] == 4 and b["description_use_chapters"] and b["target_minutes"] == 12.0
    assert a["competition"]["small_channel_wins"] >= 1 and a["recommendations"]


def test_writer_gets_the_deep_dive_and_must_follow_it(settings, db, yt):
    from .conftest import script_output
    from .test_pipeline import full_script_run
    bad = script_output()                                          # 3 generic tags, short description
    good = script_output()
    good["tags"] = ["black hole", "space", "astronomy", "gravity", "how black holes bend light"]
    good["description"] = GOOD_DESC
    from .test_pipeline import orch, research_done
    _, _, _, job = research_done(settings, db)
    settings.youtube_api_key = "k"                                 # deep-dive needs the key
    t = json.loads((settings.jobs_dir / job.id / "topics.json").read_text())["topics"][0]
    t["sources"] = ["https://docs.tool0.dev/start"]
    db.update_data(job.id, chosen_topic=t, chosen_title=t["title_idea"],
                   owner_observation="the export button hides under the share menu")
    o, r = orch(settings, db, [bad, good])
    o.run(auto_new=False)
    job = db.get_job(job.id)
    assert job.state == State.SCRIPTED
    p0 = r.calls[0]["prompt"]
    assert "youtube_seo_analysis" in p0 and "recommended_tags" in p0
    assert "data-backed recommended_tags" in r.calls[1]["prompt"] and "description is" in r.calls[1]["prompt"]
    assert (settings.jobs_dir / job.id / "topic_intel.json").exists()


def test_writer_without_api_key_still_works(settings, db):
    from .conftest import script_output
    from .test_pipeline import full_script_run
    job, r, _ = full_script_run(settings, db, [script_output()])
    assert job.state == State.SCRIPTED and "not available (no YouTube API key)" in r.calls[0]["prompt"]


def test_dashboard_deep_dive_avoid_and_discard(settings, db, yt, monkeypatch):
    from ytp import learning
    from ytp.dashboard import views
    from .test_pipeline import research_done
    monkeypatch.setattr(settings, "youtube_api_key", "k")
    r = views.deepdive_run(settings, "how black holes bend light", "ब्लैक होल")
    assert r["videos"] == 40 and views.deepdives(settings)[0]["topic"] == "how black holes bend light"
    assert views.deepdive_get(settings, r["slug"])["blueprint"]["recommended_tags"]
    _, _, _, job = research_done(settings, db)
    title = json.loads((settings.jobs_dir / job.id / "topics.json").read_text())["topics"][0]["title_idea"]
    views.avoid(settings, title)
    assert learning.avoid_list(settings)[0]["title"] == title
    views.discard(settings, db, job.id, "too samey")
    assert db.get_job(job.id).state == State.REJECTED
    assert any("too samey" in m.body for m in db.messages_for("research", None))
    with pytest.raises(ValueError):
        views.discard(settings, db, job.id)
