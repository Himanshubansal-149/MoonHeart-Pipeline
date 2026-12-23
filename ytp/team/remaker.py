"""Remaker: our own, better Short, written from the Breakdown.

Claude reads the Breakdown, finds a real source for every fact (read-only WebSearch/WebFetch, nothing else),
and writes the scene-by-scene blueprint the production agents follow: narration with emotional delivery,
on-screen text, animated visuals with generator prompts, motion, sound, a style bible and a music plan.
Code checks it: scenes cover the Short with no gaps, the hook is fast, lines fit their time, every fact is used
and its source opens, nothing is copied from the original, and every visual is animated (no real photos).
Output: data/remakes/<original id>/remake.json + script.md, and data/remakes/latest.json.

Footage mode (the default): before writing, Claude names NASA/ESA searches for the topic, code finds the clips we
may use (free or CC BY licence, HD, real footage) and Claude sees their thumbnails. It then writes ONLY scenes
those clips can show, naming the clip for each scene. So no scene is left without footage, and the Footage
scout simply downloads what the Remaker chose. Too little footage for a topic: give that Short up (GiveUp).
"""
from __future__ import annotations

import json
import re
import urllib.parse
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ..agents.base import SAFETY, AgentFailed, Ctx, GiveUp, LLMAgent, SemanticError, atomic_write
from ..schemas import FootageSearch, RemakeOutput, SceneSearch, TopicSearch
from ..signals import http
from . import breakdown as bd
from . import picker

MIN_S, MAX_S = 12.0, 45.0
WORDS_PER_S = 3.2
READ_WORDS_PER_S = 2.5   # no-voice mode: on-screen words a viewer can read per second
MENU_MIN = 4          # fewer usable clips than this: the topic cannot be made from footage
MENU_USES = 2         # one clip for at most this many scenes
MIN_CLIP_FIT = 6      # a scene must be written for its clip
LIBRARY_MAX = 8       # clips from our own library added to the menu at most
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

    def __init__(self, mode: str = "footage", voice: bool = True):
        if mode not in ("footage", "animated"):
            raise ValueError(mode)
        self.mode, self.voice = mode, voice
        self._menu: dict[str, dict] = {}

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
        self._trace_dir = d / "trace"
        images, queries = None, []
        if self.mode == "footage":
            menu, thumbs, queries = self.footage_menu(ctx, d, b, brief)
            self._menu = menu
            images = [thumbs[k] for k in menu]
            task["footage_menu (image k is the k-th picture above)"] = [{"image": i + 1, **m} for i, m in
                                                                        enumerate(menu.values())]
        mode = ("MODE: footage. Every scene shows one clip from footage_menu: write the story those clips can show."
                if self.mode == "footage" else "MODE: animated. Every visual is animated or generated.")
        if not self.voice:
            mode += ("\nNO VOICE: this Short has no narrator. Leave every `narration` empty and every "
                     "`delivery.emphasis` empty. The on-screen text tells the whole story over the music: every scene "
                     f"has `on_screen_text`, one short sentence (at most 14 words) that a viewer reads in time: the "
                     f"scene lasts at least words / {READ_WORDS_PER_S:g} + 0.8 seconds. Hook text: at most 6 words (the hook lasts at most 3.5 s). "
                     "The text is the script, so it carries the wonder, the facts (with fact_ids) and the payoff, "
                     "and the last text is a complete sentence. Use one emoji now and then, not in every line.")
        prompt = "\n\n".join([SAFETY, "YOUR BRIEF:\n" + brief, mode,
                              "TASK INPUT:\n" + json.dumps(task, ensure_ascii=False, indent=1),
                              self.output_contract()])
        out, _, _ = self.ask(ctx, prompt, RemakeOutput, self.check_remake, images=images)
        result = {"at": now.strftime("%Y-%m-%dT%H:%M:%SZ"), "seconds": out.scenes[-1].end_s, "mode": self.mode,
                  "voice_over": self.voice,
                  "original": b["video"], **out.model_dump(mode="json", exclude={"self_check"})}
        if self.mode == "footage":
            result["footage_queries"] = queries
        d.mkdir(parents=True, exist_ok=True)
        text = json.dumps(result, indent=2, ensure_ascii=False)
        atomic_write(d / "remake.json", text)
        atomic_write(d / "script.md", script_md(result))
        atomic_write(remakes_dir(root) / "latest.json", text)
        return result

    # ---------------------------------------------------------------- footage menu
    def footage_menu(self, ctx: Ctx, d: Path, b: dict, brief: str) -> tuple[dict[str, dict], dict[str, Path], list[str]]:
        """The clips we may use for this topic, found before a line is written. Saved, so a retry costs nothing."""
        from ..media import footage as fs
        from .footage import FootageScout
        p = d / "menu.json"
        if p.exists():
            saved = json.loads(p.read_text(encoding="utf-8"))
            menu = {c["key"]: c for c in saved["clips"]}
            return ({k: _menu_entry(fs.Clip(**_clip_fields(c))) for k, c in menu.items()},
                    {k: Path(c["thumb_file"]) for k, c in menu.items()}, saved["queries"])
        if http.CACHE_DIR is None:
            http.CACHE_DIR = ctx.settings.root / "data" / "cache"
        task = {"short": b["video"]["title"], "summary": b["summary"], "remake_advice": b["remake"],
                "what_it_shows": [s["what_happens"] for s in b["segments"]]}
        prompt = "\n\n".join([SAFETY, "YOUR BRIEF:\n" + brief,
                              "STEP 1: before writing, name the searches that find real NASA and ESA footage for "
                              "this topic (planets, the Sun, Earth from space, galaxies, simulations...). The "
                              "story will be written around what they find.",
                              "TASK INPUT:\n" + json.dumps(task, ensure_ascii=False, indent=1),
                              self.output_contract(TopicSearch)])
        q, _, _ = self.ask(ctx, prompt, TopicSearch, _check_queries, tools=[], max_turns=3)
        scout = FootageScout()
        pool, _ = scout._candidates(FootageSearch(scenes=[SceneSearch(n=i + 1, need=f"footage of {x}", queries=[x])
                                                          for i, x in enumerate(q.queries)]), d / "thumbs")
        thumbs = dict(scout._thumbs)
        media = ctx.settings.media     # clips already in our library: no download, licence already recorded
        added = 0
        for x in q.queries:
            for e in fs.library(media, x)[:3]:
                pic = fs.footage_dir(media) / (e.get("thumb") or "")
                if e["key"] not in pool and e.get("thumb") and pic.exists() and added < LIBRARY_MAX:
                    pool[e["key"]], thumbs[e["key"]] = fs.clip_from_index(e), pic
                    added += 1
        if len(pool) < MENU_MIN:
            raise GiveUp(f"remaker: only {len(pool)} usable NASA/ESA clips exist for this topic "
                         f"(searched: {', '.join(q.queries)}); a footage Short needs at least {MENU_MIN}")
        d.mkdir(parents=True, exist_ok=True)
        atomic_write(p, json.dumps({"queries": q.queries, "clips": [
            {**fs.as_dict(c), "thumb_file": thumbs[k].as_posix()} for k, c in pool.items()]},
            indent=1, ensure_ascii=False))
        return {k: _menu_entry(c) for k, c in pool.items()}, thumbs, q.queries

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
        if not self.voice:
            problems += self._check_text_only(sc)
        spoken = 0
        for s in sc:
            dur = s.end_s - s.start_s
            if dur <= 0:
                problems.append(f"scene {s.n} ends before it starts")
                continue
            n = len(_words(s.narration))
            spoken += n
            if not self.voice:
                continue
            if n > WORDS_PER_S * dur + 1:
                problems.append(f"scene {s.n}: {n} words cannot be said well in {dur:g} s "
                                f"(max about {int(WORDS_PER_S * dur)}); shorten the line or lengthen the scene")
            low = s.narration.lower()
            missing = [w for w in s.delivery.emphasis if w.lower() not in low]
            if missing:
                problems.append(f"scene {s.n}: emphasis words {missing} are not in its narration")
            if len(s.on_screen_text.split()) > 6:
                problems.append(f"scene {s.n}: on-screen text must be at most 6 words")
        said = [(s.narration if self.voice else s.on_screen_text).strip() for s in sc]
        last = next((x for x in reversed(said) if x), "")
        if last and (re.search(r"(\.\.\.|…|,|-|—|:)$", last)
                     or _words(last)[-1:] in (["while"], ["and"], ["because"], ["but"], ["so"], ["as"], ["when"],
                                              ["until"], ["or"], ["then"], ["the"], ["a"], ["that"], ["which"])):
            problems.append(f"the last line '{last}' is unfinished; it sounds like the video cut the voice off. "
                            "End on a complete sentence: a payoff or a question")
        if self.voice and total and spoken < 0.8 * total:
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
        if self.mode == "footage":
            problems += self._check_clips(sc)
        else:
            visual = [out.style.look, *out.style.recurring,
                      *(t for s in sc for t in (s.visual, s.image_prompt, s.motion))]
            bad = sorted({m.group(0) for t in visual for m in bd.NOT_ANIMATED.finditer(t)
                          if not bd._negated(t, m.start())})
            if bad:
                problems.append(f"visuals must be animated or generated only; remove {bad}")
            short = [s.n for s in sc if len(s.image_prompt) < 20]
            if short:
                problems.append(f"scenes {short} need an image_prompt a generator can use (20+ characters)")
        if out.music.source == "licensed_from_original" and b["music"]["reuse"] != "yes_licence_shown":
            problems.append("the original's music has no free licence; use royalty_free_library")
        if problems:
            raise SemanticError("; ".join(problems))
        out.scenes = sc
        return out


    @staticmethod
    def _check_text_only(sc) -> list[str]:
        problems = []
        for s in sc:
            if s.narration.strip():
                problems.append(f"scene {s.n}: this Short has no voice; leave narration empty")
            if s.delivery.emphasis:
                problems.append(f"scene {s.n}: no voice, so delivery.emphasis must be empty")
            words = len(_words(s.on_screen_text))
            if not words:
                problems.append(f"scene {s.n}: with no voice every scene needs on_screen_text")
                continue
            need = words / READ_WORDS_PER_S + 0.8
            if s.end_s - s.start_s + 0.05 < need:
                problems.append(f"scene {s.n}: {words} words need {need:.1f} s to read; the scene is "
                                f"{s.end_s - s.start_s:g} s. Shorten the text or lengthen the scene")
            if words > 14:
                problems.append(f"scene {s.n}: at most 14 words on screen")
        if sc and len(_words(sc[0].on_screen_text)) > 6:
            problems.append("scene 1 is the hook: at most 6 words on screen")
        return problems

    def _check_clips(self, sc) -> list[str]:
        problems, uses = [], {}
        for s in sc:
            if s.clip not in self._menu:
                problems.append(f"scene {s.n}: clip must be a key from footage_menu (got {s.clip!r})")
                continue
            uses[s.clip] = uses.get(s.clip, 0) + 1
            if s.backup_clip is not None and (s.backup_clip not in self._menu or s.backup_clip == s.clip):
                problems.append(f"scene {s.n}: backup_clip must be a different footage_menu key, or null")
            if s.framing is None:
                problems.append(f"scene {s.n}: give framing (globe or fill)")
            if (s.clip_fit or 0) < MIN_CLIP_FIT:
                problems.append(f"scene {s.n}: clip_fit is {s.clip_fit}; write a line this clip really shows "
                                f"(fit {MIN_CLIP_FIT}+), or pick a better clip")
        over = sorted(k for k, n in uses.items() if n > MENU_USES)
        if over:
            problems.append(f"use one clip for at most {MENU_USES} scenes: {over}")
        return problems


def _check_queries(out: TopicSearch) -> TopicSearch:
    bad = [q for q in out.queries if not 1 <= len(q.split()) <= 6]
    if bad:
        raise SemanticError(f"searches must be 2 to 5 plain words: {bad}")
    return out


def _clip_fields(c: dict) -> dict:
    from dataclasses import fields
    from ..media import footage as fs
    names = {f.name for f in fields(fs.Clip)}
    return {k: v for k, v in c.items() if k in names}


def _menu_entry(c) -> dict:
    return c.brief()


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
                  f"- Sound: {s['sfx'] or '-'} · music: {s['music_cue']}"]
        if s.get("clip"):
            lines.append(f"- Footage: `{s['clip']}` ({s.get('framing')}, from the {s.get('clip_start') or 'start'}, "
                         f"fit {s.get('clip_fit')}/10)")
        if s.get("image_prompt"):
            lines.append(f"- Image prompt: `{s['image_prompt']}`")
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
