"""Video editor (code, no LLM): voice + visuals + captions -> render/final.mp4 (1920x1080, 30 fps).

- Audio length drives timing: each scene lasts its English narration plus a short breath.
- Shots are stretched to fill their scene. If a scene's pictures would have to be stretched or squeezed
  too far, nothing is looped or frozen: the visual designer is asked for more footage (max 2 times).
- Burned-in English captions, captions_en.srt and captions_hi.srt, and audio_hi.m4a: the Hindi narration
  on the same timeline, for YouTube's second audio track.
- Optional music: only files the owner put in data/music/ (YouTube Audio Library), far below the voice.
- Checks the result: video and both audio tracks the same length, captions present, file readable.
"""
from __future__ import annotations

import hashlib
import json
import shutil
import tempfile
from pathlib import Path

import numpy as np
import soundfile as sf

from .. import comms
from ..db import Job
from ..media import captions as cap
from ..media import render
from ..states import State
from .base import AgentFailed, Ctx, atomic_write
from .localise import StepAgent, load_script
from .voice import merge_assets

GAP = 0.45            # breath between scenes
TAIL = 1.2            # hold after the last word
STRETCH_RANGE = (0.75, 1.35)
MAX_FOOTAGE_LOOPS = 2
MAX_HI_TEMPO = 1.25
MUSIC_GAIN = 0.06     # about -24 dB under the voice


def settings_file(root: Path) -> Path:
    return root / "data" / "editor.json"


def editor_settings(root: Path) -> dict:
    try:
        cfg = json.loads(settings_file(root).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        cfg = {}
    return {"burn_captions": True, "music": False, **cfg}


def music_files(root: Path) -> list[Path]:
    d = root / "data" / "music"
    return sorted(p for p in d.glob("*") if p.suffix.lower() in (".mp3", ".wav", ".m4a")) if d.exists() else []


def mmss(t: float) -> str:
    t = int(t)
    return f"{t // 3600}:{t % 3600 // 60:02d}:{t % 60:02d}" if t >= 3600 else f"{t // 60}:{t % 60:02d}"


class FootageProblem(Exception):
    pass


class EditorAgent(StepAgent):
    name = "editor"
    output_file = "render/render.json"
    to_state = State.RENDERED

    def done(self, job: Job, ctx: Ctx) -> bool:
        return False                      # it finishes by moving the job to `rendered`

    def blockers(self, job: Job, ctx: Ctx) -> list[str]:
        return []

    # ---------------------------------------------------------------- timeline
    def timeline(self, jd: Path) -> tuple[list[dict], int]:
        voice = json.loads((jd / "voice.json").read_text(encoding="utf-8"))
        vis = json.loads((jd / "visuals.json").read_text(encoding="utf-8"))
        shots = {s["id"]: s["shots"] for s in vis["scenes"]}
        scenes, t, problems = [], 0.0, []
        last = len(voice["scenes"]) - 1
        for i, v in enumerate(voice["scenes"]):
            slot = v["en"]["seconds"] + (TAIL if i == last else GAP)
            planned = sum(s["seconds"] for s in shots.get(v["id"], []))
            if not planned:
                problems.append(f"{v['id']}: no pictures at all")
                continue
            factor = slot / planned
            if not STRETCH_RANGE[0] <= factor <= STRETCH_RANGE[1]:
                problems.append(f"{v['id']}: pictures cover {planned:.1f}s but the narration needs {slot:.1f}s")
            scenes.append({"id": v["id"], "start": t, "end": t + slot, "voice": v, "shots": shots[v["id"]],
                           "factor": factor})
            t += slot
        if problems:
            raise FootageProblem("; ".join(problems))
        # frame-exact cut points from cumulative time (no drift over a long video)
        cuts = []
        for sc in scenes:
            acc = sc["start"]
            for sh in sc["shots"]:
                a = round(acc * render.FPS)
                acc += sh["seconds"] * sc["factor"]
                cuts.append((sc["id"], sh, a, round(acc * render.FPS)))
        for sc in scenes:
            sc["cuts"] = [(sh, a, b) for sid, sh, a, b in cuts if sid == sc["id"]]
        return scenes, round(scenes[-1]["end"] * render.FPS)

    # ---------------------------------------------------------------- audio
    def build_audio(self, jd: Path, scenes: list[dict], frames: int, work: Path, root: Path) -> dict:
        n = int(round(frames / render.FPS * render.SR))
        en, hi = np.zeros(n, dtype=np.float32), np.zeros(n, dtype=np.float32)
        stretched, cues = [], {"en": [], "hi": []}
        sc_text = {s.id: s.narration for s in self._script.scenes}
        hi_text = {s["id"]: s["narration_hi"] for s in self._hindi["scenes"]}
        for sc in scenes:
            start = int(round(sc["start"] * render.SR))
            slot = int(round((sc["end"] - sc["start"]) * render.SR))
            a = render.decode(jd / sc["voice"]["en"]["file"])
            en[start:start + len(a)] = a[: n - start]
            cues["en"] += cap.time_scene(sc_text[sc["id"]], a, render.SR, sc["start"])
            h_path = jd / sc["voice"]["hi"]["file"]
            h = render.decode(h_path)
            room = slot - int(0.08 * render.SR)
            if len(h) > room:
                factor = len(h) / room
                if factor > MAX_HI_TEMPO:
                    raise AgentFailed(f"editor: the Hindi narration of {sc['id']} is {factor:.2f}x longer than "
                                      "its English scene; shorten the Hindi translation of that scene")
                out = work / f"hi_{sc['id']}.wav"
                render.stretch(h_path, factor, out)
                h = render.decode(out)[:room]
                stretched.append({"scene": sc["id"], "tempo": round(factor, 3)})
            hi[start:start + len(h)] = h[: n - start]
            cues["hi"] += cap.time_scene(hi_text[sc["id"]], h, render.SR, sc["start"])
        music = None
        cfg = editor_settings(root)
        tracks = music_files(root)
        if cfg["music"] and tracks:
            pick = tracks[int(hashlib.md5(jd.name.encode()).hexdigest(), 16) % len(tracks)]
            mw = work / "music.wav"
            render.run(["-i", str(pick), "-af", "loudnorm=I=-14:TP=-2", "-ar", str(render.SR), "-ac", "1", str(mw)])
            m = render.decode(mw)
            m = np.tile(m, int(np.ceil(n / max(1, len(m)))))[:n] * MUSIC_GAIN
            fade = min(n, 3 * render.SR)
            m[:fade] *= np.linspace(0, 1, fade)
            m[-fade:] *= np.linspace(1, 0, fade)
            en += m
            hi += m
            music = {"file": pick.name, "source": "YouTube Audio Library (downloaded by the owner)", "gain": MUSIC_GAIN}
        for name, a in (("en", en), ("hi", hi)):
            sf.write(str(work / f"{name}.wav"), np.clip(a, -1, 1), render.SR, subtype="PCM_16")
        return {"stretched_hindi": stretched, "cues": cues, "music": music, "samples": n}

    # ---------------------------------------------------------------- run
    def run(self, job: Job, ctx: Ctx) -> Job:
        jd = ctx.settings.job_dir(job.id)
        out_dir = jd / "render"
        if (out_dir / "render.json").exists() and (out_dir / "final.mp4").exists():   # finished before a crash
            return ctx.db.transition(job.id, State.CHECKED, State.RENDERED, actor=self.name)
        run_id = ctx.db.start_run(job.id, self.name)
        try:
            result = self._render(job, ctx, jd, out_dir)
        except FootageProblem as e:
            ctx.db.finish_run(run_id, "invalid", 1, str(e))
            return self._ask_for_footage(job, ctx, str(e))
        except AgentFailed as e:
            ctx.db.finish_run(run_id, "invalid", 1, str(e))
            raise
        except Exception as e:
            ctx.db.finish_run(run_id, "invalid", 1, str(e))
            raise AgentFailed(f"editor: rendering failed: {e}") from e
        ctx.db.finish_run(run_id, "ok", 1)
        return ctx.db.transition(job.id, State.CHECKED, State.RENDERED, actor=self.name,
                                 reason=f"{mmss(result['duration'])} video rendered")

    def _ask_for_footage(self, job: Job, ctx: Ctx, problem: str) -> Job:
        loops = int(job.data.get("editor_footage_loops", 0)) + 1
        if loops > MAX_FOOTAGE_LOOPS:
            raise AgentFailed(f"editor: the pictures still do not fit the narration after {MAX_FOOTAGE_LOOPS} "
                              f"redesigns: {problem}")
        jd = ctx.settings.job_dir(job.id)
        for f in ("visuals.json", "shotlist.json"):
            if (jd / f).exists():
                (jd / f).replace(jd / f.replace(".json", f"-round{loops}.json"))
        ctx.db.post_message(job.id, self.name, "visuals", "request",
                            "I will not loop or freeze pictures to fill time. Please redo the shot list so the shots "
                            f"cover each scene's narration_seconds: {problem}")
        ctx.db.update_data(job.id, editor_footage_loops=loops)
        return ctx.db.get_job(job.id)

    def _render(self, job: Job, ctx: Ctx, jd: Path, out_dir: Path) -> dict:
        self._script = load_script(ctx, job)
        self._hindi = json.loads((jd / "script_hi.json").read_text(encoding="utf-8"))
        scenes, frames = self.timeline(jd)
        seconds = frames / render.FPS
        out_dir.mkdir(parents=True, exist_ok=True)
        cfg = editor_settings(ctx.settings.root)
        with tempfile.TemporaryDirectory(dir=out_dir) as tmp:
            work = Path(tmp)
            audio = self.build_audio(jd, scenes, frames, work, ctx.settings.root)
            clips, k = [], 0
            for sc in scenes:
                for sh, a, b in sc["cuts"]:
                    if b - a < 1:
                        continue
                    clip = work / f"c{k:04d}.mp4"
                    render.shot_clip(jd / sh["file"], b - a, sh.get("motion", "none"), k, clip)
                    clips.append(clip)
                    k += 1
            video = work / "video.mp4"
            render.concat(clips, video)
            (work / "captions_en.ass").write_text(cap.ass(audio["cues"]["en"]), encoding="utf-8")
            fonts = work / "fonts"
            fonts.mkdir()
            shutil.copy(ctx.settings.root / "data" / "fonts" / "Inter.ttf", fonts / "Inter.ttf")
            shutil.copy(work / "en.wav", work / "audio_en.wav")
            final_tmp = work / "final.mp4"
            enc = render.final(video, work / "audio_en.wav",
                               work / "captions_en.ass" if cfg["burn_captions"] else None, fonts, seconds, final_tmp)
            render.to_m4a(work / "hi.wav", work / "audio_hi.m4a")
            checks = self._checks(final_tmp, work / "audio_hi.m4a", seconds, audio)
            for f in ("final.mp4", "audio_hi.m4a"):
                (work / f).replace(out_dir / f)
        (out_dir / "captions_en.srt").write_text(cap.srt(audio["cues"]["en"]), encoding="utf-8")
        (out_dir / "captions_hi.srt").write_text(cap.srt(audio["cues"]["hi"]), encoding="utf-8")
        chapters = []
        starts = {sc["id"]: sc["start"] for sc in scenes}
        for c in self._script.chapters:
            if c.scene_ids and c.scene_ids[0] in starts:
                t = 0.0 if not chapters else starts[c.scene_ids[0]]
                chapters.append({"title": c.title, "start": round(t, 2), "timestamp": mmss(t)})
        result = {
            "duration": round(seconds, 2), "fps": render.FPS, "size": f"{render.W}x{render.H}", "encoder": enc,
            "files": {"video": "render/final.mp4", "captions_en": "render/captions_en.srt",
                      "captions_hi": "render/captions_hi.srt", "audio_hi": "render/audio_hi.m4a"},
            "burned_captions": cfg["burn_captions"],
            "scenes": [{"id": sc["id"], "start": round(sc["start"], 2), "end": round(sc["end"], 2),
                        "picture_stretch": round(sc["factor"], 3)} for sc in scenes],
            "chapters": chapters,
            "chapters_ok_for_youtube": len(chapters) >= 3 and all(
                b["start"] - a["start"] >= 10 for a, b in zip(chapters, chapters[1:] + [{"start": seconds}])),
            "captions": {"en": len(audio["cues"]["en"]), "hi": len(audio["cues"]["hi"])},
            "stretched_hindi": audio["stretched_hindi"], "music": audio["music"], "checks": checks,
        }
        if audio["music"]:
            merge_assets(jd, "music", [{"kind": "music", **audio["music"]}])
        atomic_write(out_dir / "render.json", json.dumps(result, indent=2, ensure_ascii=False))
        return result

    def _checks(self, video: Path, hi: Path, seconds: float, audio: dict) -> dict:
        v, h = render.duration(video), render.duration(hi)
        problems = []
        if abs(v - seconds) > 0.25:
            problems.append(f"video is {v:.2f}s, expected {seconds:.2f}s")
        if abs(h - seconds) > 0.25:
            problems.append(f"Hindi audio is {h:.2f}s but the video is {seconds:.2f}s")
        if not audio["cues"]["en"] or not audio["cues"]["hi"]:
            problems.append("captions are missing")
        if problems:
            raise AgentFailed("editor: the render failed its own checks: " + "; ".join(problems))
        return {"video_seconds": v, "hindi_audio_seconds": h, "lengths_match": True}
