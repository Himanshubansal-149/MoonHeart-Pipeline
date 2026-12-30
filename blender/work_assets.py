"""Hologram textures for the workplace scenes 8-22 (glassy panels, film strips, scroll, score card ...).

python work_assets.py   (writes into scene_assets/)
"""
import math
import random
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

A = Path("D:/ytp-media/work/longvid/scene_assets")
FONT = "C:/Windows/Fonts/bahnschrift.ttf"


def font(size, bold=True):
    f = ImageFont.truetype(FONT, size)
    f.set_variation_by_name("Bold" if bold else "Regular")
    return f


def glow(im, r=8):
    return Image.alpha_composite(im.filter(ImageFilter.GaussianBlur(r)), im)


def panel(w, h, edge=(120, 240, 255), fill=(10, 40, 70, 150)):
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((8, 8, w - 8, h - 8), radius=34, fill=fill, outline=edge + (255,), width=8)
    return im, d


def own(i, w):
    im = Image.open(A / f"own_{i}.png").convert("RGBA")
    return im.resize((w, int(im.height * w / im.width)))


def trend():                                          # Max
    im, d = panel(1000, 640, (60, 255, 200))
    d.text((40, 34), "Trending now", font=font(58), fill=(220, 255, 245, 255))
    pts = [(80 + i * 75, 560 - (40 + 30 * i + 25 * math.sin(i * 1.3)) * (1 + i / 14)) for i in range(12)]
    d.line(pts, fill=(80, 255, 210, 255), width=12, joint="curve")
    for p in pts[::3] + [pts[-1]]:
        d.ellipse((p[0] - 13, p[1] - 13, p[0] + 13, p[1] + 13), fill=(255, 255, 255, 255))
    d.polygon([(pts[-1][0] + 30, pts[-1][1] - 10), (pts[-1][0] - 5, pts[-1][1] - 40), (pts[-1][0] + 5, pts[-1][1] + 20)], fill=(80, 255, 210, 255))
    for i, k in enumerate(("space", "black holes", "planets")):
        x = 60 + i * 300
        d.rounded_rectangle((x, 130, x + 270, 196), radius=33, fill=(40, 200, 170, 200))
        d.text((x + 135, 163), k, font=font(36), fill=(5, 40, 35, 255), anchor="mm")
    glow(im).save(A / "w_trend.png")


def scout():                                          # Sid
    im, d = panel(900, 700, (255, 230, 60), (60, 50, 10, 150))
    d.text((40, 34), "Scouted today", font=font(56), fill=(255, 248, 210, 255))
    for i in range(3):
        y = 130 + i * 180
        th = own(i + 2, 230).crop((0, 0, 230, 150))
        im.alpha_composite(th, (50, y))
        d.rounded_rectangle((50, y, 280, y + 150), radius=12, outline=(255, 230, 60, 255), width=5)
        d.text((310, y + 30), ["2.1M views", "870K views", "4.6M views"][i], font=font(46), fill=(255, 240, 160, 255))
        d.text((310, y + 92), ["rising fast", "steady", "viral"][i], font=font(36, False), fill=(255, 250, 230, 255))
    glow(im).save(A / "w_scout.png")


def idea():                                           # Penny
    im = Image.new("RGBA", (700, 240), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((10, 10, 690, 230), radius=110, fill=(255, 90, 180, 200), outline=(255, 230, 245, 255), width=8)
    d.text((350, 120), "10.8M views", font=font(96), fill=(255, 255, 255, 255), anchor="mm")
    glow(im, 12).save(A / "w_idea.png")


def strip():                                          # Bruno
    w, h = 1400, 330
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((0, 0, w, h), radius=20, fill=(40, 26, 18, 230))
    for x in range(20, w, 52):
        d.rounded_rectangle((x, 14, x + 30, 40), radius=6, fill=(255, 220, 170, 230))
        d.rounded_rectangle((x, h - 40, x + 30, h - 14), radius=6, fill=(255, 220, 170, 230))
    for i, lab in enumerate(("HOOK", "BUILD", "TWIST", "END")):
        x = 30 + i * 342
        th = own(i % 6 + 1, 320).crop((0, 40, 320, 250))
        im.alpha_composite(th, (x, 60))
        d.rounded_rectangle((x + 10, 70, x + 130, 120), radius=12, fill=(255, 130, 30, 235))
        d.text((x + 70, 95), lab, font=font(32), fill=(255, 255, 255, 255), anchor="mm")
    glow(im, 6).save(A / "w_strip.png")


def scroll():                                         # Remy
    w, h = 820, 1000
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((40, 60, w - 40, h - 60), radius=20, fill=(255, 240, 205, 240))
    for y in (30, h - 90):
        d.rounded_rectangle((0, y, w, y + 60), radius=30, fill=(170, 110, 60, 255))
    d.text((w / 2, 140), "The new story", font=font(60), fill=(110, 50, 150, 255), anchor="mm")
    rr = random.Random(3)
    for i in range(10):
        y = 230 + i * 62
        L = rr.randint(420, 640)
        d.rounded_rectangle((90, y, 90 + L, y + 20), radius=10, fill=(120, 80, 160, 170))
    d.line([(90, 230 + 3 * 62 + 10), (520, 230 + 3 * 62 + 10)], fill=(255, 80, 80, 230), width=8)
    d.text((560, 830), "draft 2", font=font(48), fill=(160, 70, 255, 255))
    glow(im, 14).save(A / "w_scroll.png")


def wave():                                           # Nova
    w, h = 1400, 420
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    for k, a in ((0, 255), (1, 120)):
        pts = []
        for x in range(40, w - 40, 6):
            u = (x - 40) / (w - 80)
            env = math.sin(u * math.pi) ** 0.7
            pts.append((x, h / 2 + env * 150 * math.sin(u * 46 + k) * (0.55 + 0.45 * math.sin(u * 7))))
        d.line(pts, fill=(255, 200, 60, a), width=10 - k * 4)
    glow(im, 10).save(A / "w_wave.png")


def frame(i):                                         # Finn
    th = own(i, 520)
    w, h = th.width + 70, th.height + 70
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((0, 0, w, h), radius=18, fill=(200, 150, 60, 255))
    d.rounded_rectangle((14, 14, w - 14, h - 14), radius=12, fill=(250, 220, 150, 255))
    im.alpha_composite(th, (35, 35))
    im.save(A / f"w_frame{i}.png")


def timeline():                                       # Eddy
    im, d = panel(1300, 560, (80, 255, 100), (10, 50, 20, 150))
    d.text((40, 30), "Timeline", font=font(56), fill=(220, 255, 220, 255))
    cols = [(80, 200, 255), (255, 120, 80), (255, 210, 70), (180, 120, 255), (90, 240, 140)]
    rr = random.Random(5)
    for tr in range(3):
        y = 150 + tr * 120
        x = 60
        while x < 1200:
            L = rr.randint(120, 260)
            d.rounded_rectangle((x, y, min(x + L, 1240), y + 84), radius=14, fill=cols[rr.randrange(5)] + (235,))
            x += L + 10
    d.line([(760, 120), (760, 520)], fill=(255, 255, 255, 255), width=8)
    d.polygon([(740, 110), (780, 110), (760, 140)], fill=(255, 255, 255, 255))
    glow(im).save(A / "w_timeline.png")


def score():                                          # Rita
    im = Image.new("RGBA", (500, 380), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((0, 0, 500, 380), radius=30, fill=(255, 252, 245, 255), outline=(90, 70, 255, 255), width=14)
    d.text((250, 170), "9/10", font=font(170), fill=(90, 70, 255, 255), anchor="mm")
    d.text((250, 310), "PASS", font=font(64), fill=(40, 170, 90, 255), anchor="mm")
    im.save(A / "w_score.png")
    th = own(1, 700)
    w, h = th.width + 40, th.height + 40
    im, d = panel(w, h, (140, 120, 255), (20, 10, 60, 200))
    im.alpha_composite(th, (20, 20))
    glow(im).save(A / "w_screen.png")


def broken():                                         # Felix
    th = own(4, 700).convert("RGBA")
    w, h = th.width, th.height
    m = Image.new("L", (w, h), 255)
    md = ImageDraw.Draw(m)
    md.line([(w * 0.45, 0), (w * 0.55, h * 0.4), (w * 0.42, h * 0.65), (w * 0.58, h)], fill=0, width=26)
    th.putalpha(m)
    im = Image.new("RGBA", (w + 60, h + 60), (0, 0, 0, 0))
    im.alpha_composite(th, (30, 30))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((20, 20, w + 40, h + 40), radius=20, outline=(255, 155, 15, 255), width=10)
    d.ellipse((w - 80, 40, w + 20, 140), fill=(255, 70, 50, 255))
    d.text((w - 30, 90), "!", font=font(80), fill=(255, 255, 255, 255), anchor="mm")
    glow(im).save(A / "w_broken.png")


def tag():                                            # Paige
    im = Image.new("RGBA", (900, 640), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((0, 0, 900, 640), radius=30, fill=(235, 255, 245, 245), outline=(80, 220, 160, 255), width=12)
    th = own(1, 400)
    im.alpha_composite(th.crop((0, 0, 400, 520)), (40, 60))
    d.text((480, 90), "Title", font=font(44), fill=(40, 140, 100, 255))
    d.text((480, 150), "Sun spiral", font=font(56), fill=(30, 40, 40, 255))
    d.text((480, 215), "through", font=font(56), fill=(30, 40, 40, 255))
    d.text((480, 280), "the galaxy", font=font(56), fill=(30, 40, 40, 255))
    for i, k in enumerate(("#space", "#galaxy", "#sun")):
        d.rounded_rectangle((480, 380 + i * 76, 800, 440 + i * 76), radius=30, fill=(80, 220, 160, 255))
        d.text((640, 410 + i * 76), k, font=font(36), fill=(255, 255, 255, 255), anchor="mm")
    im.save(A / "w_tag.png")


def ana2():                                           # Ana
    im, d = panel(900, 560, (40, 240, 255))
    d.text((40, 30), "Views this week", font=font(52), fill=(220, 250, 255, 255))
    pts = [(70 + i * 125, 470 - v) for i, v in enumerate((60, 90, 80, 150, 210, 260, 330))]
    d.line(pts, fill=(80, 240, 255, 255), width=12, joint="curve")
    for p in pts:
        d.ellipse((p[0] - 12, p[1] - 12, p[0] + 12, p[1] + 12), fill=(255, 255, 255, 255))
    glow(im).save(A / "w_views.png")
    im, d = panel(700, 560, (40, 240, 255))
    d.text((40, 30), "Watched", font=font(52), fill=(220, 250, 255, 255))
    d.arc((170, 140, 530, 500), 0, 360, fill=(30, 80, 110, 255), width=48)
    d.arc((170, 140, 530, 500), -90, 200, fill=(80, 240, 255, 255), width=48)
    d.text((350, 320), "79%", font=font(100), fill=(255, 255, 255, 255), anchor="mm")
    glow(im).save(A / "w_watched.png")


def plan():                                           # the long-video team
    im, d = panel(1100, 600, (205, 155, 255), (40, 20, 70, 160))
    d.text((550, 70), "Long video plan", font=font(60), fill=(245, 230, 255, 255), anchor="mm")
    for i, (k, c) in enumerate((("Script", (205, 155, 255)), ("Scenes", (150, 200, 255)), ("Voice", (255, 200, 120)), ("Edit", (140, 240, 170)))):
        x = 80 + i * 250
        d.rounded_rectangle((x, 170, x + 210, 500), radius=24, fill=c + (90,), outline=c + (255,), width=6)
        d.text((x + 105, 230), k, font=font(42), fill=(255, 255, 255, 255), anchor="mm")
        for j in range(3):
            d.rounded_rectangle((x + 30, 300 + j * 60, x + 180, 330 + j * 60), radius=12, fill=(255, 255, 255, 150 if j <= i else 60))
    glow(im).save(A / "w_plan.png")


def badge():                                          # Percy
    im = Image.new("RGBA", (1000, 220), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((10, 10, 990, 210), radius=100, fill=(30, 40, 70, 210), outline=(220, 230, 255, 255), width=8)
    d.text((500, 112), "Waits for your approval", font=font(70), fill=(255, 255, 255, 255), anchor="mm")
    glow(im, 10).save(A / "w_badge.png")


if __name__ == "__main__":
    for fn in (trend, scout, idea, strip, scroll, wave, timeline, score, broken, tag, ana2, plan, badge):
        fn()
    for i in range(1, 7):
        frame(i)
    print("ok")
