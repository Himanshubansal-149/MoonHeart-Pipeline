"""Finish "This thing spins 716 times a second": the Blender frames (Earth, Jupiter, neutron star, pulsar), then the
black hole and the quasar drawn here from our own light-bending black hole sprites (bh_trace.py), plus captions.
Silent video (the owner adds a sound on YouTube).

Usage: python blender/compose_spinners.py <blender_frames_dir> <bh_sprites_dir> <out.mp4>
"""
import math
import random
import subprocess
import sys
from pathlib import Path

import imageio_ffmpeg
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

sys.path.insert(0, str(Path(__file__).parent))
from compose_snap import bloom  # noqa: E402

W, H, FPS = 1080, 1920, 30
T_BH, T_Q, T_END = 18.65, 21.8, 25.0
FONT = "C:/Windows/Fonts/seguibli.ttf"            # Segoe UI Black Italic
EMOJI = "C:/Windows/Fonts/seguiemj.ttf"
Y, R, WH = (255, 226, 0), (255, 40, 40), (255, 255, 255)
CAPS = [  # start, end, name, [line parts], emoji
    (0.0, 3.0, "SUN", [[("Bro, I spin once every", WH)], [("27 days", R)]], "\U0001F634"),
    (3.0, 6.2, "EARTH", [[("Ayo, I complete one ", WH), ("rotation", R)], [("in 24 hours", WH)]], None),
    (6.2, 9.4, "JUPITER", [[("Hehe boi, I spin in just", WH)], [("10 hours", R)]], "\U0001F92D"),
    (9.4, 12.4, "WHITE DWARF", [[("Cute. I spin every", WH)], [("25 seconds", R)]], "\U0001F60F"),
    (12.4, 15.2, "NEUTRON STAR", [[("I spin ", WH), ("30 times", R)], [("every second", WH)]], None),
    (15.2, T_BH, "PULSAR", [[("No way, I spin ", WH), ("716 times", R)], [("every second", WH)]], None),
    (T_BH, T_Q, "BLACK HOLE", [[("Hahah, I twist ", WH), ("time", R), (" itself", WH)]], "\U0001F480"),
    (T_Q, T_END, "QUASAR", [[("My jets fly at ", WH), ("99%", R)], [("the speed of light", WH)]], "\u2620\ufe0f"),
]


def _emoji(ch, size):
    f = ImageFont.truetype(EMOJI, 109)
    im = Image.new("RGBA", (180, 180), (0, 0, 0, 0))
    ImageDraw.Draw(im).text((10, 10), ch, font=f, embedded_color=True)
    return im.crop(im.getbbox()).resize((size, size), Image.LANCZOS)


def captions(t):
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    for t0, t1, name, lines, emo in CAPS:
        if not (t0 <= t < t1):
            continue
        pop = 0.82 + 0.18 * min(1.0, (t - t0) / 0.12)
        fn = ImageFont.truetype(FONT, int(96 * pop))
        d.text((W / 2, 270), name, font=fn, anchor="ms", fill=Y + (255,), stroke_width=6, stroke_fill=(0, 0, 0, 255))
        fl = ImageFont.truetype(FONT, int(62 * pop))
        y = 350
        for k, parts in enumerate(lines):
            last = k == len(lines) - 1
            total = sum(d.textlength(s, font=fl) for s, _ in parts) + (fl.size * 1.1 if emo and last else 0)
            x = (W - total) / 2
            for s, col in parts:
                d.text((x, y), s, font=fl, anchor="ls", fill=col + (255,), stroke_width=5, stroke_fill=(0, 0, 0, 255))
                x += d.textlength(s, font=fl)
            if emo and last:
                em = _emoji(emo, int(fl.size * 0.95))
                layer.alpha_composite(em, (int(x + fl.size * 0.12), int(y - fl.size * 0.82)))
            y += int(fl.size * 1.18)
    sh = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    sh.putalpha(layer.split()[3].filter(ImageFilter.GaussianBlur(9)).point(lambda v: int(v * 0.55)))
    sh.alpha_composite(layer)
    return sh


# ---------------------------------------------------------------- 2D scenes
rnd = random.Random(9)
STARS = [(rnd.uniform(0, W), rnd.uniform(0, H), rnd.random() ** 6 * 2.2 + 0.5, rnd.uniform(0.35, 1.0)) for _ in range(900)]


def starfield(tint=(1, 1, 1), drift=0.0):
    im = Image.new("RGB", (W, H), (0, 0, 0))
    d = ImageDraw.Draw(im)
    for x, y, r, a in STARS:
        x = (x + drift * r * 6) % W
        c = tuple(int(255 * a * k) for k in tint)
        d.ellipse((x - r, y - r, x + r, y + r), fill=c)
    return np.asarray(im, np.float32) / 255


def haze(seed, c1, c2, blobs=26):
    """Soft coloured gas: many blurred blobs, low resolution then scaled up."""
    r = random.Random(seed)
    w, h = W // 6, H // 6
    im = Image.new("RGB", (w, h), (0, 0, 0))
    d = ImageDraw.Draw(im)
    for _ in range(blobs):
        x, y, s = r.uniform(-20, w + 20), r.uniform(-20, h + 20), r.uniform(15, 70)
        c = c1 if r.random() < 0.6 else c2
        a = r.uniform(0.2, 0.7)
        d.ellipse((x - s, y - s * 0.7, x + s, y + s * 0.7), fill=tuple(int(v * a) for v in c))
    im = im.filter(ImageFilter.GaussianBlur(14)).resize((W, H), Image.BICUBIC)
    return np.asarray(im, np.float32) / 255


BH_BG = None
Q_BG = None


def place(canvas, sprite, cx, cy, width, angle, tint=(1, 1, 1)):
    """Adds the black hole sprite (rgb light, alpha = how much it hides what is behind) onto canvas."""
    s = sprite.resize((int(width), int(width)), Image.LANCZOS).rotate(angle, Image.BICUBIC, expand=False)
    a = np.asarray(s, np.float32) / 255
    x0, y0 = int(cx - width / 2), int(cy - width / 2)
    x1, y1 = max(0, x0), max(0, y0)
    x2, y2 = min(W, x0 + s.width), min(H, y0 + s.height)
    sub = a[y1 - y0:y2 - y0, x1 - x0:x2 - x0]
    rgb = sub[..., :3] * np.array(tint, np.float32)
    al = sub[..., 3:4]
    cut = canvas[y1:y2, x1:x2]
    canvas[y1:y2, x1:x2] = cut * (1 - al) + rgb


def jets(t, cx, cy, angle_deg):
    layer = Image.new("RGB", (W, H), (0, 0, 0))
    d = ImageDraw.Draw(layer)
    a = math.radians(angle_deg)
    dx, dy = math.sin(a), -math.cos(a)
    for sgn in (1, -1):
        for k in range(30):
            u0, u1 = k / 30, (k + 1) / 30
            L = 1300
            fade = (1 - u0) ** 1.3
            p0 = (cx + sgn * dx * (40 + L * u0), cy + sgn * dy * (40 + L * u0))
            p1 = (cx + sgn * dx * (40 + L * u1), cy + sgn * dy * (40 + L * u1))
            flick = 0.85 + 0.15 * math.sin(t * 40 + k * 1.3)
            d.line([p0, p1], fill=(int(235 * fade * flick), int(240 * fade * flick), 255), width=7)
    g = np.asarray(layer, np.float32) / 255
    soft = np.asarray(layer.filter(ImageFilter.GaussianBlur(22)), np.float32) / 255
    return g * 0.9 + soft * 2.2 * np.array([1.0, 0.75, 0.9], np.float32)


def scene_2d(t, sprites):
    global BH_BG, Q_BG
    i = min(len(sprites) - 1, int((t - T_BH) * FPS))
    sp = Image.open(sprites[i])
    if t < T_Q:
        if BH_BG is None:
            BH_BG = starfield((1.0, 0.9, 0.8)) * 0.8 + haze(3, (90, 40, 15), (40, 15, 10)) * 0.55
        u = (t - T_BH) / (T_Q - T_BH)
        c = BH_BG.copy()
        place(c, sp, 520, 1130, 1500 + 160 * u, 22 - 4 * u)
        return c
    if Q_BG is None:
        Q_BG = starfield((1.0, 0.8, 0.8)) * 0.5 + haze(7, (170, 20, 30), (120, 20, 80), 34) * 0.95
    u = (t - T_Q) / (T_END - T_Q)
    c = Q_BG.copy()
    place(c, sp, 520, 1080, 900 + 120 * u, 35, tint=(1.15, 0.72, 0.6))
    c += jets(t, 520, 1080, 35 + 90 - 2)
    return c


def main(frames, sprites_dir, out):
    files = sorted(frames.glob("f*.png"))
    sprites = sorted(sprites_dir.glob("bh*.png"))
    ff = imageio_ffmpeg.get_ffmpeg_exe()
    p = subprocess.Popen([ff, "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
                          "-c:v", "libx264", "-preset", "slow", "-crf", "16", "-pix_fmt", "yuv420p", str(out)],
                         stdin=subprocess.PIPE, stderr=subprocess.DEVNULL)
    n = int(T_END * FPS)
    for i in range(n):
        t = i / FPS
        if t < T_BH and i < len(files):
            a = np.asarray(Image.open(files[i]).convert("RGB"), np.float32) / 255
        else:
            a = scene_2d(t, sprites)
        a = bloom(np.clip(a, 0, 1.5)) * min(1.0, (T_END - t) / 0.4)
        img = Image.fromarray((np.clip(a, 0, 1) * 255).astype(np.uint8)).convert("RGBA")
        img.alpha_composite(captions(t))
        p.stdin.write(img.convert("RGB").tobytes())
        if i % 90 == 0:
            print("composed", i, flush=True)
    p.stdin.close()
    p.wait()
    print("wrote", out)


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]))
