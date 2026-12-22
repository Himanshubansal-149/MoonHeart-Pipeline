import json
import logging

import pytest

from ytp.llm import (ClaudeRunner, LLMError, UsageLimitReached, clean_env, parse_output)
from ytp.orchestrator import Orchestrator, RedactFilter
from ytp.states import State

from .conftest import TITLES, FakeRunner, candidates_output, research_answers, script_output, topics_output


def orch(settings, db, answers):
    r = FakeRunner(answers)
    return Orchestrator(settings, db, r), r


def research_done(settings, db):
    o, r = orch(settings, db, research_answers())
    rep = o.run()
    job = db.list_jobs()[0]
    return o, r, rep, job


FRESH = dict(enumerate([
    "How deep sea vents feed life without sunlight", "Why volcanoes create their own lightning storms",
    "How bees see colours humans cannot", "Why glass is not a slow liquid", "How satellites avoid crashing in orbit",
    "Why cats always land on their feet", "How fibre optics bend light around corners",
    "Why thunder rumbles instead of cracking", "How octopuses change colour instantly",
    "Why stars twinkle but planets do not"]))


def report(settings, job_id):
    return json.loads((settings.jobs_dir / job_id / "topics.json").read_text(encoding="utf-8"))


# ---------------------------------------------------------------- research: stages
def test_research_runs_three_stages(settings, db):
    o, r, rep, job = research_done(settings, db)
    assert job.state == State.RESEARCHED
    d = settings.jobs_dir / job.id
    assert (d / "candidates.json").exists() and (d / "signals.json").exists() and (d / "topics.json").exists()
    assert len(r.calls) == 2
    assert r.calls[0]["tools"] == [] and r.calls[1]["tools"] == []        # no web: YouTube data only
    p0 = r.calls[0]["prompt"]
    assert "STAGE 1 of 2" in p0 and "youtube_evidence" in p0 and "v:v01" in p0
    assert "Re-propose" not in p0 and "bench" not in p0
    assert r.calls[1]["resume"] == "sess-1" and "MEASURED DATA" in r.calls[1]["prompt"]
    assert any("pick a topic" in w for w in rep.waiting)


def test_report_has_measured_data_and_ranked_scores(settings, db):
    _, _, _, job = research_done(settings, db)
    rep = report(settings, job.id)
    assert rep["candidates_considered"] == 18 and rep["data_coverage"]["youtube"] is False
    scores = [t["rank_score"] for t in rep["topics"]]
    assert scores == sorted(scores, reverse=True)
    t0 = rep["topics"][0]
    assert t0["measured"]["wikipedia"]["en_views_90d"] > 0
    assert "wiki_interest" in t0["rank_breakdown"] and "yt_outlier" not in t0["rank_breakdown"]
    assert all(s == "ok" for s in t0["source_status"].values())
    assert (settings.root / "data" / "research_weights.json").exists()


def test_hindi_interest_measured(settings, db):
    _, _, _, job = research_done(settings, db)
    sig = json.loads((settings.jobs_dir / job.id / "signals.json").read_text())
    assert sig["candidates"]["c00"]["wikipedia"]["hi_views_90d"] > 0      # even ids have a Hindi article
    assert sig["candidates"]["c01"]["wikipedia"]["hi_views_90d"] == 0


def test_stage_resume_after_usage_limit(settings, db):
    o, r = orch(settings, db, [candidates_output(), UsageLimitReached("limit", reset_epoch=1)])
    o.run()
    job = db.list_jobs()[0]
    assert job.state == State.TOPIC and (settings.jobs_dir / job.id / "candidates.json").exists()
    settings.limit_file.unlink()
    o2, r2 = orch(settings, db, [topics_output()])
    o2.run()
    assert db.get_job(job.id).state == State.RESEARCHED
    assert len(r2.calls) == 1 and r2.calls[0]["resume"] == "sess-1"     # ideation not repeated


def test_expired_session_falls_back_to_fresh_prompt(settings, db):
    o, r = orch(settings, db, [candidates_output(), LLMError("No conversation found"), topics_output()])
    o.run()
    assert db.list_jobs()[0].state == State.RESEARCHED
    assert r.calls[2]["resume"] is None and "YOUR STAGE 1 CANDIDATES" in r.calls[2]["prompt"]


def test_repair_uses_same_session_then_succeeds(settings, db):
    bad = topics_output(); bad["topics"] = bad["topics"][:9]
    o, r = orch(settings, db, [candidates_output(), bad, topics_output()])
    o.run()
    assert db.list_jobs()[0].state == State.RESEARCHED
    assert r.calls[2]["resume"] == "sess-1" and "failed validation" in r.calls[2]["prompt"]


def test_fails_after_two_repairs(settings, db):
    bad = topics_output(); bad["topics"] = bad["topics"][:9]
    o, r = orch(settings, db, [candidates_output(), bad, bad, bad])
    rep = o.run()
    job = db.list_jobs()[0]
    assert job.state == State.FAILED and "after 2 repairs" in job.reason
    assert len(r.calls) == 4 and rep.failed


@pytest.mark.parametrize("mutate,expect", [
    (lambda d: d["topics"][2].update(sources=["https://dead.example/a", "https://dead.example/b"]), "404/410"),
    (lambda d: d["topics"][1].update(data_evidence="Wikipedia shows 987654 readers"), "not in the measured data"),
    (lambda d: [d["topics"][i].update(category="space") for i in (1, 2, 3)], "max 3"),
    (lambda d: [d["topics"][i].update(evergreen=False, timely_until="2027-01-01") for i in (0, 2, 4, 6, 8)],
     "evergreen"),
    (lambda d: d["topics"][3].update(candidate_id="c99"), "not one of your candidates"),
])
def test_code_checks_send_repairs(settings, db, mutate, expect):
    bad = topics_output(); mutate(bad)
    o, r = orch(settings, db, [candidates_output(), bad, topics_output()])
    o.run()
    assert expect in r.calls[2]["prompt"]
    assert db.list_jobs()[0].state == State.RESEARCHED


def test_real_measured_numbers_are_allowed(settings, db):
    good = topics_output()
    good["topics"][0]["data_evidence"] = "English Wikipedia had 13,005 readers in 90 days, rising."
    o, r = orch(settings, db, [candidates_output(), good])
    o.run()
    assert db.list_jobs()[0].state == State.RESEARCHED and len(r.calls) == 2


def test_duplicate_of_past_title_triggers_repair(settings, db):
    db.create_job("old2")
    db.update_data("old2", chosen_title="How noise cancelling headphones erase sound")
    db.transition("old2", State.TOPIC, State.FAILED, actor="research", reason="x")
    new = {4: "Brand new idea about local speech to text"}
    o, r = orch(settings, db, [candidates_output(), candidates_output(titles=new), topics_output(new)])
    o.run()
    assert "repeats an earlier suggestion" in r.calls[1]["prompt"]        # caught at the idea stage


def test_idempotent_resume_skips_llm(settings, db):
    _, _, _, job = research_done(settings, db)
    db.create_job("j2")
    (settings.job_dir("j2") / "topics.json").write_text((settings.jobs_dir / job.id / "topics.json").read_text())
    db.transition(job.id, State.RESEARCHED, State.REJECTED, actor="owner", reason="test")
    o, r = orch(settings, db, [])
    o.run(auto_new=False)
    assert db.get_job("j2").state == State.RESEARCHED and r.calls == []


# ---------------------------------------------------------------- learning
def test_ledger_pick_and_bench(settings, db):
    from ytp import learning
    from ytp.cli import main
    _, _, _, job = research_done(settings, db)
    import os
    os.environ["YTP_ROOT"] = str(settings.root)
    try:
        main(["pick", job.id, "3", "--why", "timely and visual"])
    finally:
        del os.environ["YTP_ROOT"]
    s = learning.summary(db)
    assert s["owner_picks"][0]["ranked"] == 3 and s["owner_picks"][0]["reason"] == "timely and visual"
    assert any("timely and visual" in m.body for m in db.messages_for("research", None))
    # the next research run is told about it
    db.transition(job.id, State.RESEARCHED, State.REJECTED, actor="owner", reason="t")
    o, r = orch(settings, db, research_answers(FRESH))
    o.run()
    assert "timely and visual" in r.calls[0]["prompt"]
    assert "already_suggested_before" in r.calls[0]["prompt"] and TITLES[5] in r.calls[0]["prompt"]


def test_research_never_repeats_earlier_suggestions_or_avoided_topics(settings, db):
    from ytp import learning
    _, _, _, job = research_done(settings, db)
    learning.add_avoid(settings, "Why the Moon always shows us the same face", "owner: worst topic")
    db.transition(job.id, State.RESEARCHED, State.REJECTED, actor="owner", reason="t")
    # first try repeats yesterday's ideas -> sent back; second try is fresh
    o, r = orch(settings, db, [candidates_output(), candidates_output(titles=FRESH), topics_output(FRESH)])
    o.run()
    assert "repeats an earlier suggestion" in r.calls[1]["prompt"]
    assert "owner: worst topic" in r.calls[0]["prompt"]


def test_ideas_must_cite_real_youtube_evidence(settings, db):
    bad = candidates_output()
    bad["candidates"][0]["evidence"] = ["v:made-up-id"]
    o, r = orch(settings, db, [bad, candidates_output(), topics_output()])
    o.run()
    assert "not in youtube_evidence" in r.calls[1]["prompt"]


def test_research_waits_for_market_data(settings, db):
    import shutil
    shutil.rmtree(settings.intel_dir)
    o, r = orch(settings, db, [])
    rep = o.run()
    assert r.calls == [] and any("Market insights" in w for w in rep.waiting)


# ---------------------------------------------------------------- comms
def test_messages_routed_and_lessons_persist(settings, db):
    _, _, _, job = research_done(settings, db)
    assert any("v2 page" in m.body for m in db.messages_for("script", job.id))
    lessons = db.messages_for("research", None)
    assert lessons and lessons[0].job_id is None
    db.transition(job.id, State.RESEARCHED, State.REJECTED, actor="owner", reason="test")
    o, r = orch(settings, db, research_answers(FRESH))
    o.run()
    assert "Prefer tools with a stable free tier" in r.calls[0]["prompt"]


def full_script_run(settings, db, script_answers):
    _, _, _, job = research_done(settings, db)
    t = json.loads((settings.jobs_dir / job.id / "topics.json").read_text())["topics"][0]
    t["sources"] = ["https://docs.tool0.dev/start", "https://github.com/tool0/tool0"]
    db.update_data(job.id, chosen_topic=t, chosen_title=t["title_idea"],
                   owner_observation="the export button hides under the share menu")
    o, r = orch(settings, db, script_answers)
    rep = o.run(auto_new=False)
    return db.get_job(job.id), r, rep


def test_script_runs_after_owner_input(settings, db):
    job, r, rep = full_script_run(settings, db, [script_output()])
    assert job.state == State.SCRIPTED
    assert r.calls[0]["tools"] == ["WebSearch", "WebFetch"]       # finds fact sources for the picked topic
    prompt = r.calls[0]["prompt"]
    assert "v2 page" in prompt                      # research's handoff arrived
    assert "export button hides" in prompt          # owner's observation arrived
    assert any("next agent arrives" in w for w in rep.waiting)


def test_factcheck_independence(settings, db):
    job, _, _ = full_script_run(settings, db, [script_output()])
    from ytp.comms import render_inbox
    inbox = render_inbox(db, "factcheck", job.id)
    assert "must NOT reach factcheck" not in inbox
    assert "Free-tier limits" in inbox              # research's warning still arrives
    assert any("paid account" in m.body for m in db.messages_for("owner", job.id))


def test_script_unknown_source_rejected(settings, db):
    bad = script_output(source="https://random-blog.example/post")
    job, r, _ = full_script_run(settings, db, [bad, bad, bad])
    assert job.state == State.FAILED and "not in the topic sources" in job.reason


def test_script_fake_first_hand_experience_rejected(settings, db):
    bad = script_output(narration_extra="I tested this for a month.")
    job, r, _ = full_script_run(settings, db, [bad, script_output()])
    assert job.state == State.SCRIPTED and "first-hand" in r.calls[1]["prompt"]


def test_script_must_include_owner_observation(settings, db):
    bad = script_output(observation="something completely unrelated appears here")
    job, r, _ = full_script_run(settings, db, [bad, script_output()])
    assert "personal observation" in r.calls[1]["prompt"]


# ---------------------------------------------------------------- stop conditions
def test_pause_file_stops_everything(settings, db):
    settings.pause_file.write_text("x")
    o, r = orch(settings, db, research_answers())
    rep = o.run()
    assert rep.stopped and "PAUSE" in rep.stopped and r.calls == [] and db.list_jobs() == []


def test_usage_limit_stops_cleanly_and_resumes(settings, db):
    o, r = orch(settings, db, [UsageLimitReached("limit", reset_epoch=4102444800)])
    rep = o.run()
    job = db.list_jobs()[0]
    assert job.state == State.TOPIC and "usage limit" in rep.stopped.lower()
    o2, r2 = orch(settings, db, research_answers())
    assert "Usage limit" in o2.run().stopped and r2.calls == []   # still limited
    settings.limit_file.write_text("1")                           # limit expired
    o2.run()
    assert db.get_job(job.id).state == State.RESEARCHED


# ---------------------------------------------------------------- llm safety
def test_api_key_stripped_from_child_env(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-should-not-pass")
    monkeypatch.setenv("ANTHROPIC_AUTH_TOKEN", "x")
    env = clean_env()
    assert "ANTHROPIC_API_KEY" not in env and "ANTHROPIC_AUTH_TOKEN" not in env


def test_forbidden_tools_refused():
    r = ClaudeRunner("claude"); r._help = "-p, --print  --output-format  --allowedTools"
    with pytest.raises(LLMError):
        r.build_cmd(["WebFetch", "Bash"], 5, None)


def test_flags_only_used_when_supported():
    r = ClaudeRunner("claude"); r._help = "-p, --print\n  --output-format <f>\n  --allowedTools <t>\n"
    cmd = r.build_cmd(["WebFetch"], 5, "sess")
    assert "--max-turns" not in cmd and "--resume" not in cmd and "--tools" not in cmd
    r._help += "  --tools <t>\n  --max-turns <n>\n  --resume <id>\n  --strict-mcp-config\n  --mcp-config <c>\n"
    cmd = r.build_cmd(["WebFetch"], 5, "sess")
    assert cmd[cmd.index("--tools") + 1] == "WebFetch" and "--strict-mcp-config" in cmd


def test_parse_output_detects_usage_limit():
    out = json.dumps({"type": "result", "is_error": True, "result": "Claude AI usage limit reached|1767225600"})
    with pytest.raises(UsageLimitReached) as e:
        parse_output(out, "", 1)
    assert e.value.reset_epoch == 1767225600


def test_parse_output_success():
    out = json.dumps({"type": "result", "subtype": "success", "is_error": False, "result": "{}", "session_id": "s"})
    assert parse_output(out, "", 0).session_id == "s"


def test_logs_redact_secrets(settings, caplog):
    f = RedactFilter(settings.secret_values)
    rec = logging.LogRecord("ytp", logging.INFO, "", 0, "key supersecretvalue123 and sk-ant-abcdefghijklmnop", (), None)
    f.filter(rec)
    assert "supersecretvalue123" not in rec.msg and "sk-ant-abc" not in rec.msg
