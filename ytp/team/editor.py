"""Editor: cuts the finished vertical Short from the voice, the NASA/ESA footage and our own phonk.

1. Claude (no tools) sees every scene's line, timing and chosen clip (with its thumbnail) and makes the
   creative calls: headline, camera move, colour look, how each scene enters and exits, the music for each
   moment, playback speed, and whether the Short loops back to its opening shot.
2. Code does the rest: measures each clip, finds the planet to frame it (or a 9:16 crop), picks the part of
   the clip to use, turns the music calls into our own phonk track, renders with FFmpeg (word-by-word
   captions, headlines, voice ducking the music), then checks length and loudness.
Big render files go in the media folder (outside OneDrive). Output: data/production/<id>/short.mp4 + edit.json.
"""
from __future__ import annotations

import json
import re
import subprocess
import time
import wave
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from ..agents.base import SAFETY, AgentFailed, Ctx, LLMAgent, SemanticError, atomic_write
from ..media import phonk
from ..media import shorts_edit as se
from ..schemas import EditPlan, SceneEdit
from . import footage, narrator, remaker

ZOOM = {"push_in": (1.0, 1.16), "pull_out": (1.16, 1.0), "drift": (1.03, 1.08)}
LOOK = {"natural": [],
        "punch": ["eq=contrast=1.1:saturation=1.2"],
        "darken": ["eq=brightness='-0.35*max(0\\,t-{D}*0.5)/({D}*0.5)':eval=frame"],
        "drain_colour": ["hue=s='max(0.1\\,1-0.9*t/({D}*0.8))'"],
        "warm": ["eq=gamma_r=1.12:gamma_b=0.9"],
        "cool": ["eq=gamma_r=0.92:gamma_b=1.12"]}
LOOP_TAIL_S = 1.3          # loop_back: the last this-many seconds return to the opening shot
TARGET_LUFS = -14.0


def _norm(w: str) -> str:
    return re.sub(r"[^\w']", "", w.lower())


def loudness(path: Path) -> float | None:
    p = subprocess.run([se.ffmpeg(), "-nostdin", "-hide_banner", "-i", str(path), "-af", "ebur128=framelog=quiet",
                        "-f", "null", "-"], capture_output=True, text=True, encoding="utf-8", errors="replace",
                       stdin=subprocess.DEVNULL, timeout=600, creationflags=se.NO_WINDOW)
    m = re.findall(r"I:\s*(-?[\d.]+) LUFS", p.stderr)
    return float(m[-1]) if m else None


class ShortsEditor(LLMAgent):
    name = "cutter"
    schema = EditPlan
    tools: list[str] = []      # sees the clips' thumbnails inside the prompt; no files, no shell
    max_turns = 3

    # the heavy parts are attributes so tests can replace them
    probe = staticmethod(se.probe)
    frame = staticmethod(se.gray_frame)
    blacks = staticmethod(se.black_spans)
    assemble = staticmethod(se.assemble)
    voice_only = staticmethod(se.voice_only)
    measure = staticmethod(loudness)

    def run_on(self, ctx: Ctx, video_id: str | None = None, force: bool = False,
               now: datetime | None = None, reuse_plan: bool = False) -> dict:
        """reuse_plan: keep the last edit's creative plan (no Claude call); the Fixer re-cuts this way."""
        now = now or datetime.now(timezone.utc)
        root = ctx.settings.root
        r = footage.FootageScout._remake(root, video_id)
        vid = r["based_on"]
        d = narrator.production_dir(root, vid)
        if not force and (d / "edit.json").exists() and (d / "short.mp4").exists():
            return json.loads((d / "edit.json").read_text(encoding="utf-8"))
        v = narrator.latest(root, vid)
        if v is None:
            raise AgentFailed("editor: record the voice-over first (Narrator)")
        f = footage.latest(root, vid)
        if f is None:
            raise AgentFailed("editor: find the footage first (Footage scout)")
        self._trace_dir = d / "trace"
        self._words = {s["n"]: [] for s in v["scenes"]}
        for ln in v["lines"]:
            self._words.setdefault(ln["scene"], []).extend(ln["words"])
        self._ns = [s["n"] for s in v["scenes"]]

        rs = {s["n"]: s for s in r["scenes"]}
        fs = {s["n"]: s for s in f["scenes"]}
        task_scenes, images = [], []
        for s in v["scenes"]:
            n, clip = s["n"], fs.get(s["n"], {})
            thumb = d / "thumbs" / f"{clip.get('clip')}.jpg"
            if not thumb.exists():   # footage mode: the Remaker's menu holds the thumbnails
                thumb = remaker.remakes_dir(root) / vid / "thumbs" / f"{clip.get('clip')}.jpg"
            if clip.get("clip") and thumb.exists():
                images.append(thumb)
            task_scenes.append({
                "n": n, "start_s": s["start_s"], "end_s": s["end_s"],
                "line": " ".join(w["w"] for w in self._words.get(n, [])),
                "words": [[w["w"], w["start_s"]] for w in self._words.get(n, [])],
                "remaker_on_screen_text": rs.get(n, {}).get("on_screen_text", ""),
                "remaker_music_cue": rs.get(n, {}).get("music_cue", ""), "beat": rs.get(n, {}).get("beat", ""),
                "clip": {"title": clip.get("title"), "fit": clip.get("fit"), "framing": clip.get("framing"),
                         "thumbnail": f"image {len(images)}" if clip.get("clip") and thumb.exists() else "none"}})
        task = {"short": r["title"], "loops": r["loops"], "voice_mood": v["mood"], "music_plan": r["music"],
                "scenes": task_scenes}
        brief = (root / "agents" / "shorts-editor.md").read_text(encoding="utf-8")
        prompt = "\n\n".join([SAFETY, "YOUR BRIEF:\n" + brief,
                              "TASK INPUT:\n" + json.dumps(task, ensure_ascii=False, indent=1),
                              self.output_contract()])
        old = latest(root, vid) if reuse_plan else None
        if old and sorted(p["n"] for p in old["plan"]["scenes"]) == sorted(self._ns):
            plan = EditPlan.model_validate(old["plan"])
        else:
            plan, _, _ = self.ask(ctx, prompt, EditPlan, self.check_plan, images=images or None)
        fixes = load_fixes(d)
        self._edges = {}
        for s in plan.scenes:                      # the Fixer's overrides win over the plan
            o = fixes.get(str(s.n), {})
            s.headline = o.get("headline") or s.headline
            s.look = o.get("look") or s.look
            self._edges[s.n] = o.get("crop_edges", [])

        notes: list[str] = []
        scenes, sections = self.cut(v, f, plan, notes)
        total = v["seconds"]
        d.mkdir(parents=True, exist_ok=True)
        music = d / "music.wav"
        self._write_music(root, vid, music, phonk.render(total + 0.5, sections, bpm=plan.bpm), plan.bpm, total)
        work = ctx.settings.media / "work" / vid
        t0 = time.time()
        self.assemble(scenes, d / "voice.wav", music, v["lines"], work, d / "short.mp4")
        quiet = None
        if (work / "picture.mp4").exists():   # the upload copy: voice only, the owner adds the song in the YouTube app
            quiet = self.voice_only(work / "picture.mp4", d / "voice.wav", d / "short_voice_only.mp4", total).name
        render_s = round(time.time() - t0, 1)

        checks = self.verify(d / "short.mp4", total, notes)
        result = {"at": now.strftime("%Y-%m-%dT%H:%M:%SZ"), "based_on": vid, "title": r["title"],
                  "seconds": total, "render_seconds": render_s, "plan": plan.model_dump(mode="json",
                                                                                         exclude={"self_check"}),
                  "cuts": [{"start_s": s.start_s, "end_s": s.end_s, "clip": Path(s.clip).name, "from_s": s.src_start,
                            "speed": round(s.speed, 3), "frame": s.frame, "crop": s.crop, "loop": s.loop,
                            "text": s.text} for s in scenes],
                  "music": {"file": "music.wav", "bpm": plan.bpm, "sections": sections},
                  "checks": checks, "notes": notes, "credits": f["description_credit"],
                  "video": "short.mp4", "video_voice_only": quiet}
        text = json.dumps(result, indent=2, ensure_ascii=False)
        atomic_write(d / "edit.json", text)
        return json.loads(text)          # the same plain JSON a rerun reads back

    # ---------------------------------------------------------------- the plan
    def check_plan(self, out: EditPlan) -> EditPlan:
        problems: list[str] = []
        got = sorted(s.n for s in out.scenes)
        if got != sorted(self._ns):
            problems.append(f"give exactly one edit for each scene {self._ns} (you gave {got})")
        for s in out.scenes:
            words = [w for w in s.headline.split() if re.search(r"\w", w)]
            if len(words) > 5:
                problems.append(f"scene {s.n}: the headline must be at most 5 words")
            if s.exit == "black_at_word":
                spoken = {_norm(w["w"]) for w in self._words.get(s.n, [])}
                if not s.black_word or _norm(s.black_word) not in spoken:
                    problems.append(f"scene {s.n}: black_word must be one word of that scene's line "
                                    f"({' '.join(w['w'] for w in self._words.get(s.n, []))})")
        first = min(out.scenes, key=lambda s: s.n)
        if first.music in ("silence", "stop"):
            problems.append("scene 1 is the hook: its music cannot be silence or stop")
        if problems:
            raise SemanticError("; ".join(problems))
        out.scenes = sorted(out.scenes, key=lambda s: s.n)
        return out

    # ---------------------------------------------------------------- the cut (code)
    def _shot(self, clip: Path, start_s: float, end_s: float, speed: float, hint: str, framing: str,
              notes: list[str], n: int) -> se.Scene:
        w, h, dur = self.probe(clip)
        D = end_s - start_s
        loop = False
        if D * speed + 0.2 > dur:
            slower = max(0.5, (dur - 0.25) / D)
            if slower < speed:
                notes.append(f"scene {n}: the clip is {dur:.1f} s, so it plays at {slower:.2f}x instead of {speed:g}x")
                speed = slower
            loop = D * speed + 0.2 > dur
            if loop:
                notes.append(f"scene {n}: the clip is too short even slowed down; it loops")
        need = D * speed + 0.2
        avail = max(0.0, dur - need)
        src = 0.0 if loop else {"start": min(avail, 0.05 * dur), "middle": avail / 2, "end": max(0.0, avail - 0.2)}[hint]
        if not loop:
            src = self._skip_black(clip, src, need, avail, notes, n)
        a = self.frame(clip, src + min(0.5, need / 2))
        box = se.globe_box(a, w, h) if framing == "globe" else None
        if framing == "globe" and box is None:
            notes.append(f"scene {n}: no single round object to centre, so the clip fills the screen")
        frame, crop = ("globe", box) if box else ("fill", se.fill_box(a, w, h))
        return se.Scene(start_s, end_s, clip, src_start=round(src, 2), speed=speed, frame=frame, crop=crop, loop=loop)

    def _skip_black(self, clip: Path, src: float, need: float, avail: float, notes: list[str], n: int) -> float:
        """Move the shot off the clip's own black stretches (fade-ins, gaps between sections)."""
        spans = self.blacks(clip)
        if not spans:
            return src
        hit = lambda s: [(a, b) for a, b in spans if a < s + need and b > s]
        if not hit(src):
            return src
        options = sorted({0.0, avail, *(min(avail, b + 0.05) for _, b in spans),
                          *(max(0.0, a - need - 0.05) for a, _ in spans)}, key=lambda s: abs(s - src))
        best = next((s for s in options if not hit(s)), None)
        if best is None:   # black everywhere a shot this long could sit: keep the least black window
            best = min(options, key=lambda s: sum(min(b, s + need) - max(a, s) for a, b in hit(s)))
        notes.append(f"scene {n}: the clip is black at {', '.join(f'{a:g}-{b:g} s' for a, b in hit(src))}; "
                     f"the shot starts at {best:.2f} s instead of {src:.2f} s")
        return best

    def cut(self, v: dict, f: dict, plan: EditPlan, notes: list[str]) -> tuple[list[se.Scene], list[tuple]]:
        fs = {s["n"]: s for s in f["scenes"]}
        times = {s["n"]: (s["start_s"], s["end_s"]) for s in v["scenes"]}
        last_file = next((Path(s["file"]) for s in f["scenes"] if s.get("file")), None)
        if last_file is None:
            raise AgentFailed("editor: the Footage scout downloaded no clips")
        scenes: list[se.Scene] = []
        sections: list[tuple[float, float, str]] = []
        first: se.Scene | None = None
        for e in plan.scenes:
            a, b = times[e.n]
            fx = fs.get(e.n, {})
            clip = Path(fx["file"]) if fx.get("file") else last_file
            if not fx.get("file"):
                notes.append(f"scene {e.n}: no clip of its own, so it reuses {clip.name}")
            last_file = clip
            tail = (plan.loop_back and e.n == plan.scenes[-1].n and len(plan.scenes) > 1
                    and b - a >= LOOP_TAIL_S + 1.0)
            cut_at = round(b - LOOP_TAIL_S, 2) if tail else b
            sc = self._shot(clip, a, cut_at, e.speed, fx.get("start", "start"), fx.get("framing", "fill"), notes, e.n)
            for edge in getattr(self, "_edges", {}).get(e.n, []):
                sc.crop = trim(sc.crop, edge, globe=sc.frame == "globe")
            sc.zoom, sc.text, sc.flash_in = ZOOM[e.move], e.headline, e.enter == "flash"
            sc.effects = list(LOOK[e.look])
            if e.enter == "fade_in":
                sc.effects.append("fade=in:st=0:d=0.6")
            music_end = cut_at
            if e.exit == "fade_out":
                sc.effects.append(f"fade=out:st={max(0.0, sc.dur - 0.6):.2f}:d=0.6")
            elif e.exit == "black_at_word":
                t = next(w["start_s"] for w in self._words[e.n] if _norm(w["w"]) == _norm(e.black_word))
                sc.effects.append(f"fade=out:st={max(0.0, t - a - 0.04):.2f}:d=0.06")
                music_end = t
            scenes.append(sc)
            sections.append((a, music_end, e.music))
            if music_end < cut_at:
                sections.append((music_end, cut_at, "stop"))
            if first is None:
                first = sc
            if tail:                       # return to the opening shot for the last moment: the Short loops
                back = se.Scene(cut_at, b, first.clip, src_start=first.src_start, speed=first.speed,
                                frame=first.frame, crop=first.crop, zoom=(1.0, 1.04), flash_in=True,
                                text=e.headline, loop=first.loop)
                scenes.append(back)
                sections.append((cut_at, b + 0.5, "full"))
        if sections:
            a, b, m = sections[-1]
            sections[-1] = (a, max(b, v["seconds"] + 0.5), m)
        return scenes, [(round(a, 3), round(b, 3), m) for a, b, m in sections]

    # ---------------------------------------------------------------- music and checks
    @staticmethod
    def _write_music(root: Path, vid: str, path: Path, audio: np.ndarray, bpm: int, seconds: float) -> None:
        with wave.open(str(path), "wb") as w:
            w.setnchannels(2)
            w.setsampwidth(2)
            w.setframerate(phonk.SR)
            w.writeframes((np.clip(audio, -1, 1) * 32767).astype(np.int16).tobytes())
        lib = root / "data" / "music" / "library.json"
        lib.parent.mkdir(parents=True, exist_ok=True)
        try:
            items = json.loads(lib.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            items = []
        rel = f"production/{vid}/music.wav"
        items = [i for i in items if i.get("file") != rel] + [{
            "file": rel, "made_by": "ytp.media.phonk (synthesised by us)",
            "licence": "our own work, no third-party audio", "bpm": bpm, "key": "F minor",
            "seconds": round(seconds + 0.5, 2), "used_in": [vid]}]
        atomic_write(lib, json.dumps(items, indent=1, ensure_ascii=False))

    def verify(self, video: Path, seconds: float, notes: list[str]) -> dict:
        try:
            w, h, dur = self.probe(video)
        except RuntimeError as e:
            raise AgentFailed(f"editor: the render cannot be read: {e}") from None
        lufs = self.measure(video)
        checks = {"size": f"{w}x{h}", "seconds": round(dur, 2), "lufs": lufs,
                  "vertical_1080x1920": (w, h) == (se.W, se.H),
                  "length_matches_voice": abs(dur - seconds) <= 0.3,
                  "loudness_ok": lufs is not None and abs(lufs - TARGET_LUFS) <= 2.0}
        if not checks["vertical_1080x1920"]:
            notes.append(f"the video is {w}x{h}, not 1080x1920")
        if not checks["length_matches_voice"]:
            notes.append(f"the video is {dur:.2f} s but the voice is {seconds:.2f} s")
        if not checks["loudness_ok"]:
            notes.append(f"loudness is {lufs} LUFS; YouTube plays at about {TARGET_LUFS:g}")
        return checks


def trim(crop: tuple[int, int, int, int], edge: str, keep: float = 0.82,
         globe: bool = False) -> tuple[int, int, int, int]:
    """Cut one edge off a crop box (a date stamp, a label) and keep its shape: the box shrinks away from that edge.
    A globe box shrinks evenly into its margin instead, so the planet stays whole and centred."""
    x, y, w, h = crop
    if globe:
        k = 0.9                                   # globe_box leaves a 15% margin: the planet still fits
        nw, nh = int(w * k) // 2 * 2, int(h * k) // 2 * 2
        return (x + (w - nw) // 2, y + (h - nh) // 2, nw, nh)
    nw, nh = int(w * keep) // 2 * 2, int(h * keep) // 2 * 2
    cx, cy = x + (w - nw) // 2, y + (h - nh) // 2          # centred on the other axis
    return {"bottom": (cx, y, nw, nh), "top": (cx, y + h - nh, nw, nh),
            "left": (x + w - nw, cy, nw, nh), "right": (x, cy, nw, nh)}[edge]


def load_fixes(d: Path) -> dict:
    """The Fixer's per-scene overrides: {"<n>": {"headline", "look", "crop_edges"}}."""
    try:
        return json.loads((d / "fixes.json").read_text(encoding="utf-8")).get("overrides", {})
    except (OSError, ValueError):
        return {}


def latest(root: Path, vid: str) -> dict | None:
    try:
        return json.loads((narrator.production_dir(root, vid) / "edit.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


__all__ = ["ShortsEditor", "SceneEdit", "latest"]
