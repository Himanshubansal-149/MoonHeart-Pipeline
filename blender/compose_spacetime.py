"""Finish the spacetime.py frames: glow, the two captions, fade in/out. Silent video (the owner adds a sound on YouTube).

Usage: python blender/compose_spacetime.py <frames_dir> <out.mp4>
"""
import subprocess
import sys
from pathlib import Path

import imageio_ffmpeg
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

sys.path.insert(0, str(Path(__file__).parent))
from compose_snap import bloom  # noqa: E402

W, H, FPS = 1080, 1920, 30
FONT = "C:/Windows/Fonts/ARLRDBD.TTF"              # Arial Rounded MT Bold
EMOJI = "C:/Windows/Fonts/seguiemj.ttf"
YELLOW, WHITE = (255, 222, 40), (255, 255, 255)
CAPS = [(0.35, 7.3, [("THE ", WHITE), ("SUN", YELLOW), (" DOESN'T", WHITE)], [("PULL PLANETS...", WHITE)], None),
        (7.45, 11.7, [("IT WARPS", WHITE)], [("SPACE-TIME!", YELLOW)], "\U0001F60E")]
Y0, SIZE = 250, 86


def line(d, y, parts, size, alpha, emoji=None):
    f = ImageFont.truetype(FONT, size)
    total = sum(d.textlength(s, font=f) for s, _ in parts) + (size * 1.15 if emoji else 0)
    x = (W - total) / 2
    for s, col in parts:
        d.text((x, y), s, font=f, fill=col + (alpha,), stroke_width=7, stroke_fill=(0, 0, 0, alpha))
        x += d.textlength(s, font=f)
    return x


def titles(t):
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    for t0, t1, l1, l2, emo in CAPS:
        a = min(1.0, max(0.0, (t - t0) / 0.25)) * (1 - min(1.0, max(0.0, (t - t1 + 0.25) / 0.25)))
        if a <= 0:
            continue
        pop = 0.86 + 0.14 * min(1.0, (t - t0) / 0.18)
        size = int(SIZE * pop)
        al = int(255 * a)
        line(d, Y0, l1, size, al)
        x = line(d, Y0 + size * 1.12, l2, size, al, emo)
        if emo:
            ef = ImageFont.truetype(EMOJI, 109)
            em = Image.new("RGBA", (160, 160), (0, 0, 0, 0))
            ImageDraw.Draw(em).text((0, 0), emo, font=ef, embedded_color=True)
            em = em.crop(em.getbbox()).resize((int(size * 1.0), int(size * 1.0)), Image.LANCZOS)
            em.putalpha(em.split()[3].point(lambda v: int(v * a)))
            layer.alpha_composite(em, (int(x + size * 0.12), int(Y0 + size * 1.12 + size * 0.05)))
    sh = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    sh.putalpha(layer.split()[3].filter(ImageFilter.GaussianBlur(10)).point(lambda v: int(v * 0.6)))
    sh.alpha_composite(layer)
    return sh


def main(frames, out):
    files = sorted(frames.glob("f*.png"))
    ff = imageio_ffmpeg.get_ffmpeg_exe()
    p = subprocess.Popen([ff, "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
                          "-c:v", "libx264", "-preset", "slow", "-crf", "16", "-pix_fmt", "yuv420p", str(out)],
                         stdin=subprocess.PIPE, stderr=subprocess.DEVNULL)
    n = len(files)
    for i, f in enumerate(files):
        t = i / FPS
        a = np.asarray(Image.open(f).convert("RGB"), np.float32) / 255
        a = bloom(a) * min(1.0, t / 0.35) * min(1.0, (n / FPS - t) / 0.6)
        img = Image.fromarray((np.clip(a, 0, 1) * 255).astype(np.uint8)).convert("RGBA")
        img.alpha_composite(titles(t))
        p.stdin.write(img.convert("RGB").tobytes())
    p.stdin.close()
    p.wait()
    print("wrote", out)


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
