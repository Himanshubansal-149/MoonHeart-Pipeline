"""Audio checks and loudness normalisation (FFmpeg from imageio-ffmpeg, bundled in the venv)."""
from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

import numpy as np
import soundfile as sf

TARGET_LUFS = -14.0
WORDS_PER_SECOND = {"en": 2.5, "hi": 2.3}


class AudioProblem(Exception):
    pass


def ffmpeg() -> str:
    import imageio_ffmpeg
    return imageio_ffmpeg.get_ffmpeg_exe()


def check(audio: np.ndarray, sr: int, text: str, lang: str) -> dict:
    """Fail on empty, clipped or unusually short audio."""
    seconds = len(audio) / sr if sr else 0
    if seconds == 0 or float(np.sqrt(np.mean(np.square(audio)))) < 1e-4:
        raise AudioProblem("empty audio")
    clipped = float(np.mean(np.abs(audio) >= 0.99))
    if clipped > 0.002:
        raise AudioProblem(f"clipped audio ({clipped:.2%} of samples at full scale)")
    expected = max(1.0, len(text.split()) / WORDS_PER_SECOND[lang])
    if seconds < 0.45 * expected:
        raise AudioProblem(f"unusually short audio: {seconds:.1f}s for {len(text.split())} words "
                           f"(expected about {expected:.0f}s)")
    return {"seconds": round(seconds, 2), "peak": round(float(np.max(np.abs(audio))), 3)}


def _loudnorm_stats(path: Path) -> dict:
    r = subprocess.run([ffmpeg(), "-hide_banner", "-nostats", "-i", str(path), "-af",
                        f"loudnorm=I={TARGET_LUFS}:TP=-1.5:LRA=11:print_format=json", "-f", "null", "-"],
                       capture_output=True, text=True, timeout=300,
                       stdin=subprocess.DEVNULL, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    m = re.findall(r"\{[^{}]*\"input_i\"[^{}]*\}", r.stderr, re.S)
    if not m:
        raise AudioProblem("could not measure loudness: " + r.stderr[-300:])
    return json.loads(m[-1])


def normalise(raw: Path, out: Path, sr_out: int = 48000) -> float:
    """Two-pass EBU R128 loudness normalisation to about -14 LUFS. Returns the result's loudness."""
    st = _loudnorm_stats(raw)
    af = (f"loudnorm=I={TARGET_LUFS}:TP=-1.5:LRA=11:measured_I={st['input_i']}:measured_TP={st['input_tp']}:"
          f"measured_LRA={st['input_lra']}:measured_thresh={st['input_thresh']}:offset={st['target_offset']}:linear=true")
    r = subprocess.run([ffmpeg(), "-hide_banner", "-nostats", "-y", "-i", str(raw), "-af", af, "-ar", str(sr_out),
                        "-ac", "1", "-c:a", "pcm_s16le", str(out)], capture_output=True, text=True, timeout=300,
                       stdin=subprocess.DEVNULL, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if r.returncode != 0 or not out.exists():
        raise AudioProblem("loudness normalisation failed: " + r.stderr[-300:])
    return float(_loudnorm_stats(out)["input_i"])


def write_wav(path: Path, audio: np.ndarray, sr: int) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    sf.write(str(path), audio, sr, subtype="PCM_16")


def duration(path: Path) -> float:
    info = sf.info(str(path))
    return round(info.frames / info.samplerate, 2)
