"""Check track: the whole long-video narration in a local Kokoro voice (free, offline, no daily limit), so the owner
can listen through the full script and spot mistakes or lines to change. Final voice stays Gemini Puck.

Writes D:/ytp-media/work/longvid/voice_kokoro/sec_NN.wav, narration.wav and D:/ytp-media/preview/narration_kokoro_check.mp3
plus index.txt (where each section starts).
"""
import importlib.util
import subprocess
import sys
import wave
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from ytp.media import tts  # noqa: E402

spec = importlib.util.spec_from_file_location("lv", Path(__file__).parent / "longvid_voice.py")
lv = importlib.util.module_from_spec(spec)
spec.loader.exec_module(lv)

VOICE = sys.argv[1] if len(sys.argv) > 1 else "am_michael"
OUT = Path("D:/ytp-media/work/longvid/voice_kokoro")
OUT.mkdir(parents=True, exist_ok=True)
FF = str(ROOT / ".venv/Lib/site-packages/imageio_ffmpeg/binaries/ffmpeg-win-x86_64-v9.0.2.exe")
table = tts.pronunciation(ROOT)
secs = lv.sections()
parts, idx, t = [], [], 0.0
for i, s in enumerate(secs):
    p = OUT / f"sec_{i:02d}.wav"
    if not p.exists():
        chunks = []
        for ln in s["lines"]:
            a, sr = tts.synth(ROOT, tts.speakable(ln, "en", table), VOICE, "en")
            chunks += [a, np.zeros(int(sr * 0.35), np.float32)]
        a = np.concatenate(chunks)
        w = wave.open(str(p), "wb")
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(tts.SR)
        w.writeframes((np.clip(a, -1, 1) * 32767).astype(np.int16).tobytes()); w.close()
    w = wave.open(str(p)); a = np.frombuffer(w.readframes(w.getnframes()), np.int16); w.close()
    idx.append(f"{int(t // 60)}:{int(t % 60):02d}  {s['title']}")
    t += len(a) / tts.SR + lv.GAP
    parts += [a, np.zeros(int(tts.SR * lv.GAP), np.int16)]
    print(idx[-1], flush=True)
w = wave.open(str(OUT / "narration.wav"), "wb")
w.setnchannels(1); w.setsampwidth(2); w.setframerate(tts.SR); w.writeframes(np.concatenate(parts).tobytes()); w.close()
(OUT / "index.txt").write_text("\n".join(idx) + "\n", encoding="utf-8")
subprocess.run([FF, "-y", "-loglevel", "error", "-i", str(OUT / "narration.wav"), "-c:a", "libmp3lame", "-b:a", "160k",
                "D:/ytp-media/preview/narration_kokoro_check.mp3"], check=True)
print(f"DONE {len(secs)} sections, {t / 60:.1f} min", flush=True)
