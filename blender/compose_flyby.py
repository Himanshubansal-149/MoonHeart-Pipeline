"""Finish the black hole fly-by Short: glow, meme-style speaker headers with emoji, labels, a fun counter, H.264.

Reads the frames and labels.json written by blender/blackhole_flyby.py.
Run with the project venv:  .venv/Scripts/python blender/compose_flyby.py <frames_dir> <out.mp4> [--no-words]
--no-words leaves out the speaker headers (labels, counter and the footnote stay).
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
BAHN = "C:/Windows/Fonts/bahnschrift.ttf"
EMOJI = "C:/Windows/Fonts/seguiemj.ttf"
MONO, MONO_B = "C:/Windows/Fonts/consola.ttf", "C:/Windows/Fonts/consolab.ttf"
SPEAK = "\U0001F5E3"                         # the speaking head, drawn in blue like the references


def bahn(size, style):
    f = ImageFont.truetype(BAHN, size)
    f.set_variation_by_name(style)
    return f


f_who = bahn(100, "Bold Condensed")
f_line = bahn(58, "Bold SemiCondensed")
f_label = bahn(30, "SemiBold SemiCondensed")
f_note = bahn(22, "SemiCondensed")
f_emo_big, f_emo = ImageFont.truetype(EMOJI, 84), ImageFont.truetype(EMOJI, 52)
f_mono, f_mono_b = ImageFont.truetype(MONO, 23), ImageFont.truetype(MONO_B, 23)

# start, end, speaker, line (our own words, timed to the animation)
HEADERS = [
    (0.0, 4.0, "EARTH", "Just a calm day in space \U0001F60C"),
    (4.0, 8.0, "BLACK HOLE", "Mind if I pass by? \U0001F608"),
    (8.0, 11.6, "EARTH", "Why is it getting so close? \U0001F633"),
    (11.6, 15.1, "MOON", "HELP! I'm being pulled away! \U0001F631"),
    (15.1, 19.0, "EARTH", "I feel stretched... and HOT \U0001F975"),
    (19.0, 24.0, "BLACK HOLE", "Bye bye, see you never \U0001F44B"),
]
LABELS = {"earth": "Earth", "moon": "Moon", "hole": "Black hole"}
NOTE = "Illustration \u00b7 not to scale"


def is_emoji(ch):
    return ord(ch) >= 0x1F000 or 0x2600 <= ord(ch) <= 0x27BF


def runs(text):
    out = []
    for ch in text:
        if ch == "\uFE0F":
            continue
        e = is_emoji(ch)
        if out and out[-1][1] == e:
            out[-1] = (out[-1][0] + ch, e)
        else:
            out.append((ch, e))
    return out


def width(d, text, font, emo):
    return sum(d.textlength(t, font=emo if e else font) for t, e in runs(text))


def draw_mixed(d, x, y, text, font, emo, fill, stroke=0, emo_dy=0):
    for t, e in runs(text):
        if e:
            for ch in t:
                if ch == SPEAK:
                    d.text((x, y + emo_dy), ch, font=emo, fill=(40, 120, 235, fill[3]))
                else:
                    d.text((x, y + emo_dy), ch, font=emo, embedded_color=True)
                x += d.textlength(ch, font=emo)
        else:
            d.text((x, y), t, font=font, fill=fill, stroke_width=stroke, stroke_fill=(0, 0, 0, fill[3]))
            x += d.textlength(t, font=font)


def _shade():
    s = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(s)
    for y in range(300, 520):                               # a soft dark band behind the speaker's line
        a = 150 * min(1.0, (y - 300) / 30) * min(1.0, (520 - y) / 120)
        d.line([(0, y), (W, y)], fill=(0, 0, 0, int(a)))
    return s


SHADE = _shade()


def header(layer, t):
    layer.alpha_composite(SHADE)
    for start, end, who, line in HEADERS:
        if not start <= t < end:
            continue
        pop = min(1.0, (t - start) / 0.12)                   # the box pops in for each new speaker
        box = Image.new("RGBA", (W, 400), (0, 0, 0, 0))
        d = ImageDraw.Draw(box)
        d.rectangle((0, 20, W, 176), fill=(255, 255, 255, 250))
        title = f"{who}: {SPEAK}"
        tw = width(d, title, f_who, f_emo_big)
        draw_mixed(d, (W - tw) / 2, 34, title, f_who, f_emo_big, (10, 10, 10, 255), emo_dy=10)
        lw = width(d, line, f_line, f_emo)
        draw_mixed(d, (W - lw) / 2, 196, line, f_line, f_emo, (255, 255, 255, 255), stroke=4, emo_dy=6)
        if pop < 1:
            s = 0.9 + 0.1 * pop
            box = box.resize((int(W * s), int(400 * s)))
            tmp = Image.new("RGBA", (W, 400), (0, 0, 0, 0))
            tmp.alpha_composite(box, ((W - box.width) // 2, (400 - box.height) // 2))
            box = tmp
        layer.alpha_composite(box, (0, 130))


def labels(layer, items):
    d = ImageDraw.Draw(layer)
    placed = []
    for key, x, y in items:
        name = LABELS.get(key)
        if not name or not (40 < x < W - 40 and 560 < y < H - 230):
            continue
        gap = 40
        tw = d.textlength(name, font=f_label)
        tx, ty = x + gap, y - 18
        if tx + tw > W - 24:
            tx = x - gap - tw
        bx = (tx - 4, ty - 2, tx + tw + 4, ty + 36)
        if any(bx[0] < b[2] and b[0] < bx[2] and bx[1] < b[3] and b[1] < bx[3] for b in placed):
            continue
        placed.append(bx)
        d.text((tx, ty), name, font=f_label, fill=(255, 255, 255, 235), stroke_width=3, stroke_fill=(0, 0, 0, 220))


def counter(layer, info):
    d = ImageDraw.Draw(layer)
    moon = "in orbit" if info["moon"] and info["stretch"] < 0.05 else ("pulled away!" if info["moon"] else "swallowed")
    rows = [("Earth stretched: ", f"+{info['stretch'] * 55:.0f}%"), ("Moon: ", moon)]
    x, y = 36, H - 170
    wdt = max(d.textlength(a + b, font=f_mono) for a, b in rows) + 36
    d.rounded_rectangle((x, y, x + wdt, y + 84), 10, fill=(0, 0, 0, 150), outline=(255, 255, 255, 70), width=2)
    for i, (a, b) in enumerate(rows):
        d.text((x + 18, y + 14 + i * 30), a, font=f_mono, fill=(200, 205, 215, 255))
        d.text((x + 18 + d.textlength(a, font=f_mono), y + 14 + i * 30), b, font=f_mono_b, fill=(255, 255, 255, 255))
    d.text(((W - d.textlength(NOTE, font=f_note)) / 2, H - 60), NOTE, font=f_note, fill=(200, 200, 210, 170))


def frame(frames, f, info, words):
    img = glow(Image.open(frames / f"f{f:04d}.png").convert("RGB"))
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    labels(ov, info["labels"])
    counter(ov, info)
    if words:
        header(ov, (f - 1) / FPS)
    out = img.convert("RGBA")
    out.alpha_composite(ov)
    return out.convert("RGB")


def main(frames, out, words):
    data = json.loads((frames / "labels.json").read_text())
    n = max(int(k) for k in data)
    ff = subprocess.Popen([imageio_ffmpeg.get_ffmpeg_exe(), "-y", "-loglevel", "error", "-f", "rawvideo",
                           "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
                           "-c:v", "libx264", "-preset", "slow", "-crf", "17", "-pix_fmt", "yuv420p",
                           "-movflags", "+faststart", str(out)], stdin=subprocess.PIPE)
    for f in range(1, n + 1):
        ff.stdin.write(frame(frames, f, data[str(f)], words).tobytes())
    ff.stdin.close()
    if ff.wait():
        sys.exit("ffmpeg failed")


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]), "--no-words" not in sys.argv)
