"""Scenes of the long video, drawn at time t: the MoonSpirit Garden world, each agent's workplace,
agent cards with their spirit, and the architecture map."""
import math
import random

import cairo
import numpy as np
from PIL import Image, ImageFilter

from design import AGENTS, BY_NAME, H, W, cairo_layer, rgb, robot
from world import (TAU, bezier_point, dome, fairy_with_trail, flowers, glow_dot, island, light_path, mountains, mushroom, sky,
                   spaceship, spirit, SPIRITS, tower, tree)


def bloom(img, strength=0.7):
    a = np.asarray(img.convert("RGB"), np.float32) / 255
    small = Image.fromarray((a * 255).astype(np.uint8)).resize((W // 4, H // 4), Image.BILINEAR)
    br = np.clip(np.asarray(small, np.float32) / 255 - 0.5, 0, 1) / 0.5
    b = Image.fromarray((br * 255).astype(np.uint8))
    g1 = np.asarray(b.filter(ImageFilter.GaussianBlur(4)).resize((W, H), Image.BILINEAR), np.float32) / 255
    g2 = np.asarray(b.filter(ImageFilter.GaussianBlur(18)).resize((W, H), Image.BILINEAR), np.float32) / 255
    out = a + (g1 * 0.4 + g2 * 0.5) * strength
    out = 1 - (1 - np.clip(out, 0, 3) / 3) ** 3
    return Image.fromarray((np.clip(out, 0, 1) * 255).astype(np.uint8)).convert("RGBA")


# ------------------------------------------------------------------ the world
def world(c, t, cam_x=0.0):
    """MoonSpirit Garden, wide. cam_x pans the layers at different speeds."""
    sky(c, W, H, t, moon=(1400 - cam_x * 0.05, 280, 180))
    mountains(c, W, H, 760, 220, (0.16, 0.14, 0.38), 1, cam_x * 0.15)
    mountains(c, W, H, 860, 170, (0.12, 0.2, 0.36), 2, cam_x * 0.3)
    # spacecraft crossing the sky
    for k, (sp, y0, s, col) in enumerate(((140, 150, 0.7, (120, 220, 255)), (95, 420, 0.5, (255, 160, 220)),
                                          (180, 250, 0.4, (170, 255, 200)))):
        x = (t * sp + k * 700 - cam_x * 0.4) % (W + 600) - 300
        spaceship(c, x, y0 + 18 * math.sin(t * 0.7 + k), s, t + k, ang=0.04 * math.sin(t + k), col=col)
    for x, y, w, sd in ((620, 300, 120, 21), (1250, 250, 100, 22), (1820, 330, 110, 23)):   # far islands
        x = x - cam_x * 0.35
        yt = island(c, x, y, w, t, sd, grass=(80, 150, 170))
        tree(c, x, yt, 0.35, (150, 230, 255), t)
    # floating islands (back to front)
    isl = [(260, 520, 300, 3), (1000, 430, 360, 5), (1680, 560, 280, 7)]
    tops = []
    for x, y, w, sd in isl:
        x = x - cam_x * 0.55
        y_top = island(c, x, y, w, t, sd)
        tops.append((x, y_top, w))
    x, y, w = tops[0]
    tree(c, x - 60, y, 0.8, (120, 255, 210), t)
    tower(c, x + 60, y, 150, t)
    x, y, w = tops[1]
    dome(c, x - 50, y, 90, t)
    tower(c, x + 110, y, 190, t, (255, 190, 120))
    tree(c, x + 30, y, 0.6, (255, 150, 230), t)
    x, y, w = tops[2]
    tree(c, x, y, 0.9, (170, 160, 255), t)
    tower(c, x - 80, y, 120, t, (160, 255, 200))
    # light bridges between islands, with packets of light moving along them
    for (x0, y0, _), (x1, y1, _) in zip(tops, tops[1:]):
        p = [(x0 + 120, y0 - 10), (x0 + 300, y0 - 140), (x1 - 300, y1 - 140), (x1 - 120, y1 - 10)]
        light_path(c, p, t)
        for k in range(3):
            u = (t * 0.25 + k / 3) % 1
            px, py = bezier_point(*p, u)
            glow_dot(c, px, py, 18, (200, 240, 255), 0.9)
    # the garden floor in front
    c.new_path()
    c.move_to(0, H)
    for i in range(0, W + 21, 20):
        c.line_to(i, 930 + 18 * math.sin((i + cam_x) * 0.004))
    c.line_to(W, H)
    c.close_path()
    g = cairo.LinearGradient(0, 900, 0, H)
    g.add_color_stop_rgb(0, 0.08, 0.28, 0.3)
    g.add_color_stop_rgb(1, 0.02, 0.07, 0.1)
    c.set_source(g)
    c.fill()
    flowers(c, 0, W, 950, t, 4)
    # a glowing path on the floor with robots walking along it
    c.set_source_rgba(0.6, 0.85, 1.0, 0.25)
    c.set_line_width(22)
    c.move_to(-50, 1010)
    c.curve_to(500, 960, 1300, 1060, W + 50, 990)
    c.stroke()
    walkers = ["Eddy", "Nova", "Finn", "Penny", "Felix"]
    for k, n in enumerate(walkers):
        u = (t * 0.035 + k / len(walkers)) % 1
        px, py = bezier_point((-50, 1010), (500, 960), (1300, 1060), (W + 50, 990), u)
        a = BY_NAME[n]
        robot(c, px, py - 62, 0.32, a[2], a[3], t=t * 1.5 + k)
    mushroom(c, 70 - cam_x * 0.9, 1080, 1.6, (120, 200, 255), t)
    mushroom(c, 1860 - cam_x * 0.9, 1080, 1.3, (255, 130, 210), t)
    mushroom(c, 1740 - cam_x * 0.9, 1080, 0.8, (170, 150, 255), t)
    # spirits and fairies in the air
    spirit(c, "whale", (t * 40) % (W + 600) - 300, 200, 0.9, t, (120, 200, 255))
    spirit(c, "phoenix", W - ((t * 70) % (W + 500)) + 250, 640, 0.55, t, (255, 120, 60))
    spirit(c, "fox", 300 + 60 * math.sin(t * 0.4), 880, 0.45, t, (255, 150, 200))
    for k in range(7):
        fairy_with_trail(c, t, 300 + k * 230, 600 + 60 * math.sin(k), 140, 90, 0.6 + 0.1 * k, k * 1.3, 0.8,
                         ((255, 200, 250), (200, 255, 230), (255, 230, 170))[k % 3])
    # a few drones hovering
    for k in range(3):
        dx, dy = 700 + k * 380, 330 + 30 * math.sin(t * 1.4 + k)
        c.set_source_rgba(0.92, 0.94, 1.0, 1)
        c.save()
        c.translate(dx, dy)
        c.scale(26, 12)
        c.arc(0, 0, 1, 0, TAU)
        c.restore()
        c.fill()
        for s_ in (-1, 1):
            c.set_source_rgba(0.8, 0.9, 1, 0.5)
            c.save()
            c.translate(dx + s_ * 30, dy - 12)
            c.scale(22 * abs(math.sin(t * 30 + k)), 3)
            c.arc(0, 0, 1, 0, TAU)
            c.restore()
            c.fill()
        glow_dot(c, dx, dy + 8, 26, (120, 220, 255), 0.7)


# ------------------------------------------------------------------ workplaces
def _room(c, t, col):
    """A round-windowed room floating in the garden: window to the moonlit sky, floor, soft light."""
    sky(c, W, H, t, moon=(1500, 260, 120))
    mountains(c, W, H, 780, 160, (0.14, 0.16, 0.36), 9)
    # the room: a big arch window frame
    c.new_path()
    c.rectangle(0, 0, W, H)
    c.move_to(260, 880)
    c.line_to(260, 360)
    c.curve_to(260, 90, 1660, 90, 1660, 360)
    c.line_to(1660, 880)
    c.close_path()
    c.set_fill_rule(cairo.FILL_RULE_EVEN_ODD)
    g = cairo.LinearGradient(0, 0, 0, H)
    g.add_color_stop_rgb(0, 0.07, 0.08, 0.2)
    g.add_color_stop_rgb(1, 0.11, 0.1, 0.26)
    c.set_source(g)
    c.fill()
    c.set_fill_rule(cairo.FILL_RULE_WINDING)
    c.set_source_rgba(*rgb(col)[:3], 0.9)
    c.set_line_width(8)
    c.move_to(260, 880)
    c.line_to(260, 360)
    c.curve_to(260, 90, 1660, 90, 1660, 360)
    c.line_to(1660, 880)
    c.stroke()
    # floor
    g = cairo.LinearGradient(0, 860, 0, H)
    g.add_color_stop_rgb(0, 0.16, 0.13, 0.32)
    g.add_color_stop_rgb(1, 0.05, 0.04, 0.12)
    c.set_source(g)
    c.rectangle(0, 860, W, H - 860)
    c.fill()
    c.set_source_rgba(*rgb(col)[:3], 0.5)
    c.set_line_width(3)
    c.move_to(0, 862)
    c.line_to(W, 862)
    c.stroke()
    flowers(c, 40, 240, 870, t, 21)
    flowers(c, 1680, 1880, 870, t, 22)
    # hanging lamps
    for x in (420, 1500):
        c.set_source_rgba(0.5, 0.5, 0.6, 1)
        c.set_line_width(2)
        c.move_to(x, 0)
        c.line_to(x, 150)
        c.stroke()
        glow_dot(c, x, 165, 90, (255, 215, 150), 0.55)
        c.set_source_rgba(1, 0.9, 0.7, 1)
        c.arc(x, 165, 12, 0, TAU)
        c.fill()


def _desk(c, x, y, w, col):
    c.set_source_rgba(0.85, 0.88, 0.98, 1)
    c.rectangle(x - w / 2, y, w, 22)
    c.fill()
    c.set_source_rgba(*rgb(col)[:3], 1)
    c.rectangle(x - w / 2, y + 22, w, 6)
    c.fill()
    c.set_source_rgba(0.3, 0.3, 0.45, 1)
    for lx in (x - w / 2 + 30, x + w / 2 - 30):
        c.rectangle(lx - 6, y + 28, 12, 120)
    c.fill()


def _screen(c, x, y, w, h, col, t, kind="chart"):
    c.set_source_rgba(0.05, 0.08, 0.18, 0.95)
    c.rectangle(x, y, w, h)
    c.fill()
    c.set_source_rgba(*rgb(col)[:3], 0.9)
    c.set_line_width(4)
    c.rectangle(x, y, w, h)
    c.stroke()
    glow_dot(c, x + w / 2, y + h / 2, max(w, h) * 0.7, col, 0.15)
    if kind == "chart":
        for i in range(8):
            hh = h * 0.2 + h * 0.6 * (0.5 + 0.5 * math.sin(i * 1.3 + t * 2))
            c.set_source_rgba(*rgb(col)[:3], 0.9)
            c.rectangle(x + 20 + i * (w - 40) / 8, y + h - 16 - hh, (w - 40) / 8 - 10, hh)
            c.fill()
    elif kind == "radar":
        cx, cy, r = x + w / 2, y + h / 2, min(w, h) * 0.42
        c.set_source_rgba(*rgb(col)[:3], 0.5)
        c.set_line_width(2)
        for k in (0.33, 0.66, 1):
            c.arc(cx, cy, r * k, 0, TAU)
            c.stroke()
        a = t * 2
        c.move_to(cx, cy)
        c.arc(cx, cy, r, a - 0.5, a)
        c.close_path()
        c.set_source_rgba(*rgb(col)[:3], 0.35)
        c.fill()
        rnd = random.Random(2)
        for _ in range(9):
            ba, bd = rnd.random() * TAU, rnd.random() * r
            ping = max(0.0, 1 - ((a - ba) % TAU) / 2)
            glow_dot(c, cx + bd * math.cos(ba), cy + bd * math.sin(ba), 14, col, 0.3 + 0.7 * ping)
    elif kind == "film":
        for i in range(5):
            fx = x + 20 + ((i * (w - 40) / 4 - t * 60) % (w - 40))
            c.set_source_rgba(*rgb(col)[:3], 0.8)
            c.rectangle(fx - 40, y + h * 0.25, 80, h * 0.5)
            c.fill()
    elif kind == "ticks":
        for i in range(6):
            ok = i != 3
            cx, cy = x + 40 + i * (w - 80) / 5, y + h / 2
            c.set_source_rgba(0.85, 0.88, 1, 0.9)
            c.rectangle(cx - 34, cy - 50, 68, 100)
            c.fill()
            c.set_line_width(6)
            if ok:
                c.set_source_rgba(0.3, 0.9, 0.5, 1)
                c.move_to(cx - 16, cy)
                c.line_to(cx - 4, cy + 14)
                c.line_to(cx + 18, cy - 16)
            else:
                c.set_source_rgba(1, 0.3, 0.35, 1)
                c.move_to(cx - 14, cy - 14)
                c.line_to(cx + 14, cy + 14)
                c.move_to(cx + 14, cy - 14)
                c.line_to(cx - 14, cy + 14)
            c.stroke()


def _planet_holo(c, x, y, r, t, col=(255, 150, 80)):
    glow_dot(c, x, y, r * 2.4, col, 0.35)
    g = cairo.RadialGradient(x - r * 0.3, y - r * 0.3, r * 0.1, x, y, r)
    g.add_color_stop_rgba(0, 1, 0.9, 0.6, 0.95)
    g.add_color_stop_rgba(1, *rgb(col)[:3], 0.7)
    c.set_source(g)
    c.arc(x, y, r, 0, TAU)
    c.fill()
    for k in range(3):                                     # orbits with little planets
        c.save()
        c.translate(x, y)
        c.scale(1, 0.32)
        c.set_source_rgba(1, 1, 1, 0.35)
        c.set_line_width(2)
        c.arc(0, 0, r * (1.6 + 0.5 * k), 0, TAU)
        c.stroke()
        c.restore()
        a = t * (1.2 - 0.3 * k) + k
        glow_dot(c, x + r * (1.6 + 0.5 * k) * math.cos(a), y + r * (1.6 + 0.5 * k) * 0.32 * math.sin(a), 18,
                 (150, 220, 255), 0.9)
    for k in range(14):                                    # scan lines (it is a hologram)
        yy = y - r + ((k * 2 * r / 14 + t * 40) % (2 * r))
        c.set_source_rgba(1, 1, 1, 0.08)
        c.rectangle(x - r, yy, 2 * r, 2)
        c.fill()


def workplace(c, name, t):
    a = BY_NAME[name]
    col = a[2]
    _room(c, t, col)
    if name == "Max":                                     # observatory: a big radar screen and a telescope dish
        _screen(c, 980, 320, 560, 420, col, t, "radar")
        c.set_source_rgba(0.85, 0.9, 1, 1)
        c.save()
        c.translate(1640, 560)
        c.rotate(-0.6 + 0.2 * math.sin(t * 0.5))
        c.scale(90, 40)
        c.arc(0, 0, 1, 0, math.pi)
        c.restore()
        c.fill()
        _desk(c, 1260, 760, 700, col)
    elif name == "Blaze":                                 # forge: a holographic solar system over an anvil-like table
        _planet_holo(c, 1220, 450, 110, t)
        c.set_source_rgba(0.3, 0.22, 0.4, 1)
        c.move_to(1000, 860)
        c.line_to(1060, 680)
        c.line_to(1380, 680)
        c.line_to(1440, 860)
        c.close_path()
        c.fill()
        for k in range(16):                               # sparks rising
            u = (t * 0.6 + k / 16) % 1
            sx = 1220 + 160 * math.sin(k * 2.1 + u * 3)
            glow_dot(c, sx, 680 - u * 300, 10, (255, 170, 80), 1 - u)
        _screen(c, 1500, 360, 220, 160, col, t, "film")
    elif name == "Rita":                                  # screening room: a wide screen of frames with ticks
        _screen(c, 880, 300, 760, 380, col, t, "ticks")
        for k in range(3):                                # cinema seats
            c.set_source_rgba(0.3, 0.25, 0.5, 1)
            c.rectangle(980 + k * 200, 760, 150, 90)
            c.fill()
            c.set_source_rgba(*rgb(col)[:3], 0.8)
            c.rectangle(980 + k * 200, 750, 150, 14)
            c.fill()
    else:
        _screen(c, 980, 320, 560, 380, col, t, "chart")
        _desk(c, 1260, 760, 700, col)
    # the spirit behind the agent, then the agent at its post
    # shelves with glowing jars and a plant
    for k in range(4):
        c.set_source_rgba(0.75, 0.78, 0.9, 1)
        c.rectangle(300, 420 + k * 110, 160, 8)
        c.fill()
        for j in range(3):
            jc = ((120, 255, 220), (255, 160, 220), (255, 220, 140))[(j + k) % 3]
            glow_dot(c, 330 + j * 50, 400 + k * 110, 26, jc, 0.6)
            c.set_source_rgba(*[v / 255 for v in jc], 0.9)
            c.rectangle(320 + j * 50, 385 + k * 110, 20, 34)
            c.fill()
    spirit(c, SPIRITS[name], 640 + 30 * math.sin(t * 0.6), 330, 1.5, t, col)
    robot(c, 640, 680, 0.85, col, a[3], t=t, mood=0.6)
    for k in range(3):
        fairy_with_trail(c, t, 700 + k * 400, 220 + k * 40, 120, 60, 0.7 + 0.1 * k, k * 2.0, 0.6)


# ------------------------------------------------------------------ the architecture map
STAGES = [("DISCOVER", ["Max", "Sid", "Penny"]), ("DESIGN", ["Bruno", "Remy"]), ("CREATE", ["Nova", "Finn", "Blaze", "Eddy"]),
          ("CHECK", ["Rita", "Felix"]), ("SHIP", ["Paige", "YOU", "Percy"])]


def architecture(c, t, reveal=1.0):
    """Five stages left to right, LEARN looping back over the top, the foundation underneath.
    reveal 0..1 builds it up from the left."""
    g = cairo.LinearGradient(0, 0, 0, H)
    g.add_color_stop_rgb(0, 0.03, 0.04, 0.12)
    g.add_color_stop_rgb(1, 0.06, 0.08, 0.2)
    c.set_source(g)
    c.paint()
    rnd = random.Random(5)
    for _ in range(200):
        c.set_source_rgba(0.8, 0.85, 1, rnd.random() * 0.5)
        c.arc(rnd.random() * W, rnd.random() * H, rnd.random() * 1.5, 0, TAU)
        c.fill()
    x0, x1, top, bot = 110, 1810, 250, 700
    sw = (x1 - x0) / len(STAGES)
    centres = []
    for i, (label, members) in enumerate(STAGES):
        vis = max(0.0, min(1.0, reveal * len(STAGES) - i))
        if vis <= 0:
            continue
        sx = x0 + i * sw + 14
        c.set_source_rgba(0.08, 0.12, 0.3, 0.85 * vis)
        _round(c, sx, top, sw - 28, bot - top, 28)
        c.fill()
        lc = BY_NAME[members[0]][2] if members[0] in BY_NAME else (255, 166, 52)
        c.set_source_rgba(*rgb(lc)[:3], 0.9 * vis)
        c.set_line_width(3)
        _round(c, sx, top, sw - 28, bot - top, 28)
        c.stroke()
        n = len(members)
        for k, m in enumerate(members):
            cy = top + 110 + k * (bot - top - 150) / max(1, n - 1) if n > 1 else (top + bot) / 2
            cx = sx + (sw - 28) / 2
            centres.append((cx, cy, m))
            if m == "YOU":
                c.set_source_rgba(1, 0.65, 0.2, 0.95 * vis)
                _round(c, cx - 105, cy - 34, 210, 68, 34)
                c.fill()
            else:
                a = BY_NAME[m]
                robot(c, cx - 22, cy - 10, 0.3 * vis, a[2], a[3], t=t + k)
    # flowing packets along the line through every agent in order
    if reveal >= 1 and len(centres) > 1:
        for (ax, ay, _), (bx, by, _) in zip(centres, centres[1:]):
            c.set_source_rgba(0.55, 0.75, 1, 0.35)
            c.set_line_width(3)
            c.move_to(ax, ay)
            c.curve_to((ax + bx) / 2, ay, (ax + bx) / 2, by, bx, by)
            c.stroke()
        L = len(centres) - 1
        for k in range(5):
            u = (t * 0.12 + k / 5) % 1
            seg = min(int(u * L), L - 1)
            v = u * L - seg
            (ax, ay, _), (bx, by, _) = centres[seg], centres[seg + 1]
            px, py = bezier_point((ax, ay), ((ax + bx) / 2, ay), ((ax + bx) / 2, by), (bx, by), v)
            glow_dot(c, px, py, 26, (255, 220, 140), 1)
        # LEARN: Ana loops back over the top
        c.set_source_rgba(0.24, 0.86, 1, 0.8)
        c.set_line_width(5)
        c.move_to(x1 - 120, top)
        c.curve_to(x1 - 200, 60, x0 + 200, 60, x0 + 120, top)
        c.stroke()
        a = BY_NAME["Ana"]
        robot(c, (x0 + x1) / 2 - 20, 120, 0.28, a[2], a[3], t=t)
        u = (t * 0.2) % 1
        px, py = bezier_point((x1 - 120, top), (x1 - 200, 60), (x0 + 200, 60), (x0 + 120, top), u)
        glow_dot(c, px, py, 26, (120, 230, 255), 1)
    # foundation
    if reveal >= 1:
        items = [("OTTO", "the heartbeat, every hour"), ("SHARED FOLDER", "+ one database line per Short"),
                 ("CLAUDE CODE", "the brain of the thinking agents"), ("SAFETY RULES", "approval, PAUSE, secrets")]
        fw = (x1 - x0) / len(items)
        for i, _ in enumerate(items):
            fx = x0 + i * fw + 14
            c.set_source_rgba(0.12, 0.1, 0.28, 0.95)
            _round(c, fx, 790, fw - 28, 170, 24)
            c.fill()
            c.set_source_rgba(1, 0.65, 0.2, 0.8)
            c.set_line_width(2)
            _round(c, fx, 790, fw - 28, 170, 24)
            c.stroke()
    return centres


def _round(c, x, y, w, h, r):
    c.new_sub_path()
    c.arc(x + w - r, y + r, r, -math.pi / 2, 0)
    c.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
    c.arc(x + r, y + h - r, r, math.pi / 2, math.pi)
    c.arc(x + r, y + r, r, math.pi, 3 * math.pi / 2)
    c.close_path()
