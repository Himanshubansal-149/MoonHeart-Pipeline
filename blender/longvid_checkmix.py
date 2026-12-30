"""Check preview: the Kokoro voice placed on the silent animation, plus a timed script (every line with the time it is
spoken in the video) for the owner to mark or replace lines.

Each section starts at its planned time from the script heading "(m:ss)" or right after the previous section, whichever
is later. Writes D:/ytp-media/preview/longvid_kokoro_check.mp4 and D:/ytp-media/work/longvid/script_timed.md.
"""
import hashlib
import importlib.util
import re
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

VOICE = sys.argv[3] if len(sys.argv) > 3 else "am_michael"
LD = Path("D:/ytp-media/work/longvid/voice_kokoro/lines")
LD.mkdir(parents=True, exist_ok=True)
FF = str(ROOT / ".venv/Lib/site-packages/imageio_ffmpeg/binaries/ffmpeg-win-x86_64-v9.0.2.exe")
VIDEO = "D:/ytp-media/preview/longvid_silent_v1.mp4"
SR = tts.SR
LGAP, SGAP = 0.35, 0.8
table = tts.pronunciation(ROOT)


SCRIPT = sys.argv[1] if len(sys.argv) > 1 else None
TAG = sys.argv[2] if len(sys.argv) > 2 else ""


def line_audio(i, k, text):
    p = LD / f"sec_{i:02d}_{k:02d}.wav"
    if SCRIPT:
        p = LD / f"h_{hashlib.sha1((VOICE + text).encode()).hexdigest()[:16]}.wav"
    if not p.exists() and VOICE.startswith("en-"):     # Microsoft neural voice, mood from the line
        from ytp.media import edge_voice; import time; time.sleep(1.5)   # be gentle with the free service
        a, _ = edge_voice.speak([{"text": text, "pause_after_s": 0.0}], VOICE)   # natural read, no speed/pitch tweaks
        w = wave.open(str(p), "wb"); w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes((np.clip(a, -1, 1) * 32767).astype(np.int16).tobytes()); w.close()
    if not p.exists():
        a, _ = tts.synth(ROOT, tts.speakable(text, "en", table), VOICE, "en")
        w = wave.open(str(p), "wb"); w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes((np.clip(a, -1, 1) * 32767).astype(np.int16).tobytes()); w.close()
    w = wave.open(str(p)); a = np.frombuffer(w.readframes(w.getnframes()), np.int16); w.close()
    return a


def mmss(t):
    return f"{int(t // 60)}:{int(t % 60):02d}"


VID_S = 55866 / 30
track = np.zeros(int(VID_S * SR) + SR * 60, np.int16)
md = ["# Long video script, timed to the check preview",
      "", f"Times are where each line is spoken in D:/ytp-media/preview/longvid_kokoro_check{TAG}.mp4.",
      "To change a line: write the new words under it as `NEW: ...`, or tell Claude the time and the new words.",
      "Lines in [square brackets] in script.md are directions and are not spoken.", ""]
end = 0.0
for i, s in enumerate(lv.sections(SCRIPT)):
    m = re.search(r"\((\d+):(\d+)\)\s*$", s["title"])
    plan = int(m.group(1)) * 60 + int(m.group(2)) if m else 0.0
    t = max(plan, end + (SGAP if i else 0.0))
    title = re.sub(r"\s*\(\d+:\d+\)\s*$", "", s["title"])
    md += [f"## {mmss(t)}  {title}", ""]
    for k, ln in enumerate(s["lines"]):
        a = line_audio(i, k, ln)
        n0 = int(t * SR)
        track[n0:n0 + len(a)] = a
        md.append(f"- **{mmss(t)}**  {ln}")
        t += len(a) / SR + LGAP
    end = t
    md.append("")
    print(f"{mmss(end)} after {title}", flush=True)
Path(f"D:/ytp-media/work/longvid/script_timed{TAG}.md").write_text("\n".join(md) + "\n", encoding="utf-8")
track = track[: int(max(VID_S, end + 1) * SR)]
wav = Path(f"D:/ytp-media/work/longvid/voice_kokoro/on_video{TAG}.wav")
w = wave.open(str(wav), "wb"); w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR); w.writeframes(track.tobytes()); w.close()
# owner's equaliser (2026-12-30 screenshot), then loudness to YouTube level so the boost never clips
EQ = ",".join(f"equalizer=f={f}:t=o:w=1:g={g}" for f, g in
              ((62, 6), (125, 5), (250, 6), (500, 2.5), (1000, 2), (2000, 2.5), (4000, 6), (8000, 5.5), (16000, 7)))
AF = (EQ + ",loudnorm=I=-16:TP=-1.5:LRA=11") if "eq" in sys.argv[4:] else "anull"
subprocess.run([FF, "-y", "-loglevel", "error", "-i", str(wav), "-af", AF, "-ar", "44100", "-b:a", "192k",
                f"D:/ytp-media/preview/longvid_narration{TAG}.mp3"], check=True)
subprocess.run([FF, "-y", "-loglevel", "error", "-i", VIDEO, "-i", f"D:/ytp-media/preview/longvid_narration{TAG}.mp3",
                "-map", "0:v:0", "-map", "1:a:0", "-c:v", "copy",
                "-c:a", "aac", "-b:a", "192k", f"D:/ytp-media/preview/longvid_check{TAG}.mp4"], check=True)
print(f"DONE voice ends {mmss(end)}, video {mmss(VID_S)}", flush=True)
