"""Grade the cast frame and write each agent's name and spirit under it.
python label_cast.py <cast_dir>
"""
import json
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, str(Path(__file__).parent))
from grade_hero import grade

d = Path(sys.argv[1])
grade(d / "cast.png", d / "cast_graded.png")
im = Image.open(d / "cast_graded.png").convert("RGBA")
W, H = im.size
k = W / 1920
labels = json.loads((d / "cast.json").read_text())


def font(sz, style="Bold"):
    f = ImageFont.truetype("C:/Windows/Fonts/bahnschrift.ttf", int(sz * k))
    try:
        f.set_variation_by_name(style)
    except Exception:
        pass
    return f


f1, f2 = font(23, "Bold"), font(19, "SemiLight")
over = Image.new("RGBA", im.size, (0, 0, 0, 0))
dr = ImageDraw.Draw(over)
for lb in labels:
    x, y = lb["x"] * W, lb["y"] * H + 10 * k
    name = lb["agent"].replace(" the ", "\nthe ") if "&" not in lb["agent"] else "Rosa, Will,\nFiona & Tara"
    lines = name.split("\n")
    w = max(dr.textlength(s, font=f1) for s in lines + [lb["element"]]) + 24 * k
    h = (len(lines) * 26 + 26 + 16) * k
    dr.rounded_rectangle((x - w / 2, y, x + w / 2, y + h), radius=14 * k, fill=(20, 18, 40, 150))
    yy = y + 7 * k
    for s in lines:
        dr.text((x, yy), s, font=f1, fill=(255, 255, 255, 255), anchor="ma")
        yy += 26 * k
    dr.text((x, yy + 2 * k), lb["element"], font=f2, fill=(255, 214, 140, 255), anchor="ma")
title = font(46, "Bold")
dr.text((W / 2, 40 * k), "The spirits of the AI agents team", font=title, fill=(255, 255, 255, 255), anchor="ma",
        stroke_width=int(3 * k), stroke_fill=(60, 30, 10, 160))
Image.alpha_composite(im, over).convert("RGB").save(d / "spirits_lineup.png")
print("ok")
