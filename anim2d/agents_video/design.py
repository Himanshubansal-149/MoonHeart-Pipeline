"""Look of the long video "I built an AI agents team that makes my Shorts": 1920x1080, dark navy like the
dashboard, a robot character for every AI agent (pycairo), text with PIL (Bahnschrift).
"""
import math
import random

import cairo
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

W, H = 1920, 1080
FONT = "C:/Windows/Fonts/bahnschrift.ttf"
NAVY0, NAVY1 = (6, 10, 28), (14, 24, 60)
WHITE, MUTED, ORANGE = (255, 255, 255), (150, 165, 205), (255, 166, 52)

# name, job, colour, prop
AGENTS = [
    ("Max", "the Market Scanner", (40, 200, 190), "radar"),
    ("Sid", "the Scout", (80, 170, 255), "binoculars"),
    ("Penny", "the Picker", (255, 110, 170), "star"),
    ("Bruno", "the Breakdown Artist", (255, 140, 60), "film"),
    ("Remy", "the Remaker", (170, 110, 255), "pen"),
    ("Nova", "the Narrator", (255, 205, 70), "mic"),
    ("Finn", "the Footage Finder", (90, 210, 110), "image"),
    ("Blaze", "the Animator", (255, 90, 50), "flame"),
    ("Eddy", "the Editor", (240, 70, 90), "clapper"),
    ("Rita", "the Reviewer", (110, 120, 255), "check"),
    ("Felix", "the Fixer", (255, 180, 40), "wrench"),
    ("Paige", "the Packager", (90, 230, 190), "tag"),
    ("Percy", "the Publisher", (190, 200, 215), "upload"),
    ("Ana", "the Analyst", (60, 220, 255), "chart"),
    ("Rosa", "the Researcher", (200, 160, 255), "book"),
    ("Will", "the Writer", (200, 160, 255), "pen"),
    ("Fiona", "the Fact-Checker", (200, 160, 255), "check"),
    ("Tara", "the Translator", (200, 160, 255), "bubbles"),
    ("Otto", "the Autopilot", (235, 240, 255), "pulse"),
]
BY_NAME = {a[0]: a for a in AGENTS}
_fonts = {}


def font(size, style="Bold Condensed"):
    k = (size, style)
    if k not in _fonts:
        f = ImageFont.truetype(FONT, size)
        f.set_variation_by_name(style)
        _fonts[k] = f
    return _fonts[k]


def rgb(c, a=1.0):
    return (c[0] / 255, c[1] / 255, c[2] / 255, a)


# ------------------------------------------------------------------ background
_STARS = [(random.Random(3).random(), 0, 0)]


def background(t=0.0, glow=None):
    """Navy gradient, slow drifting stars, an optional coloured glow (x, y, colour)."""
    y = np.linspace(0, 1, H)[:, None, None]
    x = np.linspace(0, 1, W)[None, :, None]
    c0, c1 = np.array(NAVY0, np.float32), np.array(NAVY1, np.float32)
    v = 1 - np.clip(np.sqrt((x - 0.5) ** 2 * 1.2 + (y - 0.35) ** 2) * 1.3, 0, 1)
    a = c0 + (c1 - c0) * v
    if glow:
        gx, gy, gc, gs = glow
        d = np.sqrt((x - gx) ** 2 * (W / H) ** 2 + (y - gy) ** 2)
        a += np.array(gc, np.float32) * (np.exp(-(d / gs) ** 2) * 0.35)
    img = Image.fromarray(np.clip(a, 0, 255).astype(np.uint8), "RGB")
    d = ImageDraw.Draw(img)
    rnd = random.Random(7)
    for _ in range(260):
        sx, sy, sp = rnd.random() * W, rnd.random() * H, rnd.uniform(2, 10)
        b = rnd.random() ** 3
        tw = 0.6 + 0.4 * math.sin(t * rnd.uniform(1, 3) + rnd.random() * 6)
        px = (sx - t * sp) % W
        r = 0.8 + b * 1.6
        col = int(120 + 135 * b * tw)
        d.ellipse([px - r, sy - r, px + r, sy + r], fill=(col, col, min(255, col + 20)))
    return img


# ------------------------------------------------------------------ robots
def _rrect(c, x, y, w, h, r):
    c.new_sub_path()
    c.arc(x + w - r, y + r, r, -math.pi / 2, 0)
    c.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
    c.arc(x + r, y + h - r, r, math.pi / 2, math.pi)
    c.arc(x + r, y + r, r, math.pi, 3 * math.pi / 2)
    c.close_path()


def _prop(c, kind, col, t):
    """A prop for the agent's job, drawn around (0,0) at about 60 px."""
    c.set_line_width(7)
    c.set_line_cap(cairo.LINE_CAP_ROUND)
    c.set_line_join(cairo.LINE_JOIN_ROUND)
    c.set_source_rgba(*rgb(col))
    if kind == "radar":
        for r in (16, 32, 48):
            c.arc(0, 0, r, math.pi * 1.1, math.pi * 1.9)
            c.stroke()
        a = -math.pi / 2 + math.sin(t * 2) * 0.6
        c.move_to(0, 0)
        c.line_to(48 * math.cos(a), 48 * math.sin(a))
        c.stroke()
    elif kind == "binoculars":
        for dx in (-20, 20):
            c.arc(dx, 8, 18, 0, 2 * math.pi)
            c.stroke()
        c.move_to(-8, 0)
        c.line_to(8, 0)
        c.stroke()
    elif kind == "star":
        pts = [(math.cos(-math.pi / 2 + i * math.pi / 5) * (44 if i % 2 == 0 else 19),
                math.sin(-math.pi / 2 + i * math.pi / 5) * (44 if i % 2 == 0 else 19)) for i in range(10)]
        c.move_to(*pts[0])
        for p in pts[1:]:
            c.line_to(*p)
        c.close_path()
        c.fill()
    elif kind == "film":
        _rrect(c, -40, -26, 80, 52, 6)
        c.stroke()
        for i in range(4):
            c.rectangle(-32 + i * 19, -20, 9, 7)
            c.rectangle(-32 + i * 19, 13, 9, 7)
        c.fill()
    elif kind == "pen":
        c.save()
        c.rotate(-0.7)
        _rrect(c, -9, -46, 18, 70, 4)
        c.fill()
        c.move_to(-9, 24)
        c.line_to(0, 44)
        c.line_to(9, 24)
        c.fill()
        c.restore()
    elif kind == "mic":
        _rrect(c, -15, -44, 30, 50, 15)
        c.fill()
        c.arc(0, -6, 26, 0, math.pi)
        c.stroke()
        c.move_to(0, 20)
        c.line_to(0, 40)
        c.stroke()
    elif kind == "image":
        _rrect(c, -40, -30, 80, 60, 8)
        c.stroke()
        c.move_to(-34, 24)
        c.line_to(-10, -2)
        c.line_to(6, 14)
        c.line_to(18, 4)
        c.line_to(34, 24)
        c.stroke()
        c.arc(18, -14, 7, 0, 2 * math.pi)
        c.fill()
    elif kind == "flame":
        k = 1 + 0.08 * math.sin(t * 9)
        c.move_to(0, -48 * k)
        c.curve_to(30, -14, 34, 10, 26, 26)
        c.curve_to(16, 46, -16, 46, -26, 26)
        c.curve_to(-34, 8, -18, -10, -10, -20)
        c.curve_to(-6, -4, 2, -6, 0, -48 * k)
        c.fill()
        c.set_source_rgba(1, 0.92, 0.55, 1)
        c.move_to(0, -6)
        c.curve_to(14, 10, 14, 30, 0, 34)
        c.curve_to(-14, 30, -14, 12, 0, -6)
        c.fill()
    elif kind == "clapper":
        _rrect(c, -40, -12, 80, 46, 5)
        c.fill()
        c.save()
        c.translate(-40, -14)
        c.rotate(-0.25 - 0.15 * max(0, math.sin(t * 3)))
        c.rectangle(0, -16, 80, 14)
        c.fill()
        c.restore()
    elif kind == "check":
        c.set_line_width(11)
        c.move_to(-32, 2)
        c.line_to(-10, 26)
        c.line_to(36, -26)
        c.stroke()
    elif kind == "wrench":
        c.save()
        c.rotate(0.8 + 0.15 * math.sin(t * 4))
        c.set_line_width(14)
        c.move_to(0, -18)
        c.line_to(0, 44)
        c.stroke()
        c.set_line_width(10)
        c.arc(0, -30, 18, math.pi * 0.25, math.pi * 1.75)
        c.stroke()
        c.restore()
    elif kind == "tag":
        c.move_to(-40, -24)
        c.line_to(16, -24)
        c.line_to(42, 0)
        c.line_to(16, 24)
        c.line_to(-40, 24)
        c.close_path()
        c.fill()
        c.set_source_rgba(0.05, 0.08, 0.2, 1)
        c.arc(18, 0, 6, 0, 2 * math.pi)
        c.fill()
    elif kind == "upload":
        c.move_to(0, 30)
        c.line_to(0, -36)
        c.stroke()
        c.move_to(-24, -12)
        c.line_to(0, -38)
        c.line_to(24, -12)
        c.stroke()
        c.move_to(-36, 40)
        c.line_to(36, 40)
        c.stroke()
    elif kind == "chart":
        for i, hgt in enumerate((22, 40, 30, 58)):
            c.rectangle(-38 + i * 20, 36 - hgt, 14, hgt)
        c.fill()
    elif kind == "book":
        c.move_to(0, -26)
        c.curve_to(-14, -34, -32, -34, -42, -28)
        c.line_to(-42, 30)
        c.curve_to(-32, 24, -14, 24, 0, 32)
        c.curve_to(14, 24, 32, 24, 42, 30)
        c.line_to(42, -28)
        c.curve_to(32, -34, 14, -34, 0, -26)
        c.close_path()
        c.stroke()
        c.move_to(0, -26)
        c.line_to(0, 32)
        c.stroke()
    elif kind == "bubbles":
        _rrect(c, -44, -36, 52, 36, 10)
        c.stroke()
        _rrect(c, -8, -6, 52, 36, 10)
        c.fill()
    elif kind == "pulse":
        c.move_to(-46, 0)
        for x, y in ((-24, 0), (-14, -30), (0, 28), (10, -12), (18, 0), (46, 0)):
            c.line_to(x, y)
        c.stroke()


def robot(c, cx, cy, s, col, prop, t=0.0, blink=True, mood=0.0):
    """A friendly robot, about 260*s px tall, centred at (cx, cy). mood > 0 smiles more."""
    c.save()
    c.translate(cx, cy + math.sin(t * 2.2) * 6 * s)
    c.scale(s, s)
    dark = (0.06, 0.09, 0.22)
    body = (0.88, 0.91, 0.98)
    # glow
    g = cairo.RadialGradient(0, 0, 10, 0, 0, 190)
    g.add_color_stop_rgba(0, *rgb(col, 0.35)[:3], 0.35)
    g.add_color_stop_rgba(1, *rgb(col)[:3], 0.0)
    c.set_source(g)
    c.arc(0, 0, 190, 0, 2 * math.pi)
    c.fill()
    # body
    _rrect(c, -70, 40, 140, 100, 34)
    c.set_source_rgba(*body, 1)
    c.fill_preserve()
    c.set_source_rgba(*dark, 1)
    c.set_line_width(6)
    c.stroke()
    c.set_source_rgba(*rgb(col))
    c.arc(0, 88, 16, 0, 2 * math.pi)
    c.fill()
    # antenna
    c.set_source_rgba(*dark, 1)
    c.set_line_width(6)
    c.move_to(0, -112)
    c.line_to(0, -142)
    c.stroke()
    c.set_source_rgba(*rgb(col))
    c.arc(0, -150, 13 + 2 * math.sin(t * 5), 0, 2 * math.pi)
    c.fill()
    # head
    _rrect(c, -100, -115, 200, 150, 52)
    c.set_source_rgba(*body, 1)
    c.fill_preserve()
    c.set_source_rgba(*dark, 1)
    c.set_line_width(6)
    c.stroke()
    _rrect(c, -78, -92, 156, 104, 38)
    c.set_source_rgba(*dark, 1)
    c.fill()
    # eyes
    bl = 1.0
    if blink:
        ph = (t * 0.7 + (cx * 0.013) % 1) % 3.2
        bl = 0.12 if ph < 0.12 else 1.0
    c.set_source_rgba(*rgb(col))
    for dx in (-36, 36):
        c.save()
        c.translate(dx, -48)
        c.scale(1, bl)
        c.arc(0, 0, 17, 0, 2 * math.pi)
        c.restore()
        c.fill()
    c.set_line_width(7)
    c.set_line_cap(cairo.LINE_CAP_ROUND)
    c.arc(0, -22, 26 + 6 * mood, math.pi * 0.2, math.pi * 0.8)
    c.stroke()
    # arms and the prop
    c.set_source_rgba(*dark, 1)
    c.set_line_width(14)
    c.move_to(-70, 70)
    c.line_to(-112, 104)
    c.stroke()
    c.move_to(70, 70)
    c.line_to(118, 30)
    c.stroke()
    c.save()
    c.translate(150, 4)
    c.set_source_rgba(1, 1, 1, 1)
    c.arc(0, 0, 58, 0, 2 * math.pi)
    c.set_source_rgba(0.06, 0.09, 0.22, 0.9)
    c.fill_preserve()
    c.set_source_rgba(*rgb(col))
    c.set_line_width(5)
    c.stroke()
    c.scale(0.82, 0.82)
    _prop(c, prop, col, t)
    c.restore()
    c.restore()


def cairo_layer(draw):
    """Run draw(ctx) on a transparent W x H surface; return an RGBA PIL image."""
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H)
    ctx = cairo.Context(surf)
    draw(ctx)
    buf = np.frombuffer(surf.get_data(), np.uint8).reshape(H, W, 4).copy()
    a = buf[:, :, 3:4].astype(np.float32)
    rgb_ = np.where(a > 0, buf[:, :, :3].astype(np.float32) * 255 / np.maximum(a, 1), 0)
    out = np.dstack([rgb_[:, :, 2], rgb_[:, :, 1], rgb_[:, :, 0], a[:, :, 0]]).astype(np.uint8)
    return Image.fromarray(out, "RGBA")


# ------------------------------------------------------------------ text
def text(img, xy, parts, size, style="Bold Condensed", anchor="mm", shadow=True, alpha=1.0):
    """parts: [(text, colour)] drawn as one line."""
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    f = font(size, style)
    total = sum(d.textlength(s, font=f) for s, _ in parts)
    x = xy[0] - (total / 2 if anchor[0] == "m" else (total if anchor[0] == "r" else 0))
    for s, col in parts:
        d.text((x, xy[1]), s, font=f, fill=col + (int(255 * alpha),), anchor="l" + anchor[1])
        x += d.textlength(s, font=f)
    if shadow:
        sh = Image.new("RGBA", img.size, (0, 0, 0, 0))
        sh.putalpha(layer.split()[3].filter(ImageFilter.GaussianBlur(10)).point(lambda v: int(v * 0.6)))
        img.alpha_composite(sh)
    img.alpha_composite(layer)


def card_box(img, box, col, alpha=1.0, radius=26):
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    d.rounded_rectangle(box, radius, fill=(14, 22, 52, int(235 * alpha)), outline=col + (int(255 * alpha),), width=3)
    img.alpha_composite(layer)


def watermark(img):
    text(img, (W - 50, 52), [("@MoonSpirit-Garden", (200, 210, 235))], 30, "SemiBold Condensed", "rm", False, 0.55)
