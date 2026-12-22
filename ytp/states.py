"""Job state machine. The only place that decides which moves are legal."""
from __future__ import annotations

from enum import Enum


class State(str, Enum):
    TOPIC = "topic"
    RESEARCHED = "researched"
    SCRIPTED = "scripted"
    CHECKED = "checked"
    RENDERED = "rendered"
    QA_PASSED = "qa_passed"
    APPROVED = "approved"
    UPLOADED = "uploaded"
    MEASURED = "measured"
    FAILED = "failed"
    REJECTED = "rejected"


PIPELINE = [
    State.TOPIC, State.RESEARCHED, State.SCRIPTED, State.CHECKED, State.RENDERED,
    State.QA_PASSED, State.APPROVED, State.UPLOADED, State.MEASURED,
]
TERMINAL = {State.MEASURED, State.REJECTED}

# Forward moves, plus the rewrite loops (fact-check or QA sends the script back).
ALLOWED: dict[State, set[State]] = {
    State.TOPIC: {State.RESEARCHED},
    State.RESEARCHED: {State.SCRIPTED},
    State.SCRIPTED: {State.CHECKED, State.RESEARCHED},
    State.CHECKED: {State.RENDERED, State.RESEARCHED},
    State.RENDERED: {State.QA_PASSED, State.CHECKED, State.RESEARCHED},
    State.QA_PASSED: {State.APPROVED},
    State.APPROVED: {State.UPLOADED},
    State.UPLOADED: {State.MEASURED},
    State.MEASURED: set(),
    State.FAILED: set(),      # leaves only via retry() back to the state it failed in
    State.REJECTED: set(),
}

# Moves that only the owner may make, never an agent.
OWNER_ONLY = {State.APPROVED, State.REJECTED}

# Once a video is on YouTube it can never be rejected or rewound by the pipeline.
NO_REJECT_FROM = {State.UPLOADED, State.MEASURED, State.REJECTED}


class TransitionError(Exception):
    pass


def check_transition(src: State, dst: State, actor: str) -> None:
    src, dst = State(src), State(dst)
    if dst in OWNER_ONLY and actor != "owner":
        raise TransitionError(f"only the owner may move a job to {dst.value}")
    if dst == State.FAILED:
        if src in TERMINAL or src == State.FAILED:
            raise TransitionError(f"cannot fail a job in {src.value}")
        return
    if dst == State.REJECTED:
        if src in NO_REJECT_FROM:
            raise TransitionError(f"cannot reject a job in {src.value}")
        return
    if dst not in ALLOWED[src]:
        raise TransitionError(f"illegal transition {src.value} -> {dst.value}")
