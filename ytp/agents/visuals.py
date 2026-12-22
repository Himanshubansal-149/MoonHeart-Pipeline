"""Visual designer: a shot list for every scene (LLM, no tools), then code makes every picture.

Priority (agents/05-visuals.md): generated diagrams and cards first, then openly licensed images
(NASA, Wikimedia Commons; licence checked per file), never logos or clips without a right to use them.
Code checks the plan: every second of narration covered, numbers on screen exactly as spoken (the
spoken numbers are fact-checked), at least 40% generated visuals, thumbnail text max 4 words.
"""
from __future__ import annotations

import json
import re
from typing import Any

from .. import comms
from ..db import Job
from ..media import cards, images
from ..schemas import GENERATED_KINDS, ShotListOutput
from .base import AgentFailed, Ctx, LLMAgent, SemanticError, atomic_write
from .localise import StepAgent, load_script
from .voice import merge_assets

TOLERANCE = 0.12
MIN_GENERATED_SHARE = 0.40
SCALE = {"thousand": 1e3, "million": 1e6, "billion": 1e9, "trillion": 1e12, "lakh": 1e5, "crore": 1e7}
NUM_WORD = re.compile(r"(\d[\d,]*(?:\.\d+)?)\s*(thousand|million|billion|trillion|lakh|crore)?", re.I)
TEMPLATES = {
    "title_card": "heading (+ optional text as subtitle). Openings and chapter starts.",
    "big_number": "number (as spoken, e.g. '13.8 billion') + text (what it measures). One striking figure.",
    "compare": "exactly 2 rows {label, value}: side by side, e.g. Earth vs Jupiter.",
    "steps": "heading + 2-5 short items: a process in order.",
    "scale": "heading + 2-5 rows {label, value, number}: bars to scale (log scale automatically when sizes "
             "differ hugely). number = the plain number behind value, e.g. value '4.6 billion years', "
             "number 4600000000.",
    "text": "text: one short sentence to read on screen (max 110 chars). Use sparingly.",
    "image": "image_source 'nasa' (space, Earth from orbit, rockets, telescopes) or 'commons' (anything else) + "
             "image_query (2-5 concrete words that name what should be IN the picture, e.g. 'Andromeda galaxy', "
             "'Saturn rings Cassini') + text (a caption, also used as a card if no licensed image is found).",
}


def spoken_numbers(text: str) -> set[float]:
    out = set()
    for n, word in NUM_WORD.findall(text):
        v = float(n.replace(",", "").rstrip("."))
        out.add(v)
        if word:
            out.add(v * SCALE[word.lower()])
    return out


def _close(v: float, allowed: set[float]) -> bool:
    return any(abs(v - a) <= 0.01 * max(abs(a), 1e-9) for a in allowed)


class VisualsAgent(StepAgent, LLMAgent):
    name = "visuals"
    output_file = "shotlist.json"        # the LLM's plan; visuals.json is the finished set
    schema = ShotListOutput
    tools: list[str] = []
    max_turns = 4

    def done(self, job: Job, ctx: Ctx) -> bool:
        return (ctx.settings.job_dir(job.id) / "visuals.json").exists()

    def blockers(self, job: Job, ctx: Ctx) -> list[str]:
        if not (ctx.settings.root / "data" / "fonts" / "Inter.ttf").exists():
            return ["the card font is not downloaded yet: python -m ytp visuals setup"]
        return []

    def _seconds(self, ctx: Ctx, job: Job) -> dict[str, float]:
        v = json.loads((ctx.settings.job_dir(job.id) / "voice.json").read_text(encoding="utf-8"))
        return {r["id"]: r["en"]["seconds"] for r in v["scenes"]}

    def task(self, job: Job, ctx: Ctx) -> str:
        sc, secs = load_script(ctx, job), self._seconds(ctx, job)
        topic = job.data.get("chosen_topic") or {}
        return json.dumps({
            "video_title": job.data.get("chosen_title") or sc.title_options[0],
            "category": topic.get("category"),
            "chapters": [c.model_dump() for c in sc.chapters],
            "scenes": [{"id": s.id, "narration": s.narration, "writer_visual_idea": s.on_screen_visual,
                        "writer_visual_type": s.visual_type, "narration_seconds": secs[s.id]} for s in sc.scenes],
            "shot_templates": TEMPLATES,
            "rules": [
                "For every scene, shots whose seconds add up to its narration_seconds (within 10%). "
                "Change the picture every 4-10 seconds; never one still for a whole long scene.",
                "Generated templates first: at least half the screen time should be cards and diagrams. "
                "Images where a real photo or artwork helps (planets, telescopes, nebulae).",
                "Numbers on screen must be exactly numbers the narration speaks. Never add a figure, date or "
                "label the narration does not say: the narration is fact-checked, your cards are not.",
                "No logos, no people's faces as the subject, nothing that needs copyrighted footage. "
                "No screen recordings (the channel does not use them for these topics).",
                "Short on-screen words: viewers listen; the screen shows, it does not repeat the narration.",
                "thumbnail: 2 different texts of 1-4 words (a curiosity hook, not the title; readable on a "
                "phone; truthful) + one image_source and image_query for a striking, image-led background.",
            ],
        }, ensure_ascii=False, indent=1)

    def check(self, job: Job, out: Any, ctx: Ctx) -> Any:
        sc, secs = load_script(ctx, job), self._seconds(ctx, job)
        by_id = {s.id: s for s in sc.scenes}
        problems = []
        if [s.id for s in out.scenes] != [s.id for s in sc.scenes]:
            raise SemanticError(f"scenes must be exactly {[s.id for s in sc.scenes]} in that order")
        total = generated = 0.0
        for plan in out.scenes:
            want = secs[plan.id]
            got = sum(sh.seconds for sh in plan.shots)
            if abs(got - want) > max(1.5, TOLERANCE * want):
                problems.append(f"{plan.id}: shots add up to {got:.1f}s but the narration is {want:.1f}s")
            scene = by_id[plan.id]
            spoken_text = scene.narration + " " + " ".join(c.text for c in scene.claims)
            allowed = spoken_numbers(spoken_text)
            for i, sh in enumerate(plan.shots, 1):
                total += sh.seconds
                generated += sh.seconds if sh.kind in GENERATED_KINDS else 0
                shown = " ".join([sh.heading, sh.text, sh.number, *sh.items, *(r.label + " " + r.value for r in sh.rows)])
                bad = [n for n in spoken_numbers(shown) if not _close(n, allowed)]
                bad += [r.number for r in sh.rows if r.number and not _close(r.number, allowed)]
                if bad:
                    problems.append(f"{plan.id} shot {i}: shows {sorted(set(bad))} which the narration does not say")
        if total and generated / total < MIN_GENERATED_SHARE:
            problems.append(f"only {generated / total:.0%} of screen time is generated cards/diagrams; "
                            f"make it at least {MIN_GENERATED_SHARE:.0%}")
        if problems:
            raise SemanticError("; ".join(problems))
        return out

    # ---- make every picture from the validated plan
    def _finish(self, job: Job, out: ShotListOutput, ctx: Ctx, attempts: int) -> Job:
        jd = ctx.settings.job_dir(job.id)
        atomic_write(self.output_path(job, ctx), out.model_dump_json(indent=2))
        flag = f"delivered_{self.name}_{self.output_file}"
        if not ctx.db.get_job(job.id).data.get(flag):
            comms.deliver(ctx.db, job.id, self.name, getattr(out, "messages", []))
            ctx.db.update_data(job.id, **{flag: True})
        comms.mark_read(ctx.db, self.name, job.id)
        try:
            result = self.make(job, out, ctx)
        except Exception as e:
            raise AgentFailed(f"visual designer: could not make the pictures: {e}") from e
        atomic_write(jd / "visuals.json", json.dumps(result, indent=2, ensure_ascii=False))
        return ctx.db.get_job(job.id)

    def make(self, job: Job, plan: ShotListOutput, ctx: Ctx) -> dict:
        jd = ctx.settings.job_dir(job.id)
        fonts = cards.Fonts(ctx.settings.root)
        secs = self._seconds(ctx, job)
        used: set[str] = set()
        assets, scenes, fallbacks = [], [], []
        for sp in plan.scenes:
            shots = []
            for i, sh in enumerate(sp.shots, 1):
                d = sh.model_dump()
                entry = {"kind": sh.kind, "seconds": sh.seconds}
                if sh.kind == "image":
                    got = images.find(sh.image_source, sh.image_query, used)
                    if got:
                        img, meta = got
                        f = jd / "visuals" / f"{sp.id}_{i:02d}.jpg"
                        cards.save_jpeg(cards.cover(img), f)
                        entry.update(file=f"visuals/{f.name}", caption=sh.text, motion="slow_zoom",
                                     source=meta["page"], licence=meta["licence"], attribution=meta["attribution"])
                        assets.append({"file": entry["file"], "type": "image", **meta})
                        shots.append(entry)
                        continue
                    fallbacks.append(f"{sp.id} shot {i}: no licensed image for '{sh.image_query}', used a card")
                f = jd / "visuals" / f"{sp.id}_{i:02d}.png"
                f.parent.mkdir(parents=True, exist_ok=True)
                cards.render(d, fonts, seed=f"{job.id}-{sp.id}-{i}").save(f)
                entry.update(file=f"visuals/{f.name}", motion="none" if sh.kind != "image" else "slow_zoom")
                assets.append({"file": entry["file"], "type": "generated card", "made_by": "Moonheart pipeline",
                               "licence": "own work", "font": cards.FONT_LICENCE["name"]})
                shots.append(entry)
            scenes.append({"id": sp.id, "narration_seconds": secs[sp.id], "shots": shots})

        thumbs, t = [], plan.thumbnail
        got = images.find(t.image_source, t.image_query, set())
        photo, tmeta = (got if got else (None, None))
        for v, text in enumerate(t.texts):
            f = jd / "thumbnails" / f"thumbnail_{'ab'[v]}.jpg"
            size = cards.save_jpeg(cards.thumbnail(photo, text, fonts, v, seed=job.id), f, max_bytes=2 * 1024 * 1024)
            thumbs.append({"file": f"thumbnails/{f.name}", "text": text, "bytes": size, "size": "1280x720"})
        if tmeta:
            assets.append({"file": "thumbnails/*", "type": "thumbnail background", **tmeta})
        assets.append({"file": "visuals/*.png, thumbnails/*", "type": "font", **cards.FONT_LICENCE})
        merge_assets(jd, "visuals", assets)
        credits = sorted({a["attribution"] for a in assets if a.get("attribution")})
        return {"scenes": scenes, "thumbnails": thumbs, "fallbacks": fallbacks,
                "description_credits": credits,
                "generated_share": round(sum(s["seconds"] for sc in scenes for s in sc["shots"]
                                             if s["kind"] in GENERATED_KINDS) /
                                         max(1e-9, sum(s["seconds"] for sc in scenes for s in sc["shots"])), 2)}
