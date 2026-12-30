"""Finish the planets_snap.py frames: glow, motion smear on the fast moves, orange speed streaks in the galaxy
shot, and the titles in the reference's style. Writes a silent video (the owner adds music on YouTube).

Usage: python blender/compose_snap.py <frames_dir> <out.mp4>
"""
import random
import subprocess
import sys
from pathlib import Path

import imageio_ffmpeg
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

W, H, FPS = 1080, 1920, 30
FONT = "C:/Windows/Fonts/ARLRDBD.TTF"             # Arial Rounded MT Bold
YELLOW, WHITE = (255, 232, 30), (255, 255, 255)
SMEAR = [(5.0, 5.6), (20.45, 20.9)]                # fast camera moves: blend recent frames
STREAKS = 25.8                                     # galaxy shot: orange streaks fly past
SWITCH = 12.4                                      # "In Reality" from here
LINES = [(0.4, 4.8, ("What most people think our", "Solar System looks like")),
         (18.3, 20.4, ("Earth never comes back", "to the same place")),
         (26.8, 29.9, ("We're all flying", "through the galaxy"))]
LINES_V3 = LINES[:2] + [(26.8, 31.6, ("We're all flying", "through the galaxy")),
                        (32.0, 35.95, ("and the Sun is", "leading the way"))]


def bloom(a: np.ndarray) -> np.ndarray:
    img = Image.fromarray((np.clip(a, 0, 1) * 255).astype(np.uint8))
    small = img.resize((W // 4, H // 4), Image.BILINEAR)
    br = np.clip(np.asarray(small, np.float32) / 255 - 0.5, 0, 1) / 0.5
    b = Image.fromarray((br * 255).astype(np.uint8))
    g1 = np.asarray(b.filter(ImageFilter.GaussianBlur(5)).resize((W, H), Image.BILINEAR), np.float32) / 255
    g2 = np.asarray(b.filter(ImageFilter.GaussianBlur(22)).resize((W, H), Image.BILINEAR), np.float32) / 255
    out = a + g1 * 0.5 + g2 * 0.6
    return 1 - (1 - np.clip(out, 0, 3) / 3) ** 3


def streaks(t: float, rnd_seed: int = 3) -> Image.Image:
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    rnd = random.Random(rnd_seed)
    age = t - STREAKS
    fade = min(1.0, age / 0.6)
    for _ in range(140):
        x0, y0 = rnd.uniform(-200, W + 200), rnd.uniform(-300, H)
        sp = rnd.uniform(500, 1400)
        ln = rnd.uniform(18, 55)
        y = (y0 + sp * age) % (H + 300) - 150
        x = x0 - 0.12 * sp * age % (W + 400)
        a = int(rnd.uniform(90, 220) * fade)
        d.line([(x, y), (x - ln * 0.12, y - ln)], fill=(255, 140, 40, a), width=2)
    return layer.filter(ImageFilter.GaussianBlur(0.8))


def text(d: ImageDraw.ImageDraw, xy, parts, size):
    """parts: [(text, colour)], centred on xy as one line; black outline like the reference."""
    f = ImageFont.truetype(FONT, size)
    total = sum(d.textlength(s, font=f) for s, _ in parts)
    x = xy[0] - total / 2
    for s, col in parts:
        d.text((x, xy[1]), s, font=f, fill=col + (255,), stroke_width=max(3, size // 16), stroke_fill=(0, 0, 0, 255))
        x += d.textlength(s, font=f)


def titles(t: float) -> Image.Image:
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    if t < SWITCH:
        text(d, (W / 2, 232), [('"', WHITE), ("Solar System", YELLOW), (" According", WHITE)], 74)
        text(d, (W / 2, 318), [('To Most People.."', WHITE)], 74)
    for t0, t1, lines in (LINES_V3 if V3 else LINES):
        a = min(1.0, max(0.0, (t - t0) / 0.4)) * (1 - min(1.0, max(0.0, (t - t1 + 0.3) / 0.3)))
        if a > 0:
            f = ImageFont.truetype(FONT, 50)
            for i, line in enumerate(lines):
                w = d.textlength(line, font=f)
                d.text(((W - w) / 2, 1250 + i * 64), line, font=f, fill=(225, 230, 240, int(215 * a)),
                       stroke_width=2, stroke_fill=(0, 0, 0, int(160 * a)))
    if t >= SWITCH:
        pop = min(1.0, (t - SWITCH) / 0.15)
        text(d, (W / 2, 250), [('"In Reality"', YELLOW)], int(84 * (0.8 + 0.2 * pop)))
    sh = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    sh.putalpha(layer.split()[3].filter(ImageFilter.GaussianBlur(9)).point(lambda v: int(v * 0.55)))
    sh.alpha_composite(layer)
    return sh


def main(frames: Path, out: Path) -> None:
    files = sorted(frames.glob("f*.png"))
    ff = imageio_ffmpeg.get_ffmpeg_exe()
    out.parent.mkdir(parents=True, exist_ok=True)
    p = subprocess.Popen([ff, "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
                          "-c:v", "libx264", "-preset", "slow", "-crf", "16", "-pix_fmt", "yuv420p", str(out)],
                         stdin=subprocess.PIPE, stderr=subprocess.DEVNULL)
    recent = []
    for i, f in enumerate(files):
        t = i / FPS
        a = np.asarray(Image.open(f).convert("RGB"), np.float32) / 255
        recent = (recent + [a])[-4:]
        if any(t0 <= t <= t1 for t0, t1 in SMEAR):
            w = np.array([0.15, 0.2, 0.25, 0.4][-len(recent):])
            a = sum(x * k for x, k in zip(recent, w / w.sum()))
        img = Image.fromarray((bloom(a) * 255).astype(np.uint8)).convert("RGBA")
        if t >= STREAKS:
            img.alpha_composite(streaks(t))
        img.alpha_composite(titles(t))
        p.stdin.write(img.convert("RGB").tobytes())
        if i % 60 == 0:
            print("composed", i, flush=True)
    p.stdin.close()
    p.wait()
    print("wrote", out)


V3 = "--v3" in sys.argv                            # the 36 s version: longer ending captions

if __name__ == "__main__":
    a = [x for x in sys.argv[1:] if not x.startswith("--")]
    main(Path(a[0]), Path(a[1]))
