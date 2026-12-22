"""SQLite state store: jobs, transition log, agent runs and the agent message board."""
from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

from .states import State, TransitionError, check_transition

SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs (
    id          TEXT PRIMARY KEY,
    state       TEXT NOT NULL,
    prev_state  TEXT,
    reason      TEXT,
    data        TEXT NOT NULL DEFAULT '{}',
    created_at  TEXT NOT NULL,
    updated_at  TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS transitions (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    job_id      TEXT NOT NULL REFERENCES jobs(id),
    from_state  TEXT NOT NULL,
    to_state    TEXT NOT NULL,
    actor       TEXT NOT NULL,
    reason      TEXT,
    at          TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS agent_runs (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    job_id      TEXT NOT NULL,
    agent       TEXT NOT NULL,
    started_at  TEXT NOT NULL,
    ended_at    TEXT,
    status      TEXT NOT NULL DEFAULT 'running',
    attempts    INTEGER NOT NULL DEFAULT 0,
    detail      TEXT
);
-- The message board. job_id NULL = a lesson that carries across all future jobs.
CREATE TABLE IF NOT EXISTS messages (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    job_id      TEXT,
    sender      TEXT NOT NULL,
    recipient   TEXT NOT NULL,
    kind        TEXT NOT NULL,
    body        TEXT NOT NULL,
    created_at  TEXT NOT NULL,
    resolved_at TEXT,
    resolution  TEXT
);
CREATE INDEX IF NOT EXISTS ix_msg_recipient ON messages(recipient, resolved_at);
"""


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


@dataclass
class Job:
    id: str
    state: State
    prev_state: State | None
    reason: str | None
    data: dict[str, Any] = field(default_factory=dict)
    created_at: str = ""
    updated_at: str = ""

    @classmethod
    def from_row(cls, r: sqlite3.Row) -> "Job":
        return cls(
            id=r["id"], state=State(r["state"]),
            prev_state=State(r["prev_state"]) if r["prev_state"] else None,
            reason=r["reason"], data=json.loads(r["data"]),
            created_at=r["created_at"], updated_at=r["updated_at"],
        )


@dataclass
class Message:
    id: int
    job_id: str | None
    sender: str
    recipient: str
    kind: str
    body: str
    created_at: str
    resolved_at: str | None


class DB:
    def __init__(self, path: Path | str):
        self.conn = sqlite3.connect(str(path), isolation_level=None, timeout=30)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA journal_mode=WAL")
        self.conn.execute("PRAGMA foreign_keys=ON")
        self.conn.executescript(SCHEMA)
        from .learning import LEDGER_SCHEMA
        self.conn.executescript(LEDGER_SCHEMA)

    def close(self) -> None:
        self.conn.close()

    @contextmanager
    def tx(self) -> Iterator[sqlite3.Connection]:
        self.conn.execute("BEGIN IMMEDIATE")
        try:
            yield self.conn
            self.conn.execute("COMMIT")
        except BaseException:
            self.conn.execute("ROLLBACK")
            raise

    # ---------------------------------------------------------------- jobs
    def create_job(self, job_id: str, data: dict | None = None) -> Job:
        t = now()
        with self.tx() as c:
            c.execute(
                "INSERT INTO jobs(id, state, data, created_at, updated_at) VALUES (?,?,?,?,?)",
                (job_id, State.TOPIC.value, json.dumps(data or {}), t, t),
            )
        return self.get_job(job_id)

    def get_job(self, job_id: str) -> Job:
        r = self.conn.execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone()
        if not r:
            raise KeyError(f"no job {job_id}")
        return Job.from_row(r)

    def list_jobs(self, states: set[State] | None = None) -> list[Job]:
        rows = self.conn.execute("SELECT * FROM jobs ORDER BY created_at, id").fetchall()
        jobs = [Job.from_row(r) for r in rows]
        return [j for j in jobs if states is None or j.state in states]

    def update_data(self, job_id: str, **patch: Any) -> Job:
        with self.tx() as c:
            r = c.execute("SELECT data FROM jobs WHERE id=?", (job_id,)).fetchone()
            if not r:
                raise KeyError(f"no job {job_id}")
            data = json.loads(r["data"])
            data.update(patch)
            c.execute("UPDATE jobs SET data=?, updated_at=? WHERE id=?", (json.dumps(data), now(), job_id))
        return self.get_job(job_id)

    def transition(self, job_id: str, expected: State, to: State, actor: str, reason: str | None = None) -> Job:
        """Compare-and-swap: fails if the job is no longer in `expected` (no double moves)."""
        check_transition(expected, to, actor)
        if to in (State.FAILED, State.REJECTED) and not reason:
            raise TransitionError(f"moving to {to.value} needs a reason")
        with self.tx() as c:
            cur = c.execute(
                "UPDATE jobs SET state=?, prev_state=?, reason=?, updated_at=? WHERE id=? AND state=?",
                (to.value, expected.value, reason, now(), job_id, expected.value),
            )
            if cur.rowcount != 1:
                raise TransitionError(f"job {job_id} is not in state {expected.value}")
            c.execute(
                "INSERT INTO transitions(job_id, from_state, to_state, actor, reason, at) VALUES (?,?,?,?,?,?)",
                (job_id, expected.value, to.value, actor, reason, now()),
            )
        return self.get_job(job_id)

    def retry(self, job_id: str, actor: str = "owner") -> Job:
        """A failed job goes back to the state it failed in; its agent will rerun."""
        job = self.get_job(job_id)
        if job.state != State.FAILED or job.prev_state is None:
            raise TransitionError(f"job {job_id} is not failed")
        with self.tx() as c:
            cur = c.execute(
                "UPDATE jobs SET state=?, prev_state=?, reason=NULL, updated_at=? WHERE id=? AND state=?",
                (job.prev_state.value, State.FAILED.value, now(), job_id, State.FAILED.value),
            )
            if cur.rowcount != 1:
                raise TransitionError("concurrent change")
            c.execute(
                "INSERT INTO transitions(job_id, from_state, to_state, actor, reason, at) VALUES (?,?,?,?,?,?)",
                (job_id, State.FAILED.value, job.prev_state.value, actor, "retry", now()),
            )
        return self.get_job(job_id)

    def history(self, job_id: str) -> list[sqlite3.Row]:
        return self.conn.execute("SELECT * FROM transitions WHERE job_id=? ORDER BY id", (job_id,)).fetchall()

    # ---------------------------------------------------------------- runs
    def start_run(self, job_id: str, agent: str) -> int:
        with self.tx() as c:
            return c.execute(
                "INSERT INTO agent_runs(job_id, agent, started_at) VALUES (?,?,?)", (job_id, agent, now())
            ).lastrowid

    def finish_run(self, run_id: int, status: str, attempts: int, detail: str | None = None) -> None:
        with self.tx() as c:
            c.execute(
                "UPDATE agent_runs SET ended_at=?, status=?, attempts=?, detail=? WHERE id=?",
                (now(), status, attempts, (detail or "")[:4000], run_id),
            )

    def close_open_runs(self, job_id: str, status: str, detail: str = "") -> None:
        """An agent stopped by an error, limit or crash must not look 'working' forever."""
        with self.tx() as c:
            c.execute("UPDATE agent_runs SET ended_at=?, status=?, detail=? WHERE job_id=? AND ended_at IS NULL",
                      (now(), status, detail[:4000], job_id))

    # ---------------------------------------------------------------- messages
    def post_message(self, job_id: str | None, sender: str, recipient: str, kind: str, body: str) -> int:
        with self.tx() as c:
            return c.execute(
                "INSERT INTO messages(job_id, sender, recipient, kind, body, created_at) VALUES (?,?,?,?,?,?)",
                (job_id, sender, recipient, kind, body, now()),
            ).lastrowid

    def messages_for(self, recipient: str, job_id: str | None, include_resolved: bool = False,
                     lesson_limit: int = 12) -> list[Message]:
        """Messages for this job addressed to the recipient (or 'all'), plus recent global lessons."""
        res = "" if include_resolved else "AND resolved_at IS NULL"
        rows = self.conn.execute(
            f"SELECT * FROM messages WHERE job_id=? AND recipient IN (?, 'all') {res} ORDER BY id",
            (job_id, recipient),
        ).fetchall() if job_id else []
        lessons = self.conn.execute(
            f"SELECT * FROM messages WHERE job_id IS NULL AND recipient IN (?, 'all') {res} "
            "ORDER BY id DESC LIMIT ?", (recipient, lesson_limit),
        ).fetchall()
        return [Message(**{k: r[k] for k in Message.__dataclass_fields__}) for r in [*reversed(lessons), *rows]]

    def resolve_message(self, msg_id: int, resolution: str) -> None:
        with self.tx() as c:
            c.execute("UPDATE messages SET resolved_at=?, resolution=? WHERE id=?", (now(), resolution, msg_id))
