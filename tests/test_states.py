import pytest

from ytp.states import PIPELINE, State, TransitionError, check_transition


def test_forward_chain_is_legal(db):
    job = db.create_job("j1")
    actors = {State.APPROVED: "owner"}
    for src, dst in zip(PIPELINE, PIPELINE[1:]):
        job = db.transition("j1", src, dst, actor=actors.get(dst, "agent"))
    assert job.state == State.MEASURED
    assert len(db.history("j1")) == len(PIPELINE) - 1


def test_skipping_a_state_is_illegal(db):
    db.create_job("j1")
    with pytest.raises(TransitionError):
        db.transition("j1", State.TOPIC, State.SCRIPTED, actor="script")


def test_compare_and_swap_blocks_double_moves(db):
    db.create_job("j1")
    db.transition("j1", State.TOPIC, State.RESEARCHED, actor="research")
    with pytest.raises(TransitionError):  # a second worker with a stale view
        db.transition("j1", State.TOPIC, State.RESEARCHED, actor="research")


def test_only_owner_approves_and_rejects():
    with pytest.raises(TransitionError):
        check_transition(State.QA_PASSED, State.APPROVED, "qa")
    with pytest.raises(TransitionError):
        check_transition(State.SCRIPTED, State.REJECTED, "factcheck")
    check_transition(State.QA_PASSED, State.APPROVED, "owner")


def test_fail_and_reject_need_reason(db):
    db.create_job("j1")
    with pytest.raises(TransitionError):
        db.transition("j1", State.TOPIC, State.FAILED, actor="research")
    job = db.transition("j1", State.TOPIC, State.FAILED, actor="research", reason="bad json")
    assert job.reason == "bad json"


def test_retry_returns_to_failed_state(db):
    db.create_job("j1")
    db.transition("j1", State.TOPIC, State.RESEARCHED, actor="research")
    db.transition("j1", State.RESEARCHED, State.FAILED, actor="script", reason="x")
    assert db.retry("j1").state == State.RESEARCHED
    with pytest.raises(TransitionError):
        db.retry("j1")


def test_uploaded_video_cannot_be_rejected_or_rewound():
    for dst in (State.REJECTED, State.APPROVED, State.QA_PASSED):
        with pytest.raises(TransitionError):
            check_transition(State.UPLOADED, dst, "owner")


def test_rewrite_loop_allowed():
    check_transition(State.SCRIPTED, State.RESEARCHED, "factcheck")
    check_transition(State.RENDERED, State.RESEARCHED, "qa")
