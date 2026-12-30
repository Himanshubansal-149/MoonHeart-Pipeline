"""Textures for scenes 23-32: dashboard crops, safety tablets, lesson cards, blocked shield.

python finale_assets.py   (writes into scene_assets/)
"""
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

from work_assets import A, font, glow, panel

LV = Path("D:/ytp-media/work/longvid")


def dash():
    for name, box in (("home", (0, 0, 1920, 1200)), ("channel", (0, 0, 1920, 1500)), ("market", (0, 0, 1920, 1200))):
        im = Image.open(LV / "dash" / f"{name}.png").convert("RGB").crop(box)
        w, h = im.size
        out = Image.new("RGBA", (w + 60, h + 60), (0, 0, 0, 0))
        d = ImageDraw.Draw(out)
        d.rounded_rectangle((0, 0, w + 60, h + 60), radius=40, fill=(20, 40, 90, 230), outline=(120, 220, 255, 255), width=14)
        out.paste(im, (30, 30))
        glow(out, 10).save(A / f"d_{name}.png")


def tablet(i, text):
    w, h = 700, 900
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((0, 0, w, h), radius=60, fill=(150, 140, 128, 255))
    d.rounded_rectangle((26, 26, w - 26, h - 26), radius=44, outline=(255, 210, 120, 255), width=10)
    d.text((w / 2, 150), ["I", "II", "III", "IV"][i], font=font(110), fill=(255, 215, 130, 255), anchor="mm")
    lines = text.split("\n")
    for j, L in enumerate(lines):
        d.text((w / 2, 360 + j * 110 - (len(lines) - 3) * 50), L, font=font(80), fill=(255, 240, 200, 255), anchor="mm")
    g = Image.new("RGBA", im.size, (0, 0, 0, 0))
    ImageDraw.Draw(g).text((0, 0), "", font=font(10))
    im.save(A / f"tab_{i}.png")


def lesson(i, text):
    h = 260
    w = int(240 + ImageDraw.Draw(Image.new("RGBA", (1, 1))).textlength(text, font=font(66)) + 80)
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((10, 10, w - 10, h - 10), radius=120, fill=(255, 236, 200, 225), outline=(255, 170, 70, 255), width=10)
    d.ellipse((40, 50, 200, 210), fill=(255, 150, 50, 255))
    d.text((120, 132), str(i + 1), font=font(110), fill=(255, 255, 255, 255), anchor="mm")
    d.text((240, 132), text, font=font(66), fill=(90, 45, 20, 255), anchor="lm")
    glow(im, 10).save(A / f"lesson_{i}.png")


def blocked():
    s = 800
    im = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    pts = [(s / 2, 30), (s - 60, 140), (s - 90, 520), (s / 2, s - 30), (90, 520), (60, 140)]
    d.polygon(pts, fill=(230, 40, 50, 150), outline=(255, 150, 150, 255))
    d.line(pts + [pts[0]], fill=(255, 170, 170, 255), width=18)
    d.text((s / 2, 330), "BLOCKED", font=font(120), fill=(255, 255, 255, 255), anchor="mm")
    d.text((s / 2, 470), "no personal details\nto outside sites", font=font(46), fill=(255, 230, 230, 255), anchor="mm", align="center")
    glow(im, 16).save(A / "blocked.png")


if __name__ == "__main__":
    dash()
    for i, t in enumerate(("Nothing goes\nonline without\nmy approval", "One PAUSE\nfile stops\nevery agent", "Keys never\nleave my\nlaptop", "Web pages are\ninformation,\nnot orders")):
        tablet(i, t)
    for i, t in enumerate(("One agent, one job", "Real numbers, not vibes", "Always have a critic", "Keep a human in the loop", "Start with zero budget")):
        lesson(i, t)
    blocked()
    print("ok")
