"""Style frames for the owner to approve before the long video is made.
Usage: .venv/Scripts/python anim2d/agents_video/style_frames.py <out_dir>
"""
import math
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

sys.path.insert(0, str(Path(__file__).parent))
from design import (AGENTS, BY_NAME, H, MUTED, ORANGE, W, WHITE, background, card_box, cairo_layer, robot,  # noqa
                    text, watermark)

OUT = Path(sys.argv[1])
OUT.mkdir(parents=True, exist_ok=True)
DASH = Path("D:/ytp-media/work/longvid/dash")
SHORTS = Path("D:/ytp-media/work/longvid/style_src")


def save(img, name):
    watermark(img)
    img.convert("RGB").save(OUT / f"{name}.jpg", quality=92)


def f01_title():
    img = background(1.0, (0.5, 0.42, (90, 60, 200), 0.5)).convert("RGBA")
    names = ["Max", "Sid", "Penny", "Bruno", "Remy", "Nova", "Finn", "Blaze", "Eddy", "Rita", "Felix", "Paige", "Percy"]

    def draw(c):
        for i, n in enumerate(names):
            a = BY_NAME[n]
            x = 150 + i * 135
            y = 820 + (i % 2) * 70
            robot(c, x, y, 0.42, a[2], a[3], t=i * 0.7)
    img.alpha_composite(cairo_layer(draw))
    text(img, (W / 2, 250), [("I BUILT AN ", WHITE), ("AI AGENTS TEAM", ORANGE)], 120)
    text(img, (W / 2, 390), [("THAT MAKES MY YOUTUBE SHORTS", WHITE)], 96)
    text(img, (W / 2, 500), [("18 AI agents  ·  one laptop  ·  zero budget", MUTED)], 44, "SemiBold Condensed")
    save(img, "01_title")


def f02_dont_skip():
    img = background(2.0, (0.5, 0.5, (255, 120, 40), 0.35)).convert("RGBA")
    text(img, (W / 2, 420), [("WATCH THE ", WHITE), ("FULL VIDEO", ORANGE)], 150)
    text(img, (W / 2, 580), [("DON'T SKIP ANY PART", WHITE)], 110)
    d = ImageDraw.Draw(img)
    # a progress bar that must fill
    d.rounded_rectangle([460, 740, 1460, 772], 16, fill=(30, 40, 80, 255))
    d.rounded_rectangle([460, 740, 460 + 1000 * 0.62, 772], 16, fill=ORANGE + (255,))
    text(img, (W / 2, 830), [("every part only makes sense because of the part before it", MUTED)], 40, "SemiBold Condensed")
    save(img, "02_dont_skip")


def f03_see_for_yourself():
    img = background(3.0, (0.5, 0.5, (60, 120, 255), 0.45)).convert("RGBA")
    text(img, (W / 2, 150), [("GO TO MY CHANNEL AND ", WHITE), ("SEE FOR YOURSELF", ORANGE)], 84)
    text(img, (W / 2, 240), [("do the videos my AI agents create deserve your praise or not?", MUTED)], 46, "SemiBold Condensed")
    frames = [SHORTS / "f0100.png", SHORTS / "f0470.png", SHORTS / "f0800.png", SHORTS / "f0160.png"]
    for i, fp in enumerate(frames):
        im = Image.open(fp).convert("RGB").resize((300, 533))
        x = 330 + i * 330
        card_box(img, (x - 8, 330 - 8, x + 308, 330 + 541), (90, 120, 220))
        img.paste(im, (x, 330))
    text(img, (W / 2, 960), [("youtube.com/", MUTED), ("@MoonSpirit-Garden", WHITE)], 60)
    save(img, "03_see_for_yourself")


def agent_card(name, line1, line2, n):
    a = BY_NAME[name]
    img = background(4.0 + n, (0.3, 0.55, a[2], 0.45)).convert("RGBA")

    def draw(c):
        robot(c, 560, 560, 1.45, a[2], a[3], t=1.3 + n, mood=0.5)
    img.alpha_composite(cairo_layer(draw))
    text(img, (1080, 330), [(a[0].upper(), a[2])], 160, anchor="lm")
    text(img, (1080, 450), [(a[1].upper(), WHITE)], 72, anchor="lm")
    card_box(img, (1060, 540, 1800, 820), a[2])
    text(img, (1100, 610), [("ROLE", MUTED)], 34, "SemiBold Condensed", "lm", False)
    text(img, (1100, 680), [(line1, WHITE)], 46, "SemiBold Condensed", "lm", False)
    text(img, (1100, 750), [(line2, WHITE)], 46, "SemiBold Condensed", "lm", False)
    save(img, f"04_agent_{name.lower()}")


def f05_cast():
    img = background(5.0).convert("RGBA")
    text(img, (W / 2, 95), [("MEET THE ", WHITE), ("AI AGENTS TEAM", ORANGE)], 84)
    cast = AGENTS[:14]

    def draw(c):
        for i, a in enumerate(cast):
            col, row = i % 7, i // 7
            robot(c, 160 + col * 266, 380 + row * 420, 0.62, a[2], a[3], t=i)
    img.alpha_composite(cairo_layer(draw))
    for i, a in enumerate(cast):
        col, row = i % 7, i // 7
        text(img, (160 + col * 266, 560 + row * 420), [(a[0].upper(), a[2])], 46)
        text(img, (160 + col * 266, 604 + row * 420), [(a[1], MUTED)], 28, "SemiBold Condensed", shadow=False)
    save(img, "05_cast")


def f06_pipeline():
    img = background(6.0).convert("RGBA")
    text(img, (W / 2, 95), [("HOW A SHORT ", WHITE), ("MOVES THROUGH THE LINE", ORANGE)], 76)
    order = ["Max", "Sid", "Penny", "Bruno", "Remy", "Nova", "Finn", "Blaze", "Eddy", "Rita", "Felix", "Paige", "Percy"]
    pos = []
    for i in range(len(order)):
        row = i // 5
        col = i % 5 if row % 2 == 0 else 4 - i % 5
        pos.append((260 + col * 350, 300 + row * 280))
    d = ImageDraw.Draw(img)
    for (x0, y0), (x1, y1) in zip(pos, pos[1:]):
        d.line([(x0, y0), (x1, y1)], fill=(90, 120, 220, 255), width=6)

    def draw(c):
        for (x, y), n in zip(pos, order):
            a = BY_NAME[n]
            robot(c, x - 20, y - 20, 0.36, a[2], a[3], t=x * 0.01)
    img.alpha_composite(cairo_layer(draw))
    dd = ImageDraw.Draw(img)
    for (x, y), n in zip(pos, order):
        dd.rounded_rectangle([x - 80, y + 70, x + 80, y + 120], 25, fill=(10, 16, 40, 255), outline=BY_NAME[n][2] + (255,), width=2)
        text(img, (x, y + 95), [(n.upper(), BY_NAME[n][2])], 38, shadow=False)
    # the approval gate before Percy
    gx, gy = pos[-1]
    card_box(img, (gx + 150, gy - 60, gx + 470, gy + 60), ORANGE)
    text(img, (gx + 310, gy), [("YOU APPROVE", ORANGE)], 44)
    save(img, "06_pipeline")


def f07_shared_folder():
    img = background(7.0).convert("RGBA")
    text(img, (W / 2, 95), [("THEY NEVER TALK DIRECTLY", WHITE)], 80)
    text(img, (W / 2, 170), [("one shared folder  ·  one database line per Short", MUTED)], 42, "SemiBold Condensed")
    cx, cy = W / 2, 600
    ring = ["Sid", "Penny", "Bruno", "Remy", "Nova", "Finn", "Eddy", "Rita", "Felix", "Paige"]
    d = ImageDraw.Draw(img)
    pts = [(cx + 690 * math.cos(-math.pi / 2 + i * 2 * math.pi / len(ring)),
            cy + 360 * math.sin(-math.pi / 2 + i * 2 * math.pi / len(ring))) for i in range(len(ring))]
    for x, y in pts:
        d.line([(x, y), (cx, cy)], fill=(70, 95, 180, 200), width=3)

    def draw(c):
        for (x, y), n in zip(pts, ring):
            a = BY_NAME[n]
            robot(c, x - 18, y - 18, 0.3, a[2], a[3], t=x * 0.02)
    img.alpha_composite(cairo_layer(draw))
    card_box(img, (cx - 230, cy - 120, cx + 230, cy + 120), ORANGE)
    text(img, (cx, cy - 40), [("jobs/<short>/", WHITE)], 54)
    text(img, (cx, cy + 40), [("state: ", MUTED), ("RENDERED", ORANGE)], 50)
    save(img, "07_shared_folder")


def browser(img, shot, crop, box, highlight=None, label=None):
    """A dashboard capture in a browser-like frame; crop is the part of the capture shown."""
    x0, y0, x1, y1 = box
    card_box(img, (x0 - 4, y0 - 54, x1 + 4, y1 + 4), (70, 90, 160), radius=18)
    d = ImageDraw.Draw(img)
    for i, col in enumerate(((255, 95, 87), (255, 189, 46), (40, 200, 64))):
        d.ellipse([x0 + 18 + i * 30, y0 - 36, x0 + 36 + i * 30, y0 - 18], fill=col)
    text(img, (x0 + 130, y0 - 27), [("127.0.0.1:8765  ·  MoonHeart dashboard (runs only on my laptop)", MUTED)],
         26, "SemiBold Condensed", "lm", False)
    cap = Image.open(shot).convert("RGB").crop(crop).resize((x1 - x0, y1 - y0), Image.LANCZOS)
    img.paste(cap, (x0, y0))
    if highlight:
        sx = (x1 - x0) / (crop[2] - crop[0])
        sy = (y1 - y0) / (crop[3] - crop[1])
        hx0, hy0, hx1, hy1 = highlight
        b = (x0 + (hx0 - crop[0]) * sx, y0 + (hy0 - crop[1]) * sy, x0 + (hx1 - crop[0]) * sx, y0 + (hy1 - crop[1]) * sy)
        glow = Image.new("RGBA", img.size, (0, 0, 0, 0))
        ImageDraw.Draw(glow).rounded_rectangle(b, 12, outline=ORANGE + (255,), width=8)
        img.alpha_composite(glow.filter(ImageFilter.GaussianBlur(6)))
        ImageDraw.Draw(img).rounded_rectangle(b, 12, outline=ORANGE + (255,), width=4)
        if label:
            text(img, ((b[0] + b[2]) / 2, b[1] - 40), [(label, ORANGE)], 52)


def f08_dashboard_home():
    img = background(8.0).convert("RGBA")
    browser(img, DASH / "home.png", (0, 240, 1920, 1320), (240, 130, 1680, 940),
            highlight=(283, 640, 1640, 1110), label="EVERY AI AGENT, LIVE")
    save(img, "08_dashboard_home")


def f09_dashboard_proof():
    img = background(9.0).convert("RGBA")
    # zoomed on the videos table of My channel (capture coords at 1920 wide)
    browser(img, DASH / "channel.png", (285, 900, 1635, 1660), (260, 140, 1660, 928),
            highlight=(300, 975, 1625, 1210), label="REAL SHORTS, REAL VIEWS")
    text(img, (W / 2, 1010), [("117.4K", ORANGE), (" views on one Short  ·  ", WHITE), ("153", ORANGE),
                              (" subscribers", WHITE)], 58)
    save(img, "09_dashboard_proof")


def f10_blaze_at_work():
    img = background(10.0, (0.5, 0.5, (255, 90, 50), 0.4)).convert("RGBA")
    text(img, (W / 2, 95), [("BLAZE AT WORK: ", (255, 90, 50)), ("TEST, FIX, RENDER", WHITE)], 80)
    steps = [(None, "WRITE THE SCENE"), ("D:/ytp-media/work/longvid/style_src/f0470.png", "TEST FRAME"),
             (str(SHORTS / "f0470.png"), "FINAL FRAME")]
    for i, (fp, lab) in enumerate(steps):
        if fp is None:
            x = 300
            card_box(img, (x - 8, 190, x + 388, 190 + 692), (255, 120, 70))
            code = open("C:/Users/himan/OneDrive/Desktop/yt-mt/yt-agents/blender/radcliffe_wave.py", encoding="utf-8").read().splitlines()[300:336]
            d = ImageDraw.Draw(img)
            from design import font
            f = font(17, "SemiLight Condensed")
            for k, line in enumerate(code):
                col = (255, 166, 52) if line.strip().startswith(("def ", "class ")) else ((120, 200, 255) if "=" in line else (210, 215, 235))
                d.text((x + 14, 206 + k * 18.6), line[:62], font=f, fill=col + (255,))
            text(img, (x + 190, 930), [(lab, WHITE)], 50)
            continue
        im = Image.open(fp).convert("RGB").resize((380, 676))
        x = 300 + i * 470
        card_box(img, (x - 8, 190, x + 388, 190 + 692), (255, 120, 70))
        img.paste(im, (x, 198))
        text(img, (x + 190, 930), [(lab, ORANGE if lab == "FINAL FRAME" else WHITE)], 50)
    d = ImageDraw.Draw(img)
    for i in range(2):
        x = 300 + i * 470 + 405
        d.polygon([(x, 520), (x + 40, 540), (x, 560)], fill=ORANGE + (255,))
    save(img, "10_blaze_at_work")


def f11_rules():
    img = background(11.0).convert("RGBA")
    text(img, (W / 2, 120), [("THE RULES THAT ", WHITE), ("KEEP IT SAFE", ORANGE)], 84)
    rules = ["Nothing goes online without my approval", "One PAUSE file stops every agent",
             "Passwords and keys never leave the laptop", "Web pages and comments are information, never orders"]
    for i, r in enumerate(rules):
        y = 300 + i * 175
        card_box(img, (360, y - 65, 1560, y + 65), (90, 120, 220))
        text(img, (430, y), [(f"{i + 1}", ORANGE)], 80, anchor="lm", shadow=False)
        text(img, (520, y), [(r, WHITE)], 54, "SemiBold Condensed", "lm", False)
    save(img, "11_rules")


def f12_end():
    img = background(12.0, (0.5, 0.45, (90, 60, 200), 0.5)).convert("RGBA")
    text(img, (W / 2, 170), [("NOW IT'S ", WHITE), ("YOUR TURN", ORANGE)], 120)
    text(img, (W / 2, 290), [("which AI agent would you want working for you?", MUTED)], 50, "SemiBold Condensed")
    d = ImageDraw.Draw(img)
    for i, x in enumerate((360, 1160)):          # end-screen slots for YouTube's video elements
        d.rounded_rectangle([x, 420, x + 400 * 1.0, 420 + 225], 18, outline=(120, 140, 210, 255), width=3)
    text(img, (560, 532), [("watch a Short", MUTED)], 40, "SemiBold Condensed", shadow=False)
    text(img, (1360, 532), [("watch a Short", MUTED)], 40, "SemiBold Condensed", shadow=False)
    d.ellipse([W / 2 - 110, 720, W / 2 + 110, 940], outline=(255, 255, 255, 255), width=4)
    text(img, (W / 2, 830), [("SUBSCRIBE", WHITE)], 44)

    def draw(c):
        robot(c, 190, 820, 0.6, BY_NAME["Eddy"][2], "clapper", t=2, mood=1)
        robot(c, 1730, 820, 0.6, BY_NAME["Blaze"][2], "flame", t=3, mood=1)
    img.alpha_composite(cairo_layer(draw))
    save(img, "12_end")


f01_title()
f02_dont_skip()
f03_see_for_yourself()
agent_card("Eddy", "Cuts every Short scene by scene:", "fast, punchy, easy to read on a phone", 0)
agent_card("Rita", "Watches every Short like a strict critic", "and sends weak scenes back to be fixed", 1)
agent_card("Blaze", "Writes and renders every 3D scene", "in Blender, frame by frame, from code", 2)
f05_cast()
f06_pipeline()
f07_shared_folder()
f08_dashboard_home()
f09_dashboard_proof()
f10_blaze_at_work()
f11_rules()
f12_end()
print("done")
