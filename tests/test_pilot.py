"""The team autopilot: one Short at a time, resumable, budgeted, never publishes."""
import json
import time
from datetime import datetime, timedelta, timezone

from ytp import autopilot as ap
from ytp.agents.base import AgentFailed
from ytp.llm import UsageLimitReached
from ytp.team import pilot
from ytp.team.pilot import STAGES, Pilot

from .conftest import FakeRunner

NOW = datetime(2026, 12, 23, 12, 0, tzinfo=timezone.utc)


class Steps:
    """A fake team: records the steps it ran and fails where told."""

    def __init__(self, fail=None):
        self.ran, self.fail, self.n = [], dict(fail or {}), 0

    def __call__(self, name, run):
        f = self.fail.get(name)
        if f is not None:
            if isinstance(f, list):
                if f:
                    raise f.pop(0)
            else:
                raise f
        self.ran.append(name)
        if name == "picker":
            self.n += 1
            run["vid"] = f"vid{self.n:08d}"
        if name == "remaker":
            run["title"] = f"Short {self.n}"
        return f"{name} ok"


def tick(settings, db, steps, now=NOW):
    return Pilot(settings, db, FakeRunner([]), now=now).tick(step=steps)


def test_off_does_nothing(settings, db):
    e = tick(settings, db, Steps())
    assert e["did"] == ["autopilot is off"] and not pilot.state_file(settings).exists()


def test_one_tick_takes_a_short_from_trends_to_waiting_for_the_owner(settings, db):
    ap.save(settings, {"enabled": True})
    s = Steps()
    e = tick(settings, db, s)
    assert s.ran == STAGES                                   # every agent, in order
    assert e["did"][0].startswith("started a new Short (1 of 2")
    assert "ready for your approval" in e["did"][-1]
    st = pilot.load_state(settings)
    assert st["current"] is None and st["runs"][0]["status"] == "awaiting_approval"
    assert pilot.view(settings)["waiting"] == ["vid00000001"]
    assert ap.history(settings)[0]["did"] == e["did"]       # shown on the dashboard


def test_usage_limit_stops_cleanly_and_resumes_at_the_same_step(settings, db):
    ap.save(settings, {"enabled": True})
    s = Steps({"narrator": [UsageLimitReached("limit", reset_epoch=int(time.time()) + 3600)]})
    e = tick(settings, db, s)
    assert s.ran == STAGES[:STAGES.index("narrator")] and "usage limit" in e["did"][-1]
    assert pilot.load_state(settings)["current"]["stage"] == STAGES.index("narrator")
    e2 = tick(settings, db, s)
    assert "waiting for Claude's usage limit" in e2["did"][0] and len(s.ran) == STAGES.index("narrator")
    settings.limit_file.write_text(str(time.time() - 1))        # the limit has reset
    tick(settings, db, s)
    assert s.ran == STAGES                                      # carried on from the Narrator, nothing redone
    assert pilot.load_state(settings)["runs"][0]["status"] == "awaiting_approval"


def test_errors_retry_then_the_short_is_given_up(settings, db):
    ap.save(settings, {"enabled": True, "per_week": 3})
    s = Steps({"footage": [AgentFailed("no clips")] * 3})
    for i in range(3):
        e = tick(settings, db, s, now=NOW + timedelta(hours=i))
    assert "this Short is given up (failed 3 times)" in e["did"][-1]
    st = pilot.load_state(settings)
    assert st["current"] is None and st["runs"][0]["status"] == "failed" and st["runs"][0]["failed_at"] == "footage"
    tick(settings, db, s, now=NOW + timedelta(hours=3))         # the next hour starts a fresh Short
    assert pilot.load_state(settings)["runs"][1]["status"] == "awaiting_approval"


def test_waiting_cap_and_weekly_budget(settings, db):
    ap.save(settings, {"enabled": True, "per_week": 5, "max_waiting": 2})
    s = Steps()
    tick(settings, db, s)
    tick(settings, db, s, now=NOW + timedelta(hours=1))
    e = tick(settings, db, s, now=NOW + timedelta(hours=2))
    assert "2 finished Short(s) are waiting for your approval" in e["did"][0]
    (settings.root / "data" / "published.json").write_text(json.dumps([{"based_on": "vid00000001"}]))
    ap.save(settings, {"per_week": 2})
    e = tick(settings, db, s, now=NOW + timedelta(hours=3))     # one published, but 2 already started this week
    assert "this week's 2 Shorts are started" in e["did"][0]
    e = tick(settings, db, s, now=NOW + timedelta(days=8))      # a new week
    assert e["did"][0].startswith("started a new Short")


def test_pause_stops_everything(settings, db):
    ap.save(settings, {"enabled": True})
    settings.pause_file.write_text("")
    s = Steps()
    e = tick(settings, db, s)
    assert s.ran == [] and "PAUSE" in e["did"][0]


def test_the_hourly_task_runs_the_team(settings, db, monkeypatch):
    from ytp import cli
    ran = {}
    monkeypatch.setattr(cli, "_ctx", lambda: (settings, db))
    monkeypatch.setattr(cli, "_runner", lambda s: FakeRunner([]))
    monkeypatch.setattr(Pilot, "tick", lambda self: ran.setdefault("did", {"did": ["team ticked"]}))
    cli.main(["autopilot", "tick"])
    assert ran["did"]["did"] == ["team ticked"]


def test_a_hopeless_short_is_given_up_at_once(settings, db):
    from ytp.agents.base import GiveUp
    ap.save(settings, {"enabled": True})
    e = tick(settings, db, Steps({"remaker": GiveUp("no footage")}))
    assert "given up (it cannot work)" in e["did"][-1]
    assert pilot.load_state(settings)["runs"][0]["failed_at"] == "remaker"
