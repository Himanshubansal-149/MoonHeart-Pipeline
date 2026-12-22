from __future__ import annotations

import json
import re

from ..db import Job
from ..history import past_structures, past_titles, tokens
from ..schemas import ScriptOutput
from ..states import State
from .base import Ctx, LLMAgent, SemanticError

FIRST_HAND_RE = re.compile(
    r"\b(I|we)\s+(have\s+|'ve\s+)?(personally\s+)?(tested|tried|used|been using|benchmarked|measured)\b"
    r"|\bin my (own )?experience\b|\bI personally\b", re.I)


class ScriptAgent(LLMAgent):
    name = "script"
    from_state = State.RESEARCHED
    to_state = State.SCRIPTED
    output_file = "script.json"
    schema = ScriptOutput
    tools = ["WebFetch"]          # reads its sources; no search, no shell
    max_turns = 30

    def blockers(self, job: Job, ctx: Ctx) -> list[str]:
        b = []
        if job.data.get("chosen_topic") is None:
            b.append(f"pick a topic:  python -m ytp topics {job.id}   then   python -m ytp pick {job.id} <n>")
        if not job.data.get("owner_observation"):
            b.append(f'add your personal observation:  python -m ytp note {job.id} "..."')
        return b

    def task(self, job: Job, ctx: Ctx) -> str:
        rewrite = None
        if job.data.get("factcheck_edits"):
            d = ctx.settings.jobs_dir / job.id
            drafts = sorted(d.glob("script-round*.json"))
            rewrite = {
                "why": "the fact-checker rejected your last draft; fix every required edit, keep what was fine",
                "required_edits": job.data["factcheck_edits"],
                "previous_draft": json.loads(drafts[-1].read_text(encoding="utf-8")) if drafts else None,
            }
        return json.dumps({
            "rewrite_request": rewrite,
            "chosen_topic": job.data["chosen_topic"],
            "owner_personal_observation": job.data["owner_observation"],
            "past_titles": past_titles(ctx.db, ctx.settings, exclude_job=job.id),
            "recent_video_structures": past_structures(ctx.db, ctx.settings, exclude_job=job.id),
            "instructions": [
                "Open the topic's sources before writing. Use only facts you can see there; add any new URL "
                "you rely on to extra_sources.",
                "List every factual statement as a claim in its scene with its source. Mark explanatory "
                "comparisons as analogy (no source needed).",
                "Audience 13-40 worldwide: explain each technical word the first time; no jargon walls.",
                "Correct one common misconception (misconception field) with a source.",
                "on_screen_visual must be concrete enough for a designer to draw it.",
                "The owner's observation goes in personal_observation_scene_id, attributed to the owner "
                "('one thing I noticed...'). No other first-hand experience anywhere.",
                "Scene ids are s01, s02, ... Narration is spoken aloud: no markdown, URLs or symbols.",
                "Pick a structure different from recent_video_structures and say why in "
                "structure_differs_because.",
                "Description: plain text, what the viewer will learn, source links, chapter list without times.",
            ],
        }, indent=1)

    def check(self, job: Job, out: ScriptOutput, ctx: Ctx) -> ScriptOutput:
        problems = []
        topic = job.data["chosen_topic"]
        allowed = {str(u).rstrip("/") for u in topic["sources"]} | {str(u).rstrip("/") for u in out.extra_sources}
        if str(out.misconception.source_url).rstrip("/") not in allowed:
            problems.append(f"misconception source {out.misconception.source_url} is not in the topic sources "
                            "or extra_sources")
        for s in out.scenes:
            urls = [str(c.source_url) for c in s.claims if c.source_url] + ([str(s.source_url)] if s.source_url else [])
            for u in urls:
                if u.rstrip("/") not in allowed:
                    problems.append(f"{s.id}: source {u} is not in the topic sources or extra_sources")
            if s.id != out.personal_observation_scene_id and FIRST_HAND_RE.search(s.narration):
                problems.append(f"{s.id}: claims first-hand experience ({FIRST_HAND_RE.search(s.narration).group(0)!r}); "
                                "only the owner's observation scene may do that")
        obs = tokens(job.data["owner_observation"])
        scene = next(s for s in out.scenes if s.id == out.personal_observation_scene_id)
        if obs and len(obs & tokens(scene.narration)) / len(obs) < 0.4:
            problems.append(f"{scene.id}: the owner's personal observation is missing or changed beyond recognition")
        recent = [p["structure"] for p in past_structures(ctx.db, ctx.settings, exclude_job=job.id, limit=3)]
        if out.structure_label.lower() in {(r or "").lower() for r in recent}:
            problems.append(f"structure {out.structure_label!r} was used in the last 3 videos; vary it")
        if problems:
            raise SemanticError("; ".join(problems))
        return out
