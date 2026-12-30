"""Background music for the long video: one free Incompetech track per story part, crossfaded, dipped under the voice.

Music: Kevin MacLeod (incompetech.com), CC BY 4.0. The credit lines go in the video description (music_credits.txt).
Writes D:/ytp-media/preview/longvid_check_v2_andrew_music.mp4 (+ the mixed audio as mp3).
"""
import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FF = str(ROOT / ".venv/Lib/site-packages/imageio_ffmpeg/binaries/ffmpeg-win-x86_64-v9.0.2.exe")
MD = Path("D:/ytp-media/work/longvid/music_dl")
VOICE = "D:/ytp-media/preview/longvid_narration_v2_andrew.mp3"
VIDEO = "D:/ytp-media/preview/longvid_silent_v1.mp4"
OUT = "D:/ytp-media/preview/longvid_check_v2_andrew_music"
END = 1862.2
XF = 3.0                      # crossfade seconds between parts

# (start second, track, offset into the track, part)
PLAN = [
    (0,    "Floating Cities",             0, "welcome and intro: a floating world appears"),
    (102,  "Glitter Blast",               0, "don't skip, see for yourself: playful"),
    (196,  "Morning",                     0, "the town wakes up: sunrise"),
    (315,  "Adventures in Adventureland", 0, "meet the agents, Max, Sid, Penny"),
    (530,  "Teddy Bear Waltz",            0, "Bruno, Remy, Nova"),
    (678,  "Fretless",                    0, "Finn to Percy"),
    (973,  "Daily Beetle",                0, "Ana, the long-video crew"),
    (1060, "Canon In D Interstellar Mix", 0, "working together, Otto, day in the life"),
    (1330, "Screen Saver",                0, "the dashboard: tech"),
    (1474, "Magistar",                    0, "Blaze at work: creation"),
    (1595, "Stay the Course",             0, "when things go wrong: the one tense moment"),
    (1705, "Immersed",                    0, "rules and lanterns: calm, emotional"),
    (1803, "Floating Cities",             0, "your turn and goodbye: back to the opening theme"),
]
MUSIC_LUFS = -27              # music level in the gaps; the voice is at -16
DUCK = "threshold=0.02:ratio=6:attack=40:release=600"   # dips the music a further ~6-8 dB while Andrew speaks


def main():
    args, parts = [FF, "-y", "-loglevel", "error"], []
    for i, (t0, name, off, _) in enumerate(PLAN):
        t1 = PLAN[i + 1][0] if i + 1 < len(PLAN) else END
        dur = t1 - t0 + (XF if i + 1 < len(PLAN) else 0)
        args += ["-ss", str(off), "-t", f"{dur:.2f}", "-i", str(MD / f"{name}.mp3")]
        fade_out = f",afade=t=out:st={dur - XF:.2f}:d={XF}" if i + 1 < len(PLAN) else f",afade=t=out:st={dur - 4:.2f}:d=4"
        parts.append(f"[{i}:a]aformat=sample_rates=44100:channel_layouts=stereo,loudnorm=I={MUSIC_LUFS}:TP=-3,"
                     f"afade=t=in:d={XF if i else 1.5}{fade_out},adelay={int(t0 * 1000)}|{int(t0 * 1000)}[m{i}]")
    n = len(PLAN)
    args += ["-i", VOICE]
    fc = ";".join(parts)
    fc += ";" + "".join(f"[m{i}]" for i in range(n)) + f"amix=inputs={n}:normalize=0:duration=longest[mus]"
    fc += f";[{n}:a]aresample=44100,pan=stereo|c0=c0|c1=c0,asplit=2[v1][v2]"   # keep the voice at full level (plain upmix would drop it 3 dB)
    fc += f";[mus][v1]sidechaincompress={DUCK}[duck]"
    fc += f";[v2][duck]amix=inputs=2:normalize=0:duration=first,atrim=0:{END},alimiter=limit=0.95[out]"
    subprocess.run(args + ["-filter_complex", fc, "-map", "[out]", "-ar", "44100", "-b:a", "192k", OUT + ".mp3"], check=True)
    subprocess.run([FF, "-y", "-loglevel", "error", "-i", VIDEO, "-i", OUT + ".mp3", "-map", "0:v:0", "-map", "1:a:0",
                    "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", OUT + ".mp4"], check=True)
    pieces = {p["title"]: p for p in json.load(open(MD / "pieces.json", encoding="utf-8"))}
    credits = sorted({p[1] for p in PLAN})
    (MD / "music_credits.txt").write_text("\n\n".join(pieces[c]["credit"].strip() for c in credits) + "\n", encoding="utf-8")
    print("DONE", OUT + ".mp4")


if __name__ == "__main__":
    main()
