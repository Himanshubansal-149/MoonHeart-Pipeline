"""Voice and music for the black hole Short.

The narrator (an approved Gemini voice, Microsoft as backup) speaks our own lines; each line is placed at the
moment its scene happens. Our own synthesised phonk follows the story: quiet while the black hole drifts in,
the drop when the planets fall, a deep thud when the Sun is swallowed. The music ducks under the voice.

Run from yt-agents with the venv:
    .venv/Scripts/python blender/sound_blackhole.py <picture.mp4> <out_dir> [--voice puck]
Writes to out_dir: voice.wav, music.wav, timing.json, "<name> (voice + tune).mp4", "<name> (voice only).mp4".
The voice take is kept in voice_raw.wav and reused, so re-running costs no free voice requests.
"""
from __future__ import annotations

import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from ytp.config import load_settings  # noqa: E402
from ytp.media import align as al  # noqa: E402
from ytp.media import edge_voice as ev  # noqa: E402
from ytp.media import gemini_voice as gv  # noqa: E402
from ytp.media import flute, phonk  # noqa: E402
from ytp.media.audio import ffmpeg, write_wav  # noqa: E402
from ytp.media.shorts_edit import voice_only  # noqa: E402
from ytp.team.narrator import exhausted, mark_exhausted, split_lines  # noqa: E402

SR = gv.SR
TOTAL = 24.0
PERSONA = ("a bright, happy, super excited space-facts host telling friends the coolest thing ever: big energy, "
           "smiling the whole time, bubbly and fun even on the dramatic lines, never sad, never hushed, never flat")
# slot start, slot end, line, delivery. The slots follow the animation (see compose_blackhole.HEADLINES).
LINES = [
    (0.15, 3.8, "The Sun bends space, like a ball on a sheet.",
     {"emotion": "excitement", "pace": "fast", "emphasis": ["bends"]}),
    (3.9, 7.4, "The planets just roll around the dip.",
     {"emotion": "playful", "pace": "fast", "emphasis": ["roll"]}),
    (7.6, 11.2, "But then... a black hole drifts in.",
     {"emotion": "curiosity", "pace": "medium", "emphasis": ["black hole"]}),
    (11.4, 15.4, "Its pit is so deep, the planets slide right in.",
     {"emotion": "excitement", "pace": "fast", "emphasis": ["deep"]}),
    (15.6, 19.7, "And the Sun? Stretched like taffy, and swallowed whole.",
     {"emotion": "excitement", "pace": "fast", "emphasis": ["swallowed"]}),
    (19.9, 23.8, "Now one lonely world circles a glowing ring.",
     {"emotion": "joy", "pace": "medium", "emphasis": ["glowing"]}),
]
MUSIC = [(0.0, 7.5, "full"), (7.5, 10.6, "quiet"), (10.6, 11.4, "riser"), (11.4, 19.4, "full"),
         (19.4, 20.0, "stop"), (20.0, TOTAL, "filtered")]
FLUTE = [(0.0, 7.5, "calm"), (7.5, 11.4, "tension"), (11.4, 19.4, "moving"), (19.4, 19.9, "boom"),
         (19.9, TOTAL, "ending")]
TUNES = {  # name: (make, music level in dB, how hard it ducks under the voice)
    "phonk": (lambda: phonk.render(TOTAL, MUSIC, bpm=130), phonk.SR, -8, "threshold=0.03:ratio=6"),
    "flute": (lambda: flute.render(TOTAL, FLUTE), flute.SR, -9, "threshold=0.02:ratio=4"),
}
VOICES = {"puck": ("Puck", "en-US-GuyNeural"), "achird": ("Achird", "en-US-GuyNeural"),
          "laomedeia": ("Laomedeia", "en-US-JennyNeural"), "leda": ("Leda", "en-US-EmmaNeural")}


def take(out: Path, voice: str) -> tuple[np.ndarray, str]:
    """One voice take of all the lines (reused if already made)."""
    raw = out / "voice_raw.wav"
    if raw.exists():
        import wave
        w = wave.open(str(raw))
        a = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768
        return a, (out / "voice_raw.txt").read_text(encoding="utf-8")
    lines = [{"text": t, **d, "pause_after_s": 0.5} for _, _, t, d in LINES]
    gname, mname = VOICES[voice]
    key = load_settings(ROOT).gemini_api_key
    now = datetime.now(timezone.utc)
    audio, who = None, ""
    for model in ("gemini-3.8-flash-tts", "gemini-3.8-flash-lite-tts"):
        if not key or exhausted(ROOT, model, now):
            continue
        try:
            audio, who = gv.speak(lines, gname, key, model=model, persona=PERSONA), f"Gemini {gname} ({model})"
            break
        except gv.VoiceLimit:
            mark_exhausted(ROOT, model, now)
        except gv.VoiceError as e:
            print("voice:", e)
    if audio is None:                                   # free Gemini allowance used up: Microsoft backup
        audio, _ = ev.speak(lines, mname)
        who = f"Microsoft {mname} (backup)"
    write_wav(raw, audio, SR)
    (out / "voice_raw.txt").write_text(who, encoding="utf-8")
    return audio, who


def atempo(clip: np.ndarray, factor: float, work: Path) -> np.ndarray:
    """Speed a line up without changing its pitch."""
    src, dst = work / "_in.wav", work / "_out.raw"
    write_wav(src, clip, SR)
    subprocess.run([ffmpeg(), "-v", "error", "-y", "-i", str(src), "-af", f"atempo={factor:.4f}", "-f", "f32le",
                    "-ac", "1", "-ar", str(SR), str(dst)], check=True)
    a = np.fromfile(dst, dtype=np.float32)
    src.unlink()
    dst.unlink()
    return a


def compact(clip: np.ndarray, max_gap: float) -> np.ndarray:
    """Shorten every pause inside a line to at most max_gap seconds (the narrator lingers too long)."""
    hop = int(0.01 * SR)
    n = len(clip) // hop
    quiet = np.abs(clip[: n * hop]).reshape(n, hop).max(axis=1) < 0.02
    keep, i = [], 0
    while i < n:
        j = i
        while j < n and quiet[j] == quiet[i]:
            j += 1
        a, b = i * hop, j * hop
        if quiet[i] and 0 < i and j < n and (j - i) * 0.01 > max_gap:
            half = int(max_gap * SR / 2)                # keep both edges of the pause, drop the middle
            keep += [clip[a:a + half], clip[b - half:b]]
        else:
            keep.append(clip[a:b])
        i = j
    keep.append(clip[n * hop:])
    return np.concatenate(keep)


def place(audio: np.ndarray, out: Path) -> tuple[np.ndarray, list[dict]]:
    texts = [t for _, _, t, _ in LINES]
    total_raw = len(audio) / SR
    try:
        ws, share = al.align(texts, al.hear(ROOT, audio, SR), total_raw)
        spans, how = al.line_spans(ws, len(texts)), f"speech recogniser, heard {share:.0%}"
    except al.AlignError as e:
        spans, how = split_lines(audio, texts)
        how += f" ({e})"
    track = np.zeros(int(TOTAL * SR), dtype=np.float32)
    timing, free_from = [], 0.0
    for (start, end, text, _), (a, b) in zip(LINES, spans):
        clip = audio[int(max(0, a - 0.05) * SR): int(min(total_raw, b + 0.12) * SR)]
        clip = compact(clip, 0.45 if "..." in text else 0.22)
        room = end - start
        if len(clip) / SR > room:                      # still too long for its scene: speed up a little
            clip = atempo(clip, min(1.15, len(clip) / SR / room), out)
        at = max(start, free_from)
        i = int(at * SR)
        if i + len(clip) > len(track):
            sys.exit(f"the line '{text}' would be cut off at the end; shorten it")
        track[i:i + len(clip)] += clip
        free_from = at + len(clip) / SR + 0.1
        timing.append({"text": text, "start_s": round(at, 2), "end_s": round(free_from - 0.1, 2),
                       "slot": [start, end]})
    return track, timing + [{"split": how}]


def main(picture: Path, out: Path, voice: str, tune: str = "phonk") -> None:
    out.mkdir(parents=True, exist_ok=True)
    audio, who = take(out, voice)
    track, timing = place(audio, out)
    write_wav(out / "voice.wav", track, SR)
    make, msr, level, duck = TUNES[tune]
    music = make()
    fade = int(1.5 * msr)
    music[-fade:] *= np.linspace(1, 0, fade)[:, None]
    write_wav(out / "music.wav", music, msr)
    (out / "timing.json").write_text(json.dumps({"voice": who, "lines": timing, "tune": tune,
                                                 "music": FLUTE if tune == "flute" else MUSIC}, indent=1),
                                     encoding="utf-8")
    name = picture.stem.replace(" (headlines)", "").replace(" (no words)", "")
    mixed = out / f"{name} (voice + {tune}).mp4"
    aud = ("[1:a]aresample=48000,pan=stereo|c0=c0|c1=c0,loudnorm=I=-15:TP=-2:LRA=9,asplit=2[v1][vkey];"
           f"[2:a]aresample=48000,highpass=f=30,volume={level}dB[m];"
           f"[m][vkey]sidechaincompress={duck}:attack=15:release=350[mduck];"
           f"[v1][mduck]amix=inputs=2:normalize=0,loudnorm=I=-14:TP=-1.5:LRA=11,atrim=0:{TOTAL}[aout]")
    subprocess.run([ffmpeg(), "-v", "error", "-y", "-i", str(picture), "-i", str(out / "voice.wav"),
                    "-i", str(out / "music.wav"), "-filter_complex", aud, "-map", "0:v", "-map", "[aout]",
                    "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-movflags", "+faststart",
                    "-t", str(TOTAL), str(mixed)], check=True)
    voice_only(picture, out / "voice.wav", out / f"{name} (voice only).mp4", TOTAL)
    print("voice:", who)
    for t in timing:
        print(t)


if __name__ == "__main__":
    args = sys.argv[1:]
    v = args[args.index("--voice") + 1] if "--voice" in args else "puck"
    tn = args[args.index("--tune") + 1] if "--tune" in args else "phonk"
    main(Path(args[0]), Path(args[1]), v, tn)
