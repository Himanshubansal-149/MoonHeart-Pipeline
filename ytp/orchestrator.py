"""Plain sequential orchestrator. Runs whichever agent owns each job's current state."""
from __future__ import annotations

import logging
import re
import secrets
import time
from dataclasses import dataclass, field
from datetime import datetime

from .agents import AgentFailed, Ctx, agents_for_phase
from .config import Settings
from .db import DB, Job
from .llm import LLMError, TransientLLMError, UsageLimitReached
from .states import State

log = logging.getLogger("ytp")
INACTIVE = {State.MEASURED, State.REJECTED, State.FAILED}


class RedactFilter(logging.Filter):
    PATTERNS = [re.compile(p) for p in (
        r"sk-ant-[A-Za-z0-9_\-]{10,}", r"AIza[0-9A-Za-z_\-]{30,}", r"ya29\.[0-9A-Za-z_\-]+",
        r"GOCSPX-[0-9A-Za-z_\-]+", r"1//[0-9A-Za-z_\-]{20,}", r'"client_secret"\s*:\s*"[^"]+"',
    )]

    def __init__(self, secret_values: list[str]):
        super().__init__()
        self.values = [v for v in secret_values if v]

    def filter(self, record: logging.LogRecord) -> bool:
        msg = record.getMessage()
        for v in self.values:
            msg = msg.replace(v, "[REDACTED]")
        for p in self.PATTERNS:
            msg = p.sub("[REDACTED]", msg)
        record.msg, record.args = msg, ()
        return True


def setup_logging(settings: Settings) -> None:
    if log.handlers:
        return
    log.setLevel(logging.INFO)
    fh = logging.FileHandler(settings.log_file, encoding="utf-8")
    fh.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    fh.addFilter(RedactFilter(settings.secret_values))
    log.addHandler(fh)


@dataclass
class RunReport:
    stopped: str | None = None
    progressed: list[str] = field(default_factory=list)
    waiting: list[str] = field(default_factory=list)
    failed: list[str] = field(default_factory=list)


def new_job_id() -> str:
    return f"{datetime.now():%Y%m%d}-{secrets.token_hex(2)}"


class Orchestrator:
    def __init__(self, settings: Settings, db: DB, llm):
        self.s = settings
        self.db = db
        self.ctx = Ctx(settings, db, llm)
        self.agents = agents_for_phase(settings.phase)
        setup_logging(settings)

    # ---- guards
    def paused(self) -> bool:
        return self.s.pause_file.exists()

    def limited_until(self) -> float | None:
        f = self.s.limit_file
        if not f.exists():
            return None
        until = float(f.read_text().strip() or 0)
        if until <= time.time():
            f.unlink()
            return None
        return until

    def new_job(self) -> Job:
        job = self.db.create_job(new_job_id())
        log.info("created job %s", job.id)
        return job

    # ---- main loop
    def run(self, auto_new: bool = True, max_steps: int = 20) -> RunReport:
        rep = RunReport()
        if self.paused():
            rep.stopped = "PAUSE file present: nothing runs. Delete it (python -m ytp resume) to continue."
            return rep
        if (until := self.limited_until()) is not None:
            rep.stopped = f"Usage limit: resuming after {datetime.fromtimestamp(until):%Y-%m-%d %H:%M}."
            return rep
        if auto_new and not any(j.state not in INACTIVE for j in self.db.list_jobs()):
            self.new_job()

        steps = 0
        progressed = True
        while progressed and steps < max_steps:
            progressed = False
            for job in self.db.list_jobs():
                if job.state in INACTIVE:
                    continue
                if self.paused():
                    rep.stopped = "PAUSE file appeared: stopped cleanly between steps."
                    return rep
                agent = self.agents.get(job.state)
                if agent is None:
                    msg = f"{job.id} [{job.state.value}]: next agent arrives in a later phase"
                    if job.state in (State.QA_PASSED,):
                        msg = f"{job.id} [{job.state.value}]: waiting for your review/approval"
                    rep.waiting.append(msg)
                    continue
                if blockers := agent.blockers(job, self.ctx):
                    rep.waiting += [f"{job.id} [{job.state.value}]: {b}" for b in blockers]
                    continue
                steps += 1
                log.info("job %s: running %s", job.id, agent.name)
                try:
                    job = agent.run(job, self.ctx)
                    rep.progressed.append(f"{job.id}: {agent.name} done -> {job.state.value}")
                    log.info("job %s -> %s", job.id, job.state.value)
                    progressed = True
                except UsageLimitReached as e:
                    self.db.close_open_runs(job.id, "limit", "Claude usage limit")
                    until = e.reset_epoch or (time.time() + 3600)
                    self.s.limit_file.write_text(str(until))
                    log.warning("usage limit reached during %s on %s", agent.name, job.id)
                    rep.stopped = (f"Claude usage limit reached; job {job.id} kept in {job.state.value}. "
                                   f"Run again after {datetime.fromtimestamp(until):%Y-%m-%d %H:%M}.")
                    return rep
                except TransientLLMError as e:
                    self.db.close_open_runs(job.id, "error", str(e))
                    log.warning("transient error on %s/%s: %s", job.id, agent.name, e)
                    rep.waiting.append(f"{job.id}: temporary Claude error, will retry on next run")
                except (AgentFailed, LLMError) as e:
                    self.db.close_open_runs(job.id, "failed", str(e))
                    log.error("job %s failed in %s: %s", job.id, agent.name, e)
                    self.db.transition(job.id, job.state, State.FAILED, actor=agent.name, reason=str(e)[:2000])
                    rep.failed.append(f"{job.id}: {agent.name} failed: {str(e)[:300]}")
                if steps >= max_steps:
                    break
        return rep
