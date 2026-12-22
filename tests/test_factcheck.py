import json

from ytp.agents.factcheck import claim_table
from ytp.schemas import ScriptOutput
from ytp.states import State

from .conftest import script_output
from .test_pipeline import full_script_run, orch

SRC = "https://docs.tool0.dev/start"


def verdicts(script: dict, bad: set[str] = frozenset(), drop: set[str] = frozenset(), overall=None):
    rows, _ = claim_table(ScriptOutput.model_validate(script))
    vs, edits = [], []
    for r in rows:
        if r["ref"] in drop:
            continue
        if r["ref"] in bad:
            vs.append({"ref": r["ref"], "verdict": "unsupported", "evidence": "the page says paid plans only",
                       "source_checked": SRC, "fix": "say it has a free trial, not free forever"})
            edits.append({"scene_id": r["scene"], "problem": "free claim is wrong", "fix": "say free trial"})
        else:
            vs.append({"ref": r["ref"], "verdict": "supported", "evidence": "the docs state this plainly",
                       "source_checked": SRC})
    ok = not bad
    return {"verdicts": vs, "required_edits": edits, "viewer_actions": [],
            "overall": overall or ("pass" if ok else "fail"), "summary": "checked every claim against the docs",
            "messages": [{"to": "voice", "kind": "handoff", "body": "Pronounce tool0 as tool-zero."}], "self_check": []}


def phase2(settings):
    settings.phase = 2
    return settings


def test_claim_table_catches_numbers_without_claims():
    rows, unsourced = claim_table(ScriptOutput.model_validate(script_output()))
    refs = [r["ref"] for r in rows]
    assert "s01.c01" in refs and "misconception" in refs
    assert "s04.n01" in refs and any("Scene 4" in u for u in unsourced)   # "Scene 4" states a number


def test_pass_moves_to_checked_independently(settings, db):
    s = script_output()
    job, r, _ = full_script_run(phase2(settings), db, [s, verdicts(s)])
    assert job.state == State.CHECKED
    fc_prompt = r.calls[1]["prompt"]
    assert r.calls[1]["tools"] == ["WebFetch", "WebSearch"] and r.calls[1]["resume"] is None
    assert "must NOT reach factcheck" not in fc_prompt          # never sees the writer's reasoning
    assert "s01.c01" in fc_prompt and "link_check_by_code" in fc_prompt
    rep = json.loads((settings.jobs_dir / job.id / "factcheck.json").read_text(encoding="utf-8"))
    assert rep["overall"] == "pass" and rep["url_status"][SRC] == "ok" and rep["loop"] == 1
    assert any("tool-zero" in m.body for m in db.messages_for("voice", job.id))


def test_fail_sends_script_back_with_edits_then_passes(settings, db):
    s = script_output()
    job, r, _ = full_script_run(phase2(settings), db, [s, verdicts(s, bad={"s02.c01"}), s, verdicts(s)])
    assert job.state == State.CHECKED
    rewrite_prompt = r.calls[2]["prompt"]
    assert "rewrite_request" in rewrite_prompt and "say free trial" in rewrite_prompt
    assert "previous_draft" in rewrite_prompt
    d = settings.jobs_dir / job.id
    assert (d / "script-round1.json").exists() and (d / "factcheck-round1.json").exists()
    states = [t["to_state"] for t in db.history(job.id)]
    assert states[-4:] == ["scripted", "researched", "scripted", "checked"]


def test_three_failures_stop_and_ask_the_owner(settings, db):
    s = script_output()
    bad = verdicts(s, bad={"s02.c01"})
    job, r, _ = full_script_run(phase2(settings), db, [s, bad, s, bad, s, bad])
    assert job.state == State.FAILED and "failed 3 times" in job.reason
    assert any("fact-check" in m.body for m in db.messages_for("owner", job.id))
    db.retry(job.id)
    assert db.get_job(job.id).state == State.RESEARCHED          # retry goes back to the writer
    assert db.get_job(job.id).data["factcheck_loops"] == 0


def test_missing_verdict_or_wrong_overall_is_sent_back(settings, db):
    s = script_output()
    job, r, _ = full_script_run(phase2(settings), db,
                                [s, verdicts(s, drop={"s03.c01"}), verdicts(s, bad={"s02.c01"}, overall="pass"), verdicts(s)])
    assert job.state == State.CHECKED
    assert "no verdict for: s03.c01" in r.calls[2]["prompt"]
    assert "overall must be 'fail'" in r.calls[3]["prompt"]


def test_dead_link_cannot_support_a_claim(settings, db):
    s = script_output()
    v = verdicts(s)
    for x in v["verdicts"]:
        x["source_checked"] = "https://other.example/dead"
    job, r, _ = full_script_run(phase2(settings), db, [s, v, v, v])
    assert job.state == State.FAILED and "does not load" in job.reason


def test_near_duplicate_of_past_script_fails_by_code(settings, db):
    s = script_output()
    job, _, _ = full_script_run(phase2(settings), db, [s, verdicts(s)])
    assert job.state == State.CHECKED
    other = db.create_job("20990101-dupe")
    t = json.loads((settings.jobs_dir / job.id / "topics.json").read_text())["topics"][1]
    t["sources"] = [SRC]
    db.update_data(other.id, chosen_topic=t, chosen_title=t["title_idea"],
                   owner_observation="the export button hides under the share menu")
    db.transition(other.id, State.TOPIC, State.RESEARCHED, actor="research")
    s2 = script_output()
    s2["structure_label"] = "a different structure"
    o, r = orch(settings, db, [s2, verdicts(s2)])
    o.run(auto_new=False, max_steps=2)
    rep = json.loads((settings.jobs_dir / other.id / "factcheck-round1.json").read_text(encoding="utf-8"))
    assert rep["overall"] == "fail" and rep["near_duplicate_of"] and rep["decided_by_code"]
    assert db.get_job(other.id).state == State.RESEARCHED
