"""Translator: Hindi version of the fact-checked script, for the Hindi audio track.

Translate, never rewrite: same scenes, same facts, every number kept as digits. Code verifies that, so a
translation cannot drop or change a checked number.
"""
from __future__ import annotations

import json
import re
from typing import Any

from .. import comms
from ..db import Job
from ..schemas import LocaliseOutput, ScriptOutput
from ..states import State
from .base import Ctx, LLMAgent, SemanticError

NUM_RE = re.compile(r"\d[\d,]*(?:\.\d+)?")
DEVANAGARI = re.compile(r"[\u0900-\u097F]")
LATIN = re.compile(r"[A-Za-z]")


def numbers(text: str) -> list[str]:
    return sorted(n.replace(",", "").rstrip(".") for n in NUM_RE.findall(text))


def load_script(ctx: Ctx, job: Job) -> ScriptOutput:
    return ScriptOutput.model_validate_json((ctx.settings.job_dir(job.id) / "script.json").read_text(encoding="utf-8"))


class StepAgent:
    """An agent inside the production stage: produces its file, never moves the job's state."""
    from_state = State.CHECKED
    to_state = State.CHECKED

    def done(self, job: Job, ctx: Ctx) -> bool:
        return (ctx.settings.job_dir(job.id) / self.output_file).exists()


class LocaliseAgent(StepAgent, LLMAgent):
    name = "localise"
    output_file = "script_hi.json"
    schema = LocaliseOutput
    tools: list[str] = []
    max_turns = 4

    def task(self, job: Job, ctx: Ctx) -> str:
        sc = load_script(ctx, job)
        return json.dumps({
            "chosen_title": job.data.get("chosen_title") or sc.title_options[0],
            "scenes": [{"id": s.id, "narration": s.narration} for s in sc.scenes],
            "rules": [
                "Translate every scene into natural, spoken Hindi (Devanagari) for curious people aged 13-40: "
                "the Hindi a good science YouTuber speaks, not textbook Hindi. Common English science words "
                "Hindi viewers say (black hole, galaxy, orbit, gravity) may stay as Devanagari loanwords.",
                "This is a translation of a FACT-CHECKED script: add, drop or change no fact, claim, name or hedge.",
                "Keep EVERY number as the same digits as in English (4.6 stays 4.6, 300,000 stays 300,000); "
                "translate the unit words around it (million = मिलियन, billion = बिलियन, km = किलोमीटर).",
                "Same scene ids in the same order. Written for the ear: short sentences, no brackets or symbols.",
                "glossary: technical terms and how you rendered them, so later videos stay consistent.",
                "title_hi: the chosen title in Hindi, under 100 characters.",
            ],
            "earlier_glossary": self._glossary(ctx, job),
        }, ensure_ascii=False, indent=1)

    def _glossary(self, ctx: Ctx, job: Job) -> list[dict]:
        seen, out = set(), []
        for p in sorted(ctx.settings.jobs_dir.glob("*/script_hi.json"), reverse=True):
            if p.parent.name == job.id:
                continue
            try:
                for g in json.loads(p.read_text(encoding="utf-8")).get("glossary", []):
                    if g["en"].lower() not in seen:
                        seen.add(g["en"].lower())
                        out.append(g)
            except (ValueError, KeyError):
                continue
        return out[:60]

    def check(self, job: Job, out: Any, ctx: Ctx) -> Any:
        sc = load_script(ctx, job)
        problems = []
        if [s.id for s in out.scenes] != [s.id for s in sc.scenes]:
            problems.append(f"scene ids must be exactly {[s.id for s in sc.scenes]} in that order")
        else:
            for en, hi in zip(sc.scenes, out.scenes):
                if numbers(en.narration) != numbers(hi.narration_hi):
                    problems.append(f"{en.id}: numbers must match the English exactly as digits: English has "
                                    f"{numbers(en.narration)}, Hindi has {numbers(hi.narration_hi)}")
                dev, lat = len(DEVANAGARI.findall(hi.narration_hi)), len(LATIN.findall(hi.narration_hi))
                if dev < 3 * max(lat, 1):
                    problems.append(f"{en.id}: write the narration in Devanagari (found too much Latin text)")
                ratio = len(hi.narration_hi) / max(1, len(en.narration))
                if not 0.6 <= ratio <= 1.7:
                    problems.append(f"{en.id}: the Hindi is {ratio:.1f}x the English length; translate the whole "
                                    "scene, no more and no less")
        if problems:
            raise SemanticError("; ".join(problems))
        return out

    def _finish(self, job: Job, out, ctx: Ctx, attempts: int) -> Job:
        from .base import atomic_write
        atomic_write(self.output_path(job, ctx), out.model_dump_json(indent=2))
        flag = f"delivered_{self.name}_{self.output_file}"
        if not ctx.db.get_job(job.id).data.get(flag):
            comms.deliver(ctx.db, job.id, self.name, getattr(out, "messages", []))
            ctx.db.update_data(job.id, **{flag: True})
        comms.mark_read(ctx.db, self.name, job.id)
        return ctx.db.get_job(job.id)
