"""Save a reference video for study: every frame, time-stamped contact sheets, sound and motion.

Usage (project venv):  .venv/Scripts/python tools/study_reference.py <video file> <name>
Writes D:/ytp-media/references/<name>/: video.mp4, frames_all/f0001.jpg..., sheets/ (2 frames a second, 5 s a sheet),
audio.wav (if the video has sound), analysis.json (motion per frame, loudness per 0.5 s, likely cuts).
Claude cannot watch video; it studies these files instead. Keep the folder: later videos reuse it.
"""
import json
import shutil
import subprocess
import sys
import wave
from pathlib import Path

import imageio_ffmpeg
import numpy as np
from PIL import Image, ImageDraw

ROOT = Path("D:/ytp-media/references")


def main(src: Path, name: str) -> None:
    ff = imageio_ffmpeg.get_ffmpeg_exe()
    out = ROOT / name
    (out / "frames_all").mkdir(parents=True, exist_ok=True)
    (out / "sheets").mkdir(exist_ok=True)
    shutil.copy2(src, out / "video.mp4")
    subprocess.run([ff, "-v", "error", "-y", "-i", str(out / "video.mp4"), "-vf", "fps=30", "-q:v", "3",
                    str(out / "frames_all" / "f%04d.jpg")], check=True)
    frames = sorted((out / "frames_all").glob("f*.jpg"))
    has_audio = subprocess.run([ff, "-v", "error", "-y", "-i", str(out / "video.mp4"), "-vn", "-ac", "1",
                                "-ar", "22050", str(out / "audio.wav")]).returncode == 0
    prev, motion = None, []
    for f in frames:
        a = np.asarray(Image.open(f).convert("L").resize((90, 160)), dtype=np.float32)
        motion.append(0.0 if prev is None else float(np.abs(a - prev).mean()))
        prev = a
    m = np.array(motion)
    cuts = [round(i / 30, 2) for i in range(1, len(m)) if m[i] > max(12, 4 * np.median(m[max(0, i - 15):i + 15]))]
    loud = []
    if has_audio and (out / "audio.wav").exists():
        w = wave.open(str(out / "audio.wav"))
        x = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768
        hop = w.getframerate() // 2
        loud = [round(float(20 * np.log10(np.sqrt(np.mean(x[i:i + hop] ** 2)) + 1e-9)), 1)
                for i in range(0, len(x) - hop, hop)]
    else:
        (out / "audio.wav").unlink(missing_ok=True)
    seconds = len(frames) / 30
    json.dump({"fps": 30, "frames": len(frames), "seconds": round(seconds, 2), "has_audio": bool(loud),
               "likely_cuts_s": cuts, "motion_per_second": [round(float(m[s * 30:(s + 1) * 30].mean()), 2)
                                                            for s in range(int(np.ceil(seconds)))],
               "motion_per_frame": [round(v, 2) for v in motion], "loudness_db_per_half_s": loud},
              open(out / "analysis.json", "w"), indent=1)
    for sh in range(int(np.ceil(seconds / 5))):
        o = Image.new("RGB", (5 * 270, 2 * 500), (30, 30, 30))
        d = ImageDraw.Draw(o)
        for k in range(10):
            t = sh * 5 + k * 0.5
            i = int(t * 30)
            if i >= len(frames):
                break
            o.paste(Image.open(frames[i]).resize((266, 473)), ((k % 5) * 270, (k // 5) * 500))
            d.text(((k % 5) * 270 + 6, (k // 5) * 500 + 476), f"{t:.1f}s", fill=(255, 255, 0))
        o.save(out / "sheets" / f"sheet_{sh * 5:02d}-{sh * 5 + 5:02d}s.jpg", quality=90)
    print(f"{name}: {len(frames)} frames, {seconds:.1f} s, sound: {bool(loud)}, likely cuts: {cuts}")


if __name__ == "__main__":
    main(Path(sys.argv[1]), sys.argv[2])
