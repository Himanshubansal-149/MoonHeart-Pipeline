"""Small 2D textures for the town (shop signs, clock face, Ana's hologram chart).

python town_assets.py <out_dir>
"""
import math
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

FONT = "C:/Windows/Fonts/bahnschrift.ttf"


def font(size, bold=True):
    f = ImageFont.truetype(FONT, size)
    f.set_variation_by_name("Bold" if bold else "Regular")
    return f


def sign(text, path, bg=(92, 58, 34), fg=(255, 236, 196), w=900, h=260):
    im = Image.new("RGB", (w, h), bg)
    d = ImageDraw.Draw(im)
    for y in range(0, h, 26):                      # wood grain
        d.line([(0, y + 6), (w, y)], fill=tuple(int(c * 0.9) for c in bg), width=3)
    d.rounded_rectangle((12, 12, w - 12, h - 12), radius=30, outline=(210, 170, 90), width=10)
    d.text((w / 2, h / 2 + 6), text, font=font(int(h * 0.5)), fill=fg, anchor="mm")
    im.save(path)


def clock(path, s=800):
    im = Image.new("RGB", (s, s), (250, 244, 228))
    d = ImageDraw.Draw(im)
    c = s / 2
    d.ellipse((10, 10, s - 10, s - 10), outline=(170, 120, 40), width=26)
    for k in range(12):
        a = k / 12 * 2 * math.pi
        r0, r1 = c - 70, c - 30
        d.line([(c + math.sin(a) * r0, c - math.cos(a) * r0), (c + math.sin(a) * r1, c - math.cos(a) * r1)], fill=(60, 40, 20), width=14)
    for a, L, wd in ((math.radians(-60), c * 0.45, 22), (0.0, c * 0.7, 14)):   # 10 o'clock... morning
        d.line([(c, c), (c + math.sin(a) * L, c - math.cos(a) * L)], fill=(40, 28, 16), width=wd)
    d.ellipse((c - 26, c - 26, c + 26, c + 26), fill=(200, 150, 50))
    im.save(path)


def chart(path, w=1000, h=640):
    im = Image.new("RGBA", (w, h), (10, 40, 60, 170))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((6, 6, w - 6, h - 6), radius=28, outline=(120, 240, 255, 255), width=8)
    d.text((40, 36), "Boats today", font=font(56), fill=(220, 250, 255, 255))
    vals = [3, 5, 4, 7, 6, 9, 8]
    bw = (w - 120) / len(vals)
    for i, v in enumerate(vals):
        x0 = 60 + i * bw + 12
        y1 = h - 70
        y0 = y1 - v * 48
        d.rounded_rectangle((x0, y0, x0 + bw - 24, y1), radius=10, fill=(80, 230, 255, 230))
    d.line([(60, h - 70), (w - 60, h - 70)], fill=(160, 240, 255, 255), width=4)
    g = im.filter(ImageFilter.GaussianBlur(6))
    Image.alpha_composite(g, im).save(path)


if __name__ == "__main__":
    o = Path(sys.argv[1])
    o.mkdir(parents=True, exist_ok=True)
    sign("FLOWERS", o / "sign_flowers.png", bg=(190, 70, 120))
    sign("CAFÉ", o / "sign_cafe.png", bg=(110, 60, 150))
    sign("POST", o / "sign_post.png", bg=(40, 140, 120))
    sign("LIBRARY", o / "sign_library.png", bg=(80, 70, 160))
    sign("MARKET", o / "sign_market.png", bg=(70, 60, 170))
    clock(o / "clock.png")
    chart(o / "chart.png")
