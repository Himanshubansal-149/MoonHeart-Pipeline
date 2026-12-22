"""FFmpeg rendering: one clip per shot (still or gentle zoom), joined without re-encoding, then one final
encode that burns in the captions and adds the audio. 1920x1080, 30 fps, H.264 + AAC.

Uses the NVIDIA encoder when the driver supports it, otherwise libx264 on the CPU.
"""
from __future__ import annotations

import re
import subprocess
from pathlib import Path

import numpy as np
import soundfile as sf

from .audio import ffmpeg

FPS = 30
W, H = 1920, 1080
SR = 48000
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
_ENCODER: list[str] | None = None


class RenderError(Exception):
    pass


def run(args: list[str], cwd: Path | None = None, timeout: int = 3600) -> str:
    r = subprocess.run([ffmpeg(), "-hide_banner", "-nostats", "-y", *args], cwd=cwd, capture_output=True, text=True,
                       encoding="utf-8", errors="replace", timeout=timeout, stdin=subprocess.DEVNULL,
                       creationflags=NO_WINDOW)
    if r.returncode != 0:
        raise RenderError(r.stderr.strip()[-600:])
    return r.stderr


def encoder() -> list[str]:
    """Final-encode settings: GPU (NVENC) if it actually works here, else x264."""
    global _ENCODER
    if _ENCODER is None:
        try:
            run(["-f", "lavfi", "-i", "color=c=black:s=256x144:r=30", "-frames:v", "5", "-pix_fmt", "yuv420p",
                 "-c:v", "h264_nvenc", "-f", "null", "-"], timeout=60)
            _ENCODER = ["-c:v", "h264_nvenc", "-preset", "p6", "-rc", "vbr", "-cq", "21", "-b:v", "0"]
        except (RenderError, subprocess.TimeoutExpired, OSError):
            _ENCODER = ["-c:v", "libx264", "-preset", "medium", "-crf", "20"]
    return _ENCODER


def motion_filter(motion: str, frames: int, variant: int) -> str:
    """Gentle, smooth camera moves on stills (2x pre-scale avoids zoompan's pixel jitter)."""
    if motion == "none":
        return f"scale={W}:{H}:flags=lanczos,format=yuv420p"
    n = max(1, frames - 1)
    moves = [
        (f"1+0.10*on/{n}", "iw/2-(iw/zoom/2)", "ih/2-(ih/zoom/2)"),                    # slow push in
        (f"1.10-0.10*on/{n}", "iw/2-(iw/zoom/2)", "ih/2-(ih/zoom/2)"),                 # slow pull out
        ("1.08", f"(iw-iw/zoom)*on/{n}", "ih/2-(ih/zoom/2)"),                          # drift left to right
        (f"1+0.08*on/{n}", "iw/2-(iw/zoom/2)", "(ih/2-(ih/zoom/2))*0.6"),              # push in, upper third
    ]
    z, x, y = moves[variant % len(moves)]
    return (f"scale={W * 2}:{H * 2}:flags=lanczos,zoompan=z='{z}':x='{x}':y='{y}':d={frames}:s={W}x{H}:fps={FPS},"
            f"format=yuv420p")


def shot_clip(image: Path, frames: int, motion: str, variant: int, out: Path) -> None:
    run(["-loop", "1", "-framerate", str(FPS), "-i", str(image), "-vf", motion_filter(motion, frames, variant),
         "-frames:v", str(frames), "-r", str(FPS), "-c:v", "libx264", "-preset", "veryfast", "-crf", "14",
         "-pix_fmt", "yuv420p", "-an", str(out)])


def concat(clips: list[Path], out: Path) -> None:
    lst = out.with_suffix(".txt")
    lst.write_text("".join(f"file '{c.name}'\n" for c in clips), encoding="utf-8")
    run(["-f", "concat", "-safe", "0", "-i", lst.name, "-c", "copy", out.name], cwd=out.parent)


def final(video: Path, audio: Path, ass_file: Path | None, fonts_dir: Path | None, seconds: float, out: Path) -> str:
    """Burn captions, fade in/out, mux the English narration. Paths relative to out's folder (libass and
    Windows drive letters do not mix)."""
    vf = []
    if ass_file is not None:
        vf.append(f"ass={ass_file.name}" + (f":fontsdir={fonts_dir.name}" if fonts_dir else ""))
    vf += ["fade=t=in:st=0:d=0.4", f"fade=t=out:st={max(0.0, seconds - 0.6):.3f}:d=0.6", "format=yuv420p"]
    enc = encoder()
    run(["-i", video.name, "-i", audio.name, "-map", "0:v", "-map", "1:a", "-vf", ",".join(vf), *enc,
         "-r", str(FPS), "-c:a", "aac", "-b:a", "192k", "-ar", str(SR), "-ac", "2", "-af", "afade=t=out:st="
         f"{max(0.0, seconds - 0.6):.3f}:d=0.6", "-t", f"{seconds:.3f}", "-movflags", "+faststart", out.name],
        cwd=out.parent)
    return enc[1]


def to_m4a(wav: Path, out: Path) -> None:
    run(["-i", str(wav), "-c:a", "aac", "-b:a", "192k", "-ar", str(SR), "-ac", "2", str(out)])


def stretch(wav: Path, factor: float, out: Path) -> None:
    """Speed speech up by `factor` (pitch kept)."""
    run(["-i", str(wav), "-af", f"atempo={factor:.4f}", "-ar", str(SR), "-ac", "1", "-c:a", "pcm_s16le", str(out)])


def decode(path: Path) -> np.ndarray:
    a, sr = sf.read(str(path), dtype="float32", always_2d=False)
    if a.ndim > 1:
        a = a.mean(axis=1)
    if sr != SR:
        raise RenderError(f"{path.name}: expected {SR} Hz audio, got {sr}")
    return a


def duration(path: Path) -> float:
    """Container duration from FFmpeg's own header read."""
    r = subprocess.run([ffmpeg(), "-hide_banner", "-i", str(path)], capture_output=True, text=True,
                       encoding="utf-8", errors="replace", stdin=subprocess.DEVNULL, creationflags=NO_WINDOW)
    m = re.search(r"Duration: (\d+):(\d+):(\d+(?:\.\d+)?)", r.stderr)
    if not m:
        raise RenderError(f"cannot read the duration of {path.name}")
    h, mi, s = m.groups()
    return int(h) * 3600 + int(mi) * 60 + float(s)
