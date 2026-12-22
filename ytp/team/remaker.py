"""Remaker: our own, better Short, written from the Breakdown.

Claude reads the Breakdown, finds a real source for every fact (read-only WebSearch/WebFetch, nothing else),
and writes the scene-by-scene blueprint the production agents follow: narration with emotional delivery,
on-screen text, animated visuals with generator prompts, motion, sound, a style bible and a music plan.
Code checks it: scenes cover the Short with no gaps, the hook is fast, lines fit their time, every fact is used
and its source opens, nothing is copied from the original, and every visual is animated (no real photos).
Output: data/remakes/<original id>/remake.json + script.md, and data/remakes/latest.json.
"""
from __future__ import annotations

import json
import re
import urllib.parse
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ..agents.base import SAFETY, AgentFailed, Ctx, LLMAgent, SemanticError, atomic_write
from ..schemas import RemakeOutput
from ..signals import http
from . import breakdown as bd
from . import picker

MIN_S, MAX_S = 12.0, 45.0
WORDS_PER_S = 3.2
BAD_SOURCES = re.compile(r"(^|\.)(youtube\.com|youtu\.be|tiktok\.com|instagram\.com|facebook\.com|x\.com|twitter\.com|"
                         r"reddit\.com|quora\.com|pinterest\.\w+)$", re.I)


def remakes_dir(root: Path) -> Path:
    return root / "data" / "remakes"


def _words(s: str) -> list[str]:
    return re.findall(r"[a-z0-9']+", s.lower())


def _shingles(s: str, n: int = 6) -> set[tuple[str, ...]]:
    w = _words(s)
    return {tuple(w[i:i + n]) for i in range(len(w) - n + 1)}


class RemakerAgent(LLMAgent):
    name = "remaker"
    schema = RemakeOutput
    tools = ["WebSearch", "WebFetch"]   # read-only: find and open a source for every fact; no shell, no files
    max_turns = 40

    def run_on(self, ctx: Ctx, video_id: str | None = None, force: bool = False,
               now: datetime | None = None) -> dict:
        now = now or datetime.now(timezone.utc)
        root = ctx.settings.root
        b = self._breakdown(root, video_id)
        vid = b["video"]["id"]
        d = remakes_dir(root) / vid
        if not force and (d / "remake.json").exists():
            return json.loads((d / "remake.json").read_text(encoding="utf-8"))
        self._b = b
        self._original = [b["video"]["title"], self._description(ctx, vid)] + [
            s["on_screen_text"] for s in b["segments"] if s["on_screen_text"]]
        task = {"breakdown": {k: b[k] for k in ("video", "summary", "format", "segments", "scores", "speech", "music",
                                                 "claims", "why_it_went_viral", "shared_with_references",
                                                 "weaknesses", "remake", "unknowns")},
                "owner_reference_shorts (the style the owner wants)": picker.references(root),
                "length": f"{MIN_S:g} to {MAX_S:g} seconds; aim for {b['remake']['target_seconds']} s"}
        brief = (root / "agents" / "remaker.md").read_text(encoding="utf-8")
        prompt = "\n\n".join([SAFETY, "YOUR BRIEF:\n" + brief,
                              "TASK INPUT:\n" + json.dumps(task, ensure_ascii=False, indent=1),
                              self.output_contract()])
        self._trace_dir = d / "trace"
        out, _, _ = self.ask(ctx, prompt, RemakeOutput, self.check_remake)
        result = {"at": now.strftime("%Y-%m-%dT%H:%M:%SZ"), "seconds": out.scenes[-1].end_s,
                  "original": b["video"], **out.model_dump(mode="json", exclude={"self_check"})}
        d.mkdir(parents=True, exist_ok=True)
        text = json.dumps(result, indent=2, ensure_ascii=False)
        atomic_write(d / "remake.json", text)
        atomic_write(d / "script.md", script_md(result))
        atomic_write(remakes_dir(root) / "latest.json", text)
        return result

    @staticmethod
    def _breakdown(root: Path, video_id: str | None) -> dict:
        if video_id:
            p = bd.breakdowns_dir(root) / video_id / "breakdown.json"
            if not p.exists():
                raise AgentFailed(f"remaker: {video_id} has not been broken down yet")
            return json.loads(p.read_text(encoding="utf-8"))
        b = bd.latest(root)
        if b is None:
            raise AgentFailed("remaker: the Breakdown has not taken a Short apart yet")
        return b

    @staticmethod
    def _description(ctx: Ctx, vid: str) -> str:
        from . import scout
        return scout.load(ctx.settings.intel_dir).get("items", {}).get(vid, {}).get("description", "")

    def check_remake(self, out: RemakeOutput) -> Any:
        b = self._b
        problems: list[str] = []
        if out.based_on != b["video"]["id"]:
            problems.append(f"based_on must be {b['video']['id']}")
        sc = sorted(out.scenes, key=lambda s: s.start_s)
        if [s.n for s in sc] != list(range(1, len(sc) + 1)):
            problems.append("number the scenes 1, 2, 3... in time order")
        if sc[0].start_s > 0.3:
            problems.append("scene 1 must start at 0 s")
        for a, c in zip(sc, sc[1:]):
            if abs(c.start_s - a.end_s) > 0.3:
                problems.append(f"scenes must join with no gap or overlap (scene {a.n} ends {a.end_s:g}s, "
                                f"scene {c.n} starts {c.start_s:g}s)")
                break
        total = sc[-1].end_s
        if not MIN_S <= total <= MAX_S:
            problems.append(f"the Short must be {MIN_S:g} to {MAX_S:g} s long; yours is {total:g} s")
        h = sc[0]
        if h.beat != "hook" or h.end_s - h.start_s > 3.5 or not h.on_screen_text.strip():
            problems.append("scene 1 must be the hook: at most 3.5 s, with on-screen text")
        spoken = 0
        for s in sc:
            dur = s.end_s - s.start_s
            if dur <= 0:
                problems.append(f"scene {s.n} ends before it starts")
                continue
            n = len(_words(s.narration))
            spoken += n
            if n > WORDS_PER_S * dur + 1:
                problems.append(f"scene {s.n}: {n} words cannot be said well in {dur:g} s "
                                f"(max about {int(WORDS_PER_S * dur)}); shorten the line or lengthen the scene")
            low = s.narration.lower()
            missing = [w for w in s.delivery.emphasis if w.lower() not in low]
            if missing:
                problems.append(f"scene {s.n}: emphasis words {missing} are not in its narration")
            if len(s.on_screen_text.split()) > 6:
                problems.append(f"scene {s.n}: on-screen text must be at most 6 words")
        if total and spoken < 0.8 * total:
            problems.append(f"only {spoken} spoken words in {total:g} s; the voice carries these Shorts, write more")
        ids = [f.id for f in out.facts]
        if len(set(ids)) != len(ids):
            problems.append("fact ids must be unique")
        used = {i for s in sc for i in s.fact_ids}
        unknown = sorted(used - set(ids))
        if unknown:
            problems.append(f"scenes use facts that are not in `facts`: {unknown}")
        unused = sorted(set(ids) - used)
        if unused:
            problems.append(f"facts {unused} are not used by any scene; use them or remove them")
        for f in out.facts:
            u = str(f.source_url)
            host = urllib.parse.urlsplit(u).hostname or ""
            if BAD_SOURCES.search(host):
                problems.append(f"{f.id}: {host} is not a fact source; use an agency, university, observatory, "
                                "encyclopaedia or paper")
            elif http.check_url(u) in ("missing", "error"):
                problems.append(f"{f.id}: the source {u} does not open; find a working page")
        orig = set().union(*(_shingles(t) for t in self._original)) if self._original else set()
        ours = [out.title, *(s.narration for s in sc), *(s.on_screen_text for s in sc)]
        copied = sorted({" ".join(g) for t in ours for g in _shingles(t) & orig})
        if copied:
            problems.append(f"these words are copied from the original; write your own: {copied[:3]}")
        if _words(out.title) == _words(b["video"]["title"]):
            problems.append("the title must be our own, not the original's")
        visual = [out.style.look, *out.style.recurring,
                  *(t for s in sc for t in (s.visual, s.image_prompt, s.motion))]
        bad = sorted({m.group(0) for t in visual for m in bd.NOT_ANIMATED.finditer(t)
                      if not bd._negated(t, m.start())})
        if bad:
            problems.append(f"visuals must be animated or generated only; remove {bad}")
        if out.music.source == "licensed_from_original" and b["music"]["reuse"] != "yes_licence_shown":
            problems.append("the original's music has no free licence; use royalty_free_library")
        if problems:
            raise SemanticError("; ".join(problems))
        out.scenes = sc
        return out


def script_md(r: dict) -> str:
    """The script and storyboard, readable by the owner."""
    o, st, mu, vo = r["original"], r["style"], r["music"], r["voice"]
    facts = {f["id"]: f for f in r["facts"]}
    lines = [f"# {r['title']}", "", r["logline"], "",
             f"{r['seconds']:g} s · remake of “{o['title']}” ({o['url']})" + (" · loops" if r["loops"] else ""), "",
             "## Why ours is better"] + [f"- {x}" for x in r["why_better"]] + [
             "", "## Voice", f"{vo['persona']} ({vo['gender']}, {vo['overall_emotion']})", "",
             "## Look", st["look"], "", f"Colours: {' '.join(st['palette'])} · Text: {st['typography']}", "",
             "Always on screen: " + "; ".join(st["recurring"]), "",
             "## Music", f"{mu['mood']}: {mu['genre']}, {mu['bpm']} BPM. {mu['energy_curve']} "
             f"({'our royalty-free library' if mu['source'] == 'royalty_free_library' else 'licensed from the original'})",
             "", "## Scenes", ""]
    for s in r["scenes"]:
        dv = s["delivery"]
        lines += [f"### {s['n']}. {s['start_s']:g}–{s['end_s']:g} s · {s['beat']}"]
        if s["narration"]:
            lines.append(f"> “{s['narration']}”  \n> *{dv['emotion']}, {dv['pace']}"
                         + (f", stress: {', '.join(dv['emphasis'])}" if dv["emphasis"] else "")
                         + (f", pause {dv['pause_after_s']:g} s" if dv["pause_after_s"] else "") + "*")
        if s["on_screen_text"]:
            lines.append(f"- On screen: **{s['on_screen_text']}**")
        lines += [f"- Visual: {s['visual']}", f"- Motion: {s['motion']}",
                  f"- Sound: {s['sfx'] or '-'} · music: {s['music_cue']}",
                  f"- Image prompt: `{s['image_prompt']}`"]
        for i in s["fact_ids"]:
            lines.append(f"- Fact: {facts[i]['statement']} ([{facts[i]['source_name']}]({facts[i]['source_url']}))")
        lines.append("")
    if r["facts"]:
        lines += ["## Sources"] + [f"- {f['id']}: {f['statement']}: [{f['source_name']}]({f['source_url']}) "
                                   f"(“{f['quote']}”)" for f in r["facts"]] + [""]
    lines += ["## Not copied from the original"] + [f"- {x}" for x in r["not_copied"]] + [""]
    return "\n".join(lines)


def latest(root: Path) -> dict | None:
    try:
        return json.loads((remakes_dir(root) / "latest.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
