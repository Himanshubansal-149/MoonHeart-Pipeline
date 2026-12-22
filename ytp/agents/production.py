"""Production stage: after the fact-check passes, three agents prepare the material for the video editor.

    translator (LLM)  -> script_hi.json   Hindi translation of the VERIFIED script (no new facts)
    narrator (code)   -> voice.json       one normalised WAV per scene, English and Hindi
    visual designer   -> visuals.json     shot list (LLM) turned into cards, diagrams, licensed images, thumbnails

The job stays in `checked` while they work; each step is idempotent and leaves its own output file, so
a crash or a usage limit resumes at the first unfinished step. The video editor (next to be built) moves
the job to `rendered`.
"""
from __future__ import annotations

from typing import ClassVar

from ..db import Job
from ..states import State
from .base import Ctx


class ProductionStage:
    name: str = "production"
    from_state: ClassVar[State] = State.CHECKED
    members: ClassVar[tuple[str, ...]] = ("localise", "voice", "visuals")

    def __init__(self):
        from .localise import LocaliseAgent
        from .visuals import VisualsAgent
        from .voice import VoiceAgent
        self.steps = [LocaliseAgent(), VoiceAgent(), VisualsAgent()]

    def next_step(self, job: Job, ctx: Ctx):
        return next((st for st in self.steps if not st.done(job, ctx)), None)

    def blockers(self, job: Job, ctx: Ctx) -> list[str]:
        st = self.next_step(job, ctx)
        if st is None:
            return ["voice-over and visuals are ready; the video editor is the next agent to be built"]
        # nothing starts (not even the translation) until the narrator and visual designer can finish
        return [b for step in self.steps[1:] if step is st or not step.done(job, ctx) for b in step.blockers(job, ctx)]

    def run(self, job: Job, ctx: Ctx) -> Job:
        st = self.next_step(job, ctx)
        self.name = st.name            # so the orchestrator reports which agent just worked
        return st.run(job, ctx)
