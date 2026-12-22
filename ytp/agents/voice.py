"""Narrator (code, no LLM): one normalised WAV per scene, English and Hindi, with Kokoro-82M.

- Voices: the owner picks one per language once, from 20-second samples (dashboard: Agents > Narrator).
- Pronunciation dictionary: data/pronunciation.json (owner-editable), applied before speaking.
- Fails on empty, clipped or unusually short audio; normalises to about -14 LUFS.
- Hindi is kept close to the English scene length (the Hindi track plays over the same pictures):
  a scene more than 10% longer is re-spoken a little faster, at most 1.2x.
- Licence of the voice model is recorded in assets.json.
"""
from __future__ import annotations

import hashlib
import json
import tempfile
from pathlib import Path

from ..db import Job
from ..media import audio, tts
from .base import AgentFailed, Ctx, atomic_write
from .localise import StepAgent, load_script

MAX_HI_SPEED = 1.2


def choice_file(root: Path) -> Path:
    return root / "data" / "voice_choice.json"


def chosen(root: Path) -> dict:
    try:
        return json.loads(choice_file(root).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def choose(root: Path, lang: str, voice: str) -> dict:
    if voice not in tts.CANDIDATES.get(lang, []):
        raise ValueError(f"choose one of {tts.CANDIDATES.get(lang)} for {lang}")
    c = chosen(root)
    c[lang] = voice
    choice_file(root).parent.mkdir(parents=True, exist_ok=True)
    choice_file(root).write_text(json.dumps(c, indent=1), encoding="utf-8")
    return c


def sample_dir(root: Path) -> Path:
    return root / "data" / "voice_samples"


def make_samples(root: Path, force: bool = False) -> list[dict]:
    """About 20 seconds per voice, 3 voices per language, made once."""
    out = []
    table = tts.pronunciation(root)
    for lang, voices in tts.CANDIDATES.items():
        for v in voices:
            f = sample_dir(root) / f"{lang}-{v}.wav"
            if force or not f.exists():
                a, sr = tts.synth(root, tts.speakable(tts.SAMPLE_TEXT[lang], lang, table), v, lang)
                with tempfile.TemporaryDirectory() as t:
                    raw = Path(t) / "raw.wav"
                    audio.write_wav(raw, a, sr)
                    f.parent.mkdir(parents=True, exist_ok=True)
                    audio.normalise(raw, f)
            out.append({"lang": lang, "voice": v, "label": tts.VOICE_LABEL.get(v, v), "file": f.name})
    return out


def merge_assets(job_dir: Path, section: str, entries: list[dict]) -> None:
    p = job_dir / "assets.json"
    try:
        d = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        d = {}
    d[section] = entries
    atomic_write(p, json.dumps(d, indent=2, ensure_ascii=False))


class VoiceAgent(StepAgent):
    name = "voice"
    output_file = "voice.json"

    def blockers(self, job: Job, ctx: Ctx) -> list[str]:
        root = ctx.settings.root
        if tts.ENGINE is None and not tts.ready(root):
            return ["the voice model is not downloaded yet: python -m ytp voice setup"]
        missing = [l for l in ("en", "hi") if l not in chosen(root)]
        if missing:
            return ["choose the narrator voice" + ("s" if len(missing) > 1 else "") + " on the dashboard "
                    "(Agents → Narrator) after listening to the samples"]
        return []

    def _speak(self, root: Path, text: str, voice: str, lang: str, out: Path, speed: float) -> dict:
        a, sr = tts.synth(root, text, voice, lang, speed)
        try:
            meta = audio.check(a, sr, text, lang)
        except audio.AudioProblem as e:
            raise AgentFailed(f"narrator: {lang} {out.stem}: {e}") from e
        with tempfile.TemporaryDirectory() as t:
            raw = Path(t) / "raw.wav"
            audio.write_wav(raw, a, sr)
            lufs = audio.normalise(raw, out)
        return {**meta, "seconds": audio.duration(out), "lufs": round(lufs, 1), "speed": speed}

    def run(self, job: Job, ctx: Ctx) -> Job:
        root, jd = ctx.settings.root, ctx.settings.job_dir(job.id)
        run_id = ctx.db.start_run(job.id, self.name)
        try:
            voices = chosen(root)
            table = tts.pronunciation(root)
            sc = load_script(ctx, job)
            hi = {s["id"]: s["narration_hi"] for s in
                  json.loads((jd / "script_hi.json").read_text(encoding="utf-8"))["scenes"]}
            progress_f = jd / "audio" / "progress.json"
            try:
                progress = json.loads(progress_f.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                progress = {}
            rows = []
            for s in sc.scenes:
                row = {"id": s.id}
                for lang, text in (("en", s.narration), ("hi", hi[s.id])):
                    spoken = tts.speakable(text, lang, table)
                    key = hashlib.sha1(f"{voices[lang]}|{spoken}".encode()).hexdigest()[:16]
                    out = jd / "audio" / lang / f"{s.id}.wav"
                    done = progress.get(f"{lang}/{s.id}")
                    if done and done.get("key") == key and out.exists():
                        row[lang] = done
                        continue
                    out.parent.mkdir(parents=True, exist_ok=True)
                    meta = self._speak(root, spoken, voices[lang], lang, out, 1.0)
                    if lang == "hi" and meta["seconds"] > row["en"]["seconds"] * 1.10:
                        speed = round(min(MAX_HI_SPEED, meta["seconds"] / row["en"]["seconds"] * 1.02), 2)
                        meta = self._speak(root, spoken, voices[lang], lang, out, speed)
                    row[lang] = {"file": f"audio/{lang}/{s.id}.wav", "key": key, **meta}
                    progress[f"{lang}/{s.id}"] = row[lang]
                    atomic_write(progress_f, json.dumps(progress, indent=1))
                rows.append(row)
            total = {l: round(sum(r[l]["seconds"] for r in rows), 1) for l in ("en", "hi")}
            result = {"voices": voices, "target_lufs": audio.TARGET_LUFS, "scenes": rows, "total_seconds": total,
                      "hindi_longer_than_english": [r["id"] for r in rows
                                                    if r["hi"]["seconds"] > r["en"]["seconds"] * 1.10]}
            merge_assets(jd, "voice", [{"kind": "narration", "lang": l, "voice": voices[l], **tts.LICENCE,
                                        "files": [r[l]["file"] for r in rows]} for l in ("en", "hi")])
            atomic_write(jd / self.output_file, json.dumps(result, indent=2))
        except AgentFailed as e:
            ctx.db.finish_run(run_id, "invalid", 1, str(e))
            raise
        except Exception as e:
            ctx.db.finish_run(run_id, "invalid", 1, str(e))
            raise AgentFailed(f"narrator: {e}") from e
        ctx.db.finish_run(run_id, "ok", 1)
        return ctx.db.get_job(job.id)
