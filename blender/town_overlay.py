"""Finish a scene-7 town still: approved grade, then name tags above the bots (from raw_7_<shot>.json).

python town_overlay.py <raw_dir> <shot> <out.png>
"""
import json
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

sys.path.insert(0, str(Path(__file__).parent))
from grade_hero import grade
from scene_overlay import words

FONT = "C:/Windows/Fonts/bahnschrift.ttf"
COL = {"otto": (255, 255, 255), "blaze": (255, 60, 40), "finn": (60, 140, 255), "penny": (255, 90, 180), "max": (30, 230, 190),
       "sid": (255, 230, 40), "bruno": (255, 130, 30), "remy": (160, 70, 255), "nova": (255, 185, 50), "eddy": (70, 255, 90),
       "rita": (90, 70, 255), "felix": (255, 155, 15), "paige": (130, 255, 200), "percy": (205, 215, 240), "ana": (30, 240, 255),
       "rosa": (205, 155, 255), "will": (205, 155, 255), "fiona": (205, 155, 255), "tara": (205, 155, 255)}
EXTRA = {"wide": [("Where the AI agents team comes alive", 80, 0.5, 0.14, (255, 248, 232))],
         "four": [("The long-video AI agents team", 60, 0.5, 0.12, (255, 236, 200))],
         "w22": [("The long-video AI agents team", 60, 0.5, 0.1, (255, 236, 200))],
         "a23": [("How the AI agents team works", 76, 0.5, 0.92, (255, 248, 232))],
         "a25": [("A day in the life of one video", 64, 0.5, 0.1, (255, 244, 225))],
         "a26": [("The real dashboard", 72, 0.5, 0.09, (255, 248, 232))],
         "a28": [("Mistakes get caught", 64, 0.5, 0.1, (255, 236, 225))],
         "a29": [("The rules that keep it safe", 66, 0.5, 0.09, (255, 244, 225))],
         "a30": [("What I learned", 76, 0.5, 0.09, (255, 244, 225))],
         "a31": [("Go see for yourself", 84, 0.5, 0.12, (255, 248, 232))],
         "a32": [("A new video every day", 84, 0.5, 0.1, (255, 248, 232)),
                 ("Subscribe and turn on notifications", 52, 0.5, 0.19, (255, 236, 210)),
                 ("MoonSpirit Garden", 70, 0.5, 0.9, (255, 240, 215))]}
ICONS = {"a32": [("subscribe.png", 0.42, 0.33, 0.14), ("bell.png", 0.6, 0.33, 0.1)]}


def tag(im, text, x, y, col, size):
    d = ImageDraw.Draw(im)
    f = ImageFont.truetype(FONT, size)
    f.set_variation_by_name("Bold")
    tw = d.textlength(text, font=f)
    pad, dot = int(size * 0.55), int(size * 0.55)
    w, h = int(tw + pad * 2 + dot + pad * 0.6), int(size * 1.7)
    x0, y0 = int(x - w / 2), int(y - h)
    x0 = max(10, min(im.width - w - 10, x0))
    y0 = max(10, min(im.height - h - 10, y0))
    sh = Image.new("RGBA", im.size, (0, 0, 0, 0))
    ImageDraw.Draw(sh).rounded_rectangle((x0 + 4, y0 + 6, x0 + w + 4, y0 + h + 6), radius=h // 2, fill=(0, 0, 0, 110))
    im.alpha_composite(sh.filter(ImageFilter.GaussianBlur(size * 0.3)))
    lay = Image.new("RGBA", im.size, (0, 0, 0, 0))
    dl = ImageDraw.Draw(lay)
    dl.rounded_rectangle((x0, y0, x0 + w, y0 + h), radius=h // 2, fill=(255, 250, 240, 235), outline=col + (255,), width=max(3, size // 9))
    cx, cy = x0 + pad + dot / 2, y0 + h / 2
    dl.ellipse((cx - dot / 2, cy - dot / 2, cx + dot / 2, cy + dot / 2), fill=col + (255,), outline=(60, 40, 30, 200), width=2)
    dl.text((x0 + pad + dot + pad * 0.6, cy + 1), text, font=f, fill=(55, 35, 25, 255), anchor="lm")
    im.alpha_composite(lay)


if __name__ == "__main__":
    raw_dir, shot, dst = Path(sys.argv[1]), sys.argv[2], sys.argv[3]
    look = sys.argv[4] if len(sys.argv) > 4 else "golden"
    tmp = dst + ".graded.png"
    grade(str(raw_dir / f"raw_7_{shot}.png"), tmp, look)
    im = Image.open(tmp).convert("RGBA")
    Path(tmp).unlink()
    meta = json.loads((raw_dir / f"raw_7_{shot}.json").read_text())
    k = im.height / 1080
    size = int((38 if len(meta["labels"]) > 1 else 46) * k)
    for L in meta["labels"]:
        if 0 <= L["x"] <= 1 and 0 <= L["y"] <= 1:
            tag(im, L["text"], L["x"] * im.width, L["y"] * im.height, tuple(L["col"]) if "col" in L else COL.get(L["key"], (255, 255, 255)), size)
    for fn, cx, cy, hh in ICONS.get(shot, []):
        ic = Image.open("D:/ytp-media/work/longvid/scene_assets/" + fn).convert("RGBA")
        h = int(im.height * hh)
        ic = ic.resize((int(ic.width * h / ic.height), h))
        im.alpha_composite(ic, (int(cx * im.width - ic.width / 2), int(cy * im.height - h / 2)))
    im = im.convert("RGB")
    if shot in EXTRA:
        im = words(im, EXTRA[shot])
    im.save(dst)
