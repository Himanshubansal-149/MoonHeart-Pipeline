"""Record the narration of the long video (Gemini Puck, free tier), one section of script.md per request.

Each section (## PART or ### agent) becomes voice/sec_NN.wav. Sections already recorded are skipped, so when the
free allowance runs out the script stops cleanly and the next run carries on where it stopped. No Microsoft
fallback here: the whole video keeps one voice.

    .venv/Scripts/python blender/longvid_voice.py [--dry]
Writes D:/ytp-media/work/longvid/voice/: sec_NN.wav, sections.json (title, lines, seconds), narration.wav.
"""
from __future__ import annotations

import json
import re
import sys
import time
import wave
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from ytp.config import load_settings  # noqa: E402
from ytp.media import gemini_voice as gv  # noqa: E402
from ytp.media.audio import write_wav  # noqa: E402

LV = Path("D:/ytp-media/work/longvid")
OUT = LV / "voice"
VOICE = "Puck"
PERSONA = ("a warm, friendly YouTube creator proudly showing viewers the AI agents team he built: conversational, "
           "genuinely excited, smiling while talking, clear and easy to follow, never flat, never rushed")
GAP = 0.8                       # silence between sections in narration.wav


def sections(path=None) -> list[dict]:
    out, cur = [], None
    for raw in Path(path or LV / "script.md").read_text(encoding="utf-8").splitlines():
        ln = raw.strip()
        if ln.startswith("## PART") or ln.startswith("### "):
            cur = {"title": ln.lstrip("#").strip(), "lines": []}
            out.append(cur)
            continue
        if ln.startswith("## "):
            cur = None                       # the name table and other notes are not spoken
            continue
        if cur is None or not ln or ln.startswith(("[", "|", "-", "#")):
            continue
        ln = re.sub(r"\[[^\]]*\]", "", ln).strip()
        if ln:
            cur["lines"].append(ln)
    return [s for s in out if s["lines"]]


def delivery(text: str) -> dict:
    t = text.lower()
    emo = "warmth"
    if any(w in t for w in ("welcome", "my favourite", "here they are", "look at", "proof", "there it is")):
        emo = "excitement"
    elif any(w in t for w in ("never", "rule", "strict", "approval", "safe")):
        emo = "calm"
    elif "?" in text:
        emo = "curiosity"
    elif any(w in t for w in ("thanks for watching", "i really mean")):
        emo = "joy"
    return {"text": text, "emotion": emo, "pace": "medium", "pause_after_s": 0.5}


def read_wav(p: Path) -> np.ndarray:
    w = wave.open(str(p))
    return np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    secs = sections()
    words = sum(len(" ".join(s["lines"]).split()) for s in secs)
    print(f"{len(secs)} sections, {words} words", flush=True)
    if "--dry" in sys.argv:
        for i, s in enumerate(secs):
            print(i, s["title"], len(s["lines"]), "lines")
        return
    key = load_settings(ROOT).gemini_api_key
    for i, s in enumerate(secs):
        p = OUT / f"sec_{i:02d}.wav"
        if p.exists():
            continue
        for attempt in range(3):
            try:
                audio = gv.speak([delivery(x) for x in s["lines"]], VOICE, key, persona=PERSONA, timeout=300)
                break
            except gv.VoiceLimit as e:
                print(f"VOICE LIMIT at section {i} ({s['title']}): {e}. Run again later to continue.", flush=True)
                return
            except gv.VoiceError as e:
                print(f"section {i} try {attempt + 1}: {e}", flush=True)
                time.sleep(20)
        else:
            print(f"section {i} FAILED", flush=True)
            return
        write_wav(p, audio, gv.SR)
        print(f"sec {i:02d} {s['title']}: {len(audio) / gv.SR:.1f}s", flush=True)
        time.sleep(8)                         # stay under the per-minute free limit
    # all recorded: lengths + one joined narration track
    meta, parts, t = [], [], 0.0
    gap = np.zeros(int(GAP * gv.SR), np.float32)
    for i, s in enumerate(secs):
        a = read_wav(OUT / f"sec_{i:02d}.wav")
        meta.append({"i": i, "title": s["title"], "start": round(t, 2), "sec": round(len(a) / gv.SR, 2), "lines": s["lines"]})
        parts += [a, gap]
        t += len(a) / gv.SR + GAP
    write_wav(OUT / "narration.wav", np.concatenate(parts), gv.SR)
    (OUT / "sections.json").write_text(json.dumps(meta, indent=1), encoding="utf-8")
    print(f"NARRATION DONE {t / 60:.1f} min", flush=True)


if __name__ == "__main__":
    main()
