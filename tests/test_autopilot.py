import json

import pytest

from ytp import autopilot as ap
from ytp.intel import run as irun
from ytp.states import State

from .conftest import FakeRunner, candidates_output, script_output, topics_output


def space(d):
    for x in d.get("candidates", []) + d.get("topics", []):
        x["category"] = "space"
    return d


def script_for_autopilot():
    s = script_output()
    s["extra_sources"] = ["https://docs.tool0.dev/start"]
    return s


@pytest.fixture(autouse=True)
def offline_pull(monkeypatch):
    monkeypatch.setattr(irun, "pull", lambda root, d: "no cloud in tests")


def test_off_does_nothing(settings, db):
    r = FakeRunner([])
    e = ap.tick(settings, db, runner=r)
    assert e["did"] == ["autopilot is off"] and db.list_jobs() == [] and r.calls == []


def test_tick_researches_focus_picks_top_and_writes(settings, db):
    ap.save(settings, {"enabled": True, "focus": "space", "per_week": 2})
    r = FakeRunner([space(candidates_output()), space(topics_output()), script_for_autopilot()])
    e = ap.tick(settings, db, runner=r)
    job = db.list_jobs()[0]
    assert job.state == State.SCRIPTED                                 # no personal note needed in autopilot
    assert job.data["chosen_topic"]["category"] == "space"
    assert "focus_category" in r.calls[0]["prompt"] and "every candidate must have category 'space'" in r.calls[0]["prompt"]
    assert any(d.startswith("started a new video (1 of 2") for d in e["did"])
    assert any(d.startswith("picked topic:") for d in e["did"])
    assert "none given (autopilot)" in r.calls[2]["prompt"]
    assert ap.history(settings)[0]["did"] == e["did"]
    top = json.loads((settings.jobs_dir / job.id / "topics.json").read_text())["topics"][0]["title_idea"]
    assert job.data["chosen_title"] == top                             # the top-ranked one
    assert not (settings.root / "data" / "autopilot.lock").exists()


def test_off_focus_ideas_are_sent_back(settings, db):
    ap.save(settings, {"enabled": True, "focus": "space"})
    r = FakeRunner([candidates_output(), space(candidates_output()), space(topics_output()), script_for_autopilot()])
    ap.tick(settings, db, runner=r)
    assert "the owner's focus is space" in r.calls[1]["prompt"]


def test_weekly_limit_and_busy_jobs(settings, db):
    ap.save(settings, {"enabled": True, "focus": "space", "per_week": 1})
    r = FakeRunner([space(candidates_output()), space(topics_output()), script_for_autopilot()])
    ap.tick(settings, db, runner=r)
    assert len(db.list_jobs()) == 1
    e = ap.tick(settings, db, runner=FakeRunner([]))                   # job parked at scripted (phase 1)
    assert any("weekly limit reached (1 of 1)" in d for d in e["did"]) and len(db.list_jobs()) == 1


def test_pause_and_overlap_guard(settings, db):
    ap.save(settings, {"enabled": True})
    settings.pause_file.write_text("x")
    assert "paused" in ap.tick(settings, db, runner=FakeRunner([]))["did"][0]
    settings.pause_file.unlink()
    (settings.root / "data" / "autopilot.lock").write_text("123")
    assert "still running" in ap.tick(settings, db, runner=FakeRunner([]))["did"][0]


def test_manual_mode_still_requires_the_note(settings, db):
    from .test_pipeline import research_done, orch
    _, _, _, job = research_done(settings, db)
    t = json.loads((settings.jobs_dir / job.id / "topics.json").read_text())["topics"][0]
    db.update_data(job.id, chosen_topic=t, chosen_title=t["title_idea"])
    o, r = orch(settings, db, [])
    rep = o.run(auto_new=False)
    assert r.calls == [] and any("personal observation" in w for w in rep.waiting)


def test_settings_validation(settings):
    with pytest.raises(ValueError):
        ap.save(settings, {"focus": "cooking"})
    with pytest.raises(ValueError):
        ap.save(settings, {"per_week": 50})
    assert ap.save(settings, {"focus": ""})["focus"] is None


def test_list_without_focus_topics_is_discarded_and_researched_again(settings, db):
    from .test_pipeline import research_done
    _, _, _, old = research_done(settings, db)
    f = settings.jobs_dir / old.id / "topics.json"                      # an old list saved without categories
    d = json.loads(f.read_text())
    for x in d["topics"]:
        x.pop("category", None)
    f.write_text(json.dumps(d))
    ap.save(settings, {"enabled": True, "focus": "space"})
    r = FakeRunner([space(candidates_output(titles={i: f"Fresh space idea {i}" for i in range(18)})),
                    space(topics_output({i: f"Fresh space idea {i}" for i in range(10)})), script_for_autopilot()])
    e = ap.tick(settings, db, runner=r)
    assert db.get_job(old.id).state == State.REJECTED
    assert any("no space topic" in d for d in e["did"])
