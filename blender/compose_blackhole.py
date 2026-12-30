"""Finish the black hole Short: glow, headlines (one key word in orange), labels, the live counter, H.264.

Reads the frames and labels.json written by blender/blackhole_scene.py.
Run with the project venv:  .venv/Scripts/python blender/compose_blackhole.py <frames_dir> <out.mp4> [--no-words]
--no-words leaves out the headlines (the labels, counter and footnote stay).
"""
import json
import subprocess
import sys
from pathlib import Path

import imageio_ffmpeg
from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, str(Path(__file__).parent))
from compose import glow  # noqa: E402

FPS, W, H = 30, 1080, 1920
AU_PER_UNIT = 30.0 / 11.3            # the scene puts Neptune (30 AU) at 11.3 units
ORANGE, WHITE = (255, 168, 40), (255, 255, 255)
BAHN = "C:/Windows/Fonts/bahnschrift.ttf"
MONO, MONO_B = "C:/Windows/Fonts/consola.ttf", "C:/Windows/Fonts/consolab.ttf"


def bahn(size, style):
    f = ImageFont.truetype(BAHN, size)
    f.set_variation_by_name(style)
    return f


f_head = bahn(66, "Bold Condensed")
f_label = bahn(30, "SemiBold SemiCondensed")
f_note = bahn(22, "SemiCondensed")
f_mono, f_mono_b = ImageFont.truetype(MONO, 23), ImageFont.truetype(MONO_B, 23)

# start, end, two lines; *word* is drawn in orange. Our own lines, timed to the simulation's events.
HEADLINES = [
    (0.3, 3.7, ["THE SUN *BENDS*", "SPACE ITSELF"]),
    (3.9, 7.3, ["PLANETS JUST *ROLL*", "AROUND THE DIP"]),
    (7.5, 11.2, ["NOW A *BLACK HOLE*", "DRIFTS IN"]),
    (11.4, 15.4, ["ITS PIT IS SO DEEP", "PLANETS *FALL IN*"]),
    (15.6, 19.5, ["AND THE SUN", "IS *NEXT*"]),
    (19.8, 23.9, ["ONE LONELY WORLD", "CIRCLES A *GLOWING RING*"]),
]
LABELS = {"sun": "Sun", "hole": "Black hole", "mercury": "Mercury", "venus": "Venus", "earth": "Earth",
          "mars": "Mars", "jupiter": "Jupiter", "saturn": "Saturn", "uranus": "Uranus", "neptune": "Neptune"}
PLANET_LABELS_UNTIL = 10.5           # after this the planets move too fast to read their names
NOTE = "Illustration \u00b7 not to scale"


def words(line):
    """[(word, colour)] from a line where *several words* are orange."""
    out, orange = [], False
    for w in line.split(" "):
        start, end = w.startswith("*"), w.endswith("*")
        if start:
            orange = True
        out.append((w.strip("*"), ORANGE if orange else WHITE))
        if end:
            orange = False
    return out


def top_shade():
    """A soft dark fade behind the headlines, so they read over the bright grid."""
    shade = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(shade)
    for y in range(420):
        d.line([(0, y), (W, y)], fill=(0, 0, 0, int(175 * (1 - y / 420) ** 1.4)))
    return shade


SHADE = top_shade()


def headline(layer, t):
    d = ImageDraw.Draw(layer)
    for start, end, lines in HEADLINES:
        if not start <= t < end:
            continue
        out = min(1.0, (end - t) / 0.25)
        k, y = 0, 118
        for line in lines:
            ws = words(line)
            space = d.textlength(" ", font=f_head)
            width = sum(d.textlength(w, font=f_head) for w, _ in ws) + space * (len(ws) - 1)
            x = (W - width) / 2
            for w, col in ws:                  # words appear one after another, like the reference
                a = int(255 * out * max(0.0, min(1.0, (t - start - 0.12 * k) / 0.2)))
                d.text((x, y), w, font=f_head, fill=(*col, a), stroke_width=4, stroke_fill=(0, 0, 0, int(a * 0.8)))
                x += d.textlength(w, font=f_head) + space
                k += 1
            y += 78


def draw_labels(layer, items, t):
    d = ImageDraw.Draw(layer)
    placed = []
    for key, x, y in items:
        name = LABELS.get(key)
        if not name or not (40 < x < W - 40 and 330 < y < H - 230):
            continue
        a = 255
        if key not in ("sun", "hole"):
            a = int(255 * max(0.0, min(1.0, (PLANET_LABELS_UNTIL - t) / 0.6)))
        if key == "hole":
            a = int(255 * max(0.0, min(1.0, (t - 7.5) / 0.6)))
        if a < 8:
            continue
        gap = 46 if key in ("sun", "hole") else 22
        width = d.textlength(name, font=f_label)
        tx, ty = x + gap, y - 18
        if tx + width > W - 24:
            tx = x - gap - width
        box = (tx - 4, ty - 2, tx + width + 4, ty + 36)
        if any(box[0] < b[2] and b[0] < box[2] and box[1] < b[3] and b[1] < box[3] for b in placed):
            continue
        placed.append(box)
        d.text((tx, ty), name, font=f_label, fill=(255, 255, 255, a), stroke_width=3,
               stroke_fill=(0, 0, 0, int(a * 0.85)))


def counter(layer, info):
    d = ImageDraw.Draw(layer)
    au = info["hole_au"] * 3.6 * AU_PER_UNIT
    lines = [("Black hole distance: ", f"{au:.0f} AU" if info["sun"] else "Sun swallowed"),
             ("Planets left: ", f"{info['alive']} of 8")]
    x, y = 36, H - 170
    width = max(d.textlength(a + b, font=f_mono) for a, b in lines) + 36
    d.rounded_rectangle((x, y, x + width, y + 84), 10, fill=(0, 0, 0, 150), outline=(255, 255, 255, 70), width=2)
    for i, (a, b) in enumerate(lines):
        d.text((x + 18, y + 14 + i * 30), a, font=f_mono, fill=(200, 205, 215, 255))
        d.text((x + 18 + d.textlength(a, font=f_mono), y + 14 + i * 30), b, font=f_mono_b, fill=(255, 255, 255, 255))
    d.text(((W - d.textlength(NOTE, font=f_note)) / 2, H - 60), NOTE, font=f_note, fill=(200, 200, 210, 170))


def main(frames, out, with_words):
    data = json.loads((frames / "labels.json").read_text())
    n = max(int(k) for k in data)
    ff = subprocess.Popen([imageio_ffmpeg.get_ffmpeg_exe(), "-y", "-loglevel", "error", "-f", "rawvideo",
                           "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
                           "-c:v", "libx264", "-preset", "slow", "-crf", "16", "-pix_fmt", "yuv420p",
                           "-movflags", "+faststart", str(out)], stdin=subprocess.PIPE)
    for f in range(1, n + 1):
        t = (f - 1) / FPS
        info = data[str(f)]
        img = glow(Image.open(frames / f"f{f:04d}.png").convert("RGB"))
        overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        draw_labels(overlay, info["labels"], t)
        counter(overlay, info)
        if with_words:
            overlay.alpha_composite(SHADE)
            headline(overlay, t)
        frame = img.convert("RGBA")
        frame.alpha_composite(overlay)
        ff.stdin.write(frame.convert("RGB").tobytes())
    ff.stdin.close()
    if ff.wait():
        sys.exit("ffmpeg failed")


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]), "--no-words" not in sys.argv)
