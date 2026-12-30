"""Finish the Sun-and-galaxy Short: glow, object labels, the bubble tint, the live counter, optional captions, H.264.

Reads the frames and labels.json written by blender/sun_galaxy.py.
Run with the project venv:  .venv/Scripts/python blender/compose.py <frames_dir> <out.mp4> [--captions]
"""
import json
import math
import subprocess
import sys
from pathlib import Path

import imageio_ffmpeg
import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

FPS, W, H = 30, 1080, 1920
YEARS_PER_S = 5.0                  # the counter: simulated years per second of video
AU_PER_YEAR = 48.5                 # the Sun's real speed round the galaxy, about 230 km/s
FONT = "C:/Windows/Fonts/seguisb.ttf"
FONT_SMALL = "C:/Windows/Fonts/segoeui.ttf"
MONO, MONO_B = "C:/Windows/Fonts/consola.ttf", "C:/Windows/Fonts/consolab.ttf"

# key: (name, second line, shown when the camera distance is in [lo, hi])
LABELS = {
    "sun": ("Sun", "230 km/s through the Milky Way", 0, 1e9),
    "mercury": ("Mercury", "fastest orbit", 0, 2.5), "venus": ("Venus", "", 0, 2.5),
    "earth": ("Earth", "you are here", 0, 2.5), "mars": ("Mars", "", 0, 2.5),
    "jupiter": ("Jupiter", "gas giant", 0, 2.5), "saturn": ("Saturn", "ringed giant", 0, 2.5),
    "uranus": ("Uranus", "ice giant", 0, 2.5), "neptune": ("Neptune", "farthest planet", 0, 2.5),
    "voyager1": ("Voyager 1", "launched 1977", 0, 1e9), "voyager2": ("Voyager 2", "launched 1977", 0, 1e9),
    "motion": ("Direction of Sun's motion \u2192", None, 0, 3),
    "g_motion": ("Direction of Sun's motion \u2192", None, 3, 1e9),
    "g_hole": ("Sagittarius A*", "supermassive black hole", 12, 1e9),
    "g_bubble": ("Fermi bubble", "gamma rays \u00b7 illustrative scale", 12, 1e9),
}
GAP = {"sun": 26}
# our own lines, timed like the reference's captions (only with --captions)
CAPTIONS = [
    (0.8, 2.4, "Right now, you're moving at"),
    (2.4, 3.9, "828,000 km/h"),
    (3.9, 5.6, "around the centre"),
    (5.6, 7.2, "of the Milky Way."),
    (7.2, 9.6, "The Sun pulls every planet along,"),
    (9.6, 12.2, "each one drawing a spiral."),
    (12.2, 16.6, "Even Voyager rides this corkscrew."),
    (16.6, 19.4, "Above and below the centre,"),
    (19.4, 21.6, "two giant bubbles glow,"),
    (21.6, 23.8, "leftovers of an ancient blast."),
]
# the bubbles, as built in sun_galaxy.py: height, widest radius, tint colour
LOBES = [(27.0, 7.6, (230, 90, 40)), (15.5, 5.8, (215, 50, 80))]

f_name, f_sub = ImageFont.truetype(FONT, 30), ImageFont.truetype(FONT_SMALL, 21)
f_mono, f_mono_b = ImageFont.truetype(MONO, 23), ImageFont.truetype(MONO_B, 23)
f_cap = ImageFont.truetype(FONT, 52)


def glow(img):
    small = img.resize((W // 4, H // 4), Image.BILINEAR)
    a = np.asarray(small).astype(np.float32) / 255
    bright = np.clip((a - 0.5) / 0.5, 0, 1) ** 1.5
    b = Image.fromarray((bright * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(5))
    b2 = b.filter(ImageFilter.GaussianBlur(14))
    halo = Image.eval(ImageChops.add(b, b2).resize((W, H), Image.BILINEAR), lambda v: int(v * 0.6))
    return ImageChops.screen(img, halo)


def lobe_radius(height, radius, z):
    i = z / height
    return max(0.9, radius * math.sin(math.pi * i) ** 0.7 * (0.35 + 0.65 * i ** 0.35))


def bubble_tint(eye):
    """How deep inside a bubble the camera is (0 = outside) and that bubble's colour."""
    x, y, z = eye
    d, best = math.hypot(x, y), (0.0, (0, 0, 0))
    for height, radius, col in LOBES:
        zl = abs(z) - 1.3
        if 0 < zl < height:
            depth = lobe_radius(height, radius, zl) - d
            if depth > 0:
                best = max(best, (min(1.0, depth / 1.5), col))
    return best


def draw_labels(layer, items, dist):
    d = ImageDraw.Draw(layer)
    placed = []
    for key, x, y in items:
        name, sub, lo, hi = LABELS.get(key, (None, None, 0, 0))
        if not name or not lo <= dist < hi or not (30 < x < W - 30 and 60 < y < H - 200):
            continue
        fade = min(1.0, (dist - lo) / max(0.3, lo * 0.3)) if lo else 1.0    # labels fade in and out with zoom
        if hi < 1e8:
            fade = min(fade, (hi - dist) / (hi * 0.3))
        aa = int(255 * max(0.0, min(1.0, fade)))
        if aa < 8:
            continue
        gap = GAP.get(key, 16)
        tx, ty = x + gap, y - 34
        width = max(d.textlength(name, font=f_name if sub is not None else f_sub), d.textlength(sub or "", font=f_sub))
        if tx + width > W - 24:
            tx = x - gap - width
        box = (tx - 6, ty - 4, tx + width + 6, ty + (62 if sub else 40))
        if any(box[0] < b[2] and b[0] < box[2] and box[1] < b[3] and b[1] < box[3] for b in placed):
            continue
        placed.append(box)
        shadow = dict(stroke_width=3, stroke_fill=(0, 0, 0, int(aa * 0.85)))
        if sub is None:
            d.text((tx, ty + 18), name, font=f_sub, fill=(220, 225, 235, int(aa * 0.9)), **shadow)
            continue
        d.ellipse((x - 4, y - 4, x + 4, y + 4), outline=(255, 255, 255, int(aa * 0.8)), width=2)
        d.text((tx, ty), name, font=f_name, fill=(255, 255, 255, aa), **shadow)
        if sub:
            d.text((tx, ty + 36), sub, font=f_sub, fill=(200, 205, 215, int(aa * 0.95)), **shadow)


def counter(layer, t):
    years = YEARS_PER_S * t
    au = years * AU_PER_YEAR
    au_txt = f"{au / 1000:.1f}k AU" if au >= 1000 else f"{au:.0f} AU"
    d = ImageDraw.Draw(layer)
    x, y = 36, H - 150
    lines = [("Elapsed: ", f"{years:.1f} yr"), ("Sun travelled (real speed): ", au_txt)]
    width = max(d.textlength(a + b, font=f_mono) for a, b in lines) + 36
    d.rounded_rectangle((x, y, x + width, y + 84), 10, fill=(0, 0, 0, 150), outline=(255, 255, 255, 70), width=2)
    for i, (a, b) in enumerate(lines):
        d.text((x + 18, y + 14 + i * 30), a, font=f_mono, fill=(200, 205, 215, 255))
        d.text((x + 18 + d.textlength(a, font=f_mono), y + 14 + i * 30), b, font=f_mono_b, fill=(255, 255, 255, 255))


def caption(layer, t):
    for start, end, text in CAPTIONS:
        if start <= t < end:
            a = int(255 * min(1.0, (t - start) / 0.15, (end - t) / 0.15))
            d = ImageDraw.Draw(layer)
            lines, cur = [], ""
            for word in text.split():           # wrap inside 80 px margins
                trial = (cur + " " + word).strip()
                if d.textlength(trial, font=f_cap) > W - 160 and cur:
                    lines.append(cur)
                    cur = word
                else:
                    cur = trial
            lines.append(cur)
            y = int(H * 0.69)
            for line in lines:
                x = (W - d.textlength(line, font=f_cap)) / 2
                d.text((x, y), line, font=f_cap, fill=(255, 255, 255, a), stroke_width=4,
                       stroke_fill=(0, 0, 0, int(a * 0.7)))
                y += 66


def main(frames, out, captions):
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
        depth, col = bubble_tint(info["eye"])
        if depth > 0:                           # inside a bubble: the whole view takes its colour
            img = Image.blend(img, ImageChops.screen(img, Image.new("RGB", (W, H), col)), 0.55 * depth)
        overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        draw_labels(overlay, info["labels"], info["dist"])
        counter(overlay, t)
        if captions:
            caption(overlay, t)
        frame = img.convert("RGBA")
        frame.alpha_composite(overlay)
        ff.stdin.write(frame.convert("RGB").tobytes())
    ff.stdin.close()
    if ff.wait():
        sys.exit("ffmpeg failed")


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]), "--captions" in sys.argv)
