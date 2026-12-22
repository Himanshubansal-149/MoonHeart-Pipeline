"""Microsoft Edge neural voices (free, no account) as a narrator.

Edge voices accept only speed, pitch and loudness (no emotion styles), so the Remaker's per-line delivery
(emotion, pace, pause) is turned into those three numbers line by line, with silences between lines.
Each line is a separate request, which also lets the pitch and speed change from line to line.
"""
from __future__ import annotations

import asyncio
import subprocess
import tempfile
from pathlib import Path

import numpy as np

from .audio import ffmpeg

SR = 24_000
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)

# emotion -> (speed %, pitch Hz, loudness %)
EMOTION = {
    "awe": (-10, -3, 0), "wonder": (-6, 1, 0), "curiosity": (-2, 2, 0), "suspense": (-12, -4, -5),
    "tension": (-4, -3, 0), "dread": (-16, -6, -5), "urgency": (8, 1, 5), "calm": (-12, -2, -5),
    "warmth": (-10, -1, 0), "playful": (4, 3, 0), "triumph": (2, 2, 5), "sadness": (-14, -4, -8),
    "shock": (0, 3, 5), "excitement": (10, 5, 6), "joy": (6, 4, 4),
}
PACE = {"slow": -8, "medium": 0, "fast": 8}


def prosody(emotion: str, pace: str, base_rate: int = 0, base_pitch: int = 0) -> dict:
    r, p, v = EMOTION.get(emotion, (0, 0, 0))
    rate = r + PACE.get(pace, 0) + base_rate
    pitch = p + base_pitch
    return {"rate": f"{rate:+d}%", "pitch": f"{pitch:+d}Hz", "volume": f"{v:+d}%"}


async def _save(text: str, voice: str, path: Path, **pros) -> None:
    import edge_tts
    for attempt in range(3):          # the free service sometimes drops a request; try again
        try:
            await edge_tts.Communicate(text, voice, **pros).save(str(path))
            return
        except edge_tts.exceptions.EdgeTTSException:
            if attempt == 2:
                raise
            await asyncio.sleep(2 * (attempt + 1))


def _decode(mp3: Path) -> np.ndarray:
    p = subprocess.run([ffmpeg(), "-v", "error", "-i", str(mp3), "-f", "s16le", "-ac", "1", "-ar", str(SR), "-"],
                       capture_output=True, check=True, creationflags=NO_WINDOW)
    return np.frombuffer(p.stdout, dtype=np.int16).astype(np.float32) / 32768


def speak(lines: list[dict], voice: str, base_rate: int = 0, base_pitch: int = 0) -> tuple[np.ndarray, list[dict]]:
    """lines: [{text, emotion, pace, pause_after_s}] -> (mono float32 audio at SR, timings per line)."""
    out, timings, t = [], [], 0.0
    with tempfile.TemporaryDirectory(prefix="ytp-edge-") as d:
        for i, ln in enumerate(lines):
            f = Path(d) / f"{i}.mp3"
            asyncio.run(_save(ln["text"], voice, f, **prosody(ln.get("emotion", ""), ln.get("pace", "medium"),
                                                             base_rate, base_pitch)))
            a = _decode(f)
            nz = np.flatnonzero(np.abs(a) > 0.01)   # trim the service's own leading/trailing silence
            if nz.size:
                a = a[max(0, nz[0] - int(0.03 * SR)): nz[-1] + int(0.08 * SR)]
            out.append(a)
            timings.append({"text": ln["text"], "start_s": round(t, 2), "end_s": round(t + len(a) / SR, 2)})
            t += len(a) / SR
            gap = float(ln.get("pause_after_s", 0.3))
            out.append(np.zeros(int(gap * SR), dtype=np.float32))
            t += gap
    return np.concatenate(out) if out else np.zeros(0, np.float32), timings


def save_mp3(audio: np.ndarray, path: Path) -> None:
    pcm = (np.clip(audio, -1, 1) * 32767).astype(np.int16).tobytes()
    path.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run([ffmpeg(), "-v", "error", "-y", "-f", "s16le", "-ac", "1", "-ar", str(SR), "-i", "-",
                    "-af", "loudnorm=I=-16:TP=-1.5:LRA=11", "-ar", "44100", "-b:a", "160k", str(path)],
                   input=pcm, check=True, creationflags=NO_WINDOW)
