"""Finish the gargantua.py frames: glow (bloom) like the reference, a soft vignette, and the three-line
talking text (yellow name, white line, orange line). Writes the silent picture video.

Usage: python blender/compose_gargantua.py <frames_dir> <out.mp4> [--opening <dir>] [--no-words]
"""
import subprocess
import sys
from pathlib import Path

import imageio_ffmpeg
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

W, H, FPS = 1080, 1920, 30
FONT = "C:/Windows/Fonts/seguibli.ttf"          # Segoe UI Black Italic
YELLOW, WHITE, ORANGE = (255, 226, 40), (255, 255, 255), (255, 120, 30)
# start, end, name, line, last line
WORDS = [(0.2, 5.5, "Black Hole", "I swallow everything", "in my path"),
         (5.5, 10.5, "Earth", "Please don't come closer", "I have a little Moon"),
         (10.5, 15.0, "Black Hole", "Too late", "your Moon is mine now"),
         (15.0, 20.0, "Earth", "I'm melting...", "but I'm still spinning"),
         (20.0, 24.0, "Black Hole", "Lucky little planet", "see you next time")]


def bloom(img: Image.Image) -> Image.Image:
    a = np.asarray(img, dtype=np.float32) / 255
    small = img.resize((W // 4, H // 4), Image.BILINEAR)
    bright = np.asarray(small, dtype=np.float32) / 255
    bright = np.clip(bright - 0.45, 0, 1) / 0.55            # only the bright parts glow
    b = Image.fromarray((bright * 255).astype(np.uint8))
    g1 = np.asarray(b.filter(ImageFilter.GaussianBlur(6)).resize((W, H), Image.BILINEAR), np.float32) / 255
    g2 = np.asarray(b.filter(ImageFilter.GaussianBlur(28)).resize((W, H), Image.BILINEAR), np.float32) / 255
    out = a + g1 * 0.45 + g2 * 0.55 * np.array([1.0, 0.72, 0.45])
    out = 1 - (1 - np.clip(out, 0, 4) / 4) ** 4             # soft roll-off, no hard clipping
    y, x = np.mgrid[0:H, 0:W]
    vig = 1 - 0.35 * (((x - W / 2) / (W * 0.75)) ** 2 + ((y - H / 2) / (H * 0.7)) ** 2)
    return Image.fromarray((np.clip(out * vig[..., None], 0, 1) * 255).astype(np.uint8))


def text_layer(t: float) -> Image.Image | None:
    for t0, t1, name, line, last in WORDS:
        if t0 <= t < t1:
            break
    else:
        return None
    pop = min(1.0, (t - t0) / 0.18)
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    y = 250
    for text, size, col in ((name, int(118 * (0.85 + 0.15 * pop)), YELLOW), (line, 66, WHITE), (last, 62, ORANGE)):
        f = ImageFont.truetype(FONT, size)
        w = d.textlength(text, font=f)
        d.text(((W - w) / 2, y), text, font=f, fill=col + (255,), stroke_width=max(3, size // 20),
               stroke_fill=(0, 0, 0, 230))
        y += int(size * 1.18)
    shadow = layer.split()[3].filter(ImageFilter.GaussianBlur(10))
    sh = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    sh.putalpha(shadow.point(lambda v: int(v * 0.6)))
    sh.alpha_composite(layer)
    return sh


def main(frames: Path, out: Path, words: bool = True, opening: Path | None = None) -> None:
    files = []                                             # the ground-level opening replaces the first frames
    for i in range(1, 24 * FPS + 1):
        name = f"f{i:04d}.png"
        files.append(opening / name if opening and (opening / name).exists() else frames / name)
    ff = imageio_ffmpeg.get_ffmpeg_exe()
    out.parent.mkdir(parents=True, exist_ok=True)
    p = subprocess.Popen([ff, "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
                          "-c:v", "libx264", "-preset", "slow", "-crf", "16", "-pix_fmt", "yuv420p", str(out)],
                         stdin=subprocess.PIPE, stderr=subprocess.DEVNULL)
    for i, f in enumerate(files):
        img = bloom(Image.open(f).convert("RGB")).convert("RGBA")
        if words:
            tl = text_layer(i / FPS)
            if tl:
                img.alpha_composite(tl)
        p.stdin.write(img.convert("RGB").tobytes())
        if i % 60 == 0:
            print("composed", i, flush=True)
    p.stdin.close()
    p.wait()
    print("wrote", out)


if __name__ == "__main__":
    a = [x for x in sys.argv[1:] if not x.startswith("--")]
    op = Path(sys.argv[sys.argv.index("--opening") + 1]) if "--opening" in sys.argv else None
    a = [x for x in a if op is None or Path(x) != op]
    main(Path(a[0]), Path(a[1]), "--no-words" not in sys.argv, op)
