"""MoonSpirit Garden: the world of the long video, drawn with pycairo.
Nature and technology together under a huge moon: floating islands with glowing trees and waterfalls, neat
white towers and glass domes, paths of light, spacecraft, fairies and glowing animal spirits.
Every function draws at time t (seconds) so the same code animates.
"""
import math
import random

import cairo

from design import rgb

TAU = 2 * math.pi


def lerp(a, b, u):
    return a + (b - a) * u


def glow_dot(c, x, y, r, col, a=1.0):
    g = cairo.RadialGradient(x, y, 0, x, y, r)
    g.add_color_stop_rgba(0, *rgb(col)[:3], a)
    g.add_color_stop_rgba(0.35, *rgb(col)[:3], a * 0.35)
    g.add_color_stop_rgba(1, *rgb(col)[:3], 0)
    c.set_source(g)
    c.arc(x, y, r, 0, TAU)
    c.fill()


# ------------------------------------------------------------------ sky
def sky(c, W, H, t, moon=(1460, 300, 190)):
    g = cairo.LinearGradient(0, 0, 0, H)
    g.add_color_stop_rgb(0, 0.02, 0.03, 0.10)
    g.add_color_stop_rgb(0.55, 0.07, 0.07, 0.25)
    g.add_color_stop_rgb(1, 0.10, 0.20, 0.32)
    c.set_source(g)
    c.paint()
    # aurora ribbons
    for k, (col, y0, amp, sp) in enumerate((((0.2, 1.0, 0.75), 250, 60, 0.12), ((0.55, 0.4, 1.0), 330, 80, 0.09),
                                           ((0.3, 0.75, 1.0), 200, 45, 0.15))):
        for band in range(18):
            c.new_path()
            for i in range(0, W + 40, 40):
                y = y0 + amp * math.sin(i * 0.004 + t * sp * 6 + k) + 20 * math.sin(i * 0.011 - t * sp * 9) - band * 7
                (c.move_to if i == 0 else c.line_to)(i, y)
            c.set_source_rgba(*col, 0.018 * (1 - band / 18))
            c.set_line_width(26)
            c.stroke()
    rnd = random.Random(11)
    for _ in range(420):
        x, y = rnd.random() * W, rnd.random() * H * 0.75
        b = rnd.random() ** 3
        tw = 0.55 + 0.45 * math.sin(t * rnd.uniform(1.5, 4) + rnd.random() * 9)
        c.set_source_rgba(0.85, 0.9, 1.0, (0.25 + 0.75 * b) * tw)
        c.arc(x, y, 0.7 + 1.8 * b, 0, TAU)
        c.fill()
    mx, my, mr = moon
    glow_dot(c, mx, my, mr * 3.2, (200, 215, 255), 0.35)
    g = cairo.RadialGradient(mx - mr * 0.3, my - mr * 0.3, mr * 0.1, mx, my, mr)
    g.add_color_stop_rgb(0, 1.0, 0.99, 0.94)
    g.add_color_stop_rgb(1, 0.82, 0.86, 0.95)
    c.set_source(g)
    c.arc(mx, my, mr, 0, TAU)
    c.fill()
    rc = random.Random(4)
    for _ in range(9):
        a, d = rc.random() * TAU, rc.random() ** 0.7 * mr * 0.75
        cr = rc.uniform(0.06, 0.16) * mr
        c.set_source_rgba(0.62, 0.68, 0.82, 0.35)
        c.arc(mx + d * math.cos(a), my + d * math.sin(a), cr, 0, TAU)
        c.fill()


def mountains(c, W, H, base, amp, col, seed, shift=0.0):
    rnd = random.Random(seed)
    ph = [rnd.random() * TAU for _ in range(4)]
    c.new_path()
    c.move_to(0, H)
    for i in range(0, W + 21, 20):
        x = i + shift
        y = base - amp * (0.5 * math.sin(x * 0.003 + ph[0]) + 0.3 * math.sin(x * 0.007 + ph[1])
                          + 0.15 * math.sin(x * 0.017 + ph[2]) + 0.6)
        c.line_to(i, y)
    c.line_to(W, H)
    c.close_path()
    g = cairo.LinearGradient(0, base - amp, 0, H)
    g.add_color_stop_rgba(0, *col, 1)
    g.add_color_stop_rgba(1, col[0] * 0.4, col[1] * 0.4, col[2] * 0.5, 1)
    c.set_source(g)
    c.fill()


# ------------------------------------------------------------------ garden and tech
def tree(c, x, y, s, col, t):
    c.set_source_rgba(0.12, 0.08, 0.2, 1)
    c.set_line_width(6 * s)
    c.move_to(x, y)
    c.curve_to(x - 4 * s, y - 30 * s, x + 6 * s, y - 50 * s, x, y - 70 * s)
    c.stroke()
    sway = math.sin(t * 1.3 + x) * 3 * s
    for dx, dy, r in ((0, -95, 36), (-26, -78, 26), (26, -80, 28), (0, -120, 24)):
        glow_dot(c, x + dx * s + sway, y + dy * s, r * 2.0 * s, col, 0.35)
        c.set_source_rgba(*rgb(col)[:3], 0.9)
        c.arc(x + dx * s + sway, y + dy * s, r * s, 0, TAU)
        c.fill()
    # hanging lantern
    lx, ly = x + 20 * s + sway, y - 62 * s
    c.set_source_rgba(1, 0.85, 0.5, 0.9)
    c.arc(lx, ly, 5 * s, 0, TAU)
    c.fill()
    glow_dot(c, lx, ly, 24 * s, (255, 210, 120), 0.6)


def flowers(c, x0, x1, y, t, seed, cols=((120, 255, 220), (255, 140, 220), (170, 150, 255))):
    rnd = random.Random(seed)
    for _ in range(int((x1 - x0) / 9)):
        x = rnd.uniform(x0, x1)
        h = rnd.uniform(10, 34)
        col = cols[rnd.randrange(len(cols))]
        sw = math.sin(t * 2 + x * 0.05) * 3
        c.set_source_rgba(0.2, 0.5, 0.45, 0.8)
        c.set_line_width(2)
        c.move_to(x, y)
        c.line_to(x + sw, y - h)
        c.stroke()
        pulse = 0.6 + 0.4 * math.sin(t * 3 + x)
        glow_dot(c, x + sw, y - h, 12, col, 0.5 * pulse)
        c.set_source_rgba(*rgb(col)[:3], 1)
        c.arc(x + sw, y - h, 3.2, 0, TAU)
        c.fill()


def island(c, x, y, w, t, seed, grass=(60, 190, 160), bob=1.0):
    """A floating island centred at (x, y) (its grass top), width w. Returns the top y for placing things."""
    y = y + math.sin(t * 0.8 + seed) * 8 * bob
    rnd = random.Random(seed)
    # rock underside
    c.new_path()
    c.move_to(x - w / 2, y)
    n = 9
    for i in range(1, n):
        u = i / n
        depth = (math.sin(u * math.pi) ** 0.8) * w * 0.55 * rnd.uniform(0.7, 1.1)
        c.line_to(x - w / 2 + w * u + rnd.uniform(-12, 12), y + depth)
    c.line_to(x + w / 2, y)
    c.close_path()
    g = cairo.LinearGradient(0, y, 0, y + w * 0.55)
    g.add_color_stop_rgb(0, 0.28, 0.18, 0.40)
    g.add_color_stop_rgb(1, 0.08, 0.05, 0.16)
    c.set_source(g)
    c.fill()
    for _ in range(4):                                     # glowing crystals
        cx = x + rnd.uniform(-w * 0.3, w * 0.3)
        cy = y + rnd.uniform(w * 0.08, w * 0.3)
        glow_dot(c, cx, cy, 26, (140, 200, 255), 0.5 + 0.3 * math.sin(t * 2 + cx))
        c.set_source_rgba(0.7, 0.88, 1.0, 0.95)
        c.move_to(cx, cy - 12)
        c.line_to(cx + 6, cy)
        c.line_to(cx, cy + 12)
        c.line_to(cx - 6, cy)
        c.close_path()
        c.fill()
    # grass top
    c.save()
    c.translate(x, y)
    c.scale(w / 2, 18)
    c.arc(0, 0, 1, 0, TAU)
    c.restore()
    g = cairo.LinearGradient(0, y - 18, 0, y + 18)
    g.add_color_stop_rgb(0, *[v / 255 for v in grass])
    g.add_color_stop_rgb(1, grass[0] / 400, grass[1] / 400, grass[2] / 400)
    c.set_source(g)
    c.fill()
    # waterfall
    if rnd.random() < 0.7:
        wx = x + w * rnd.uniform(0.25, 0.42) * rnd.choice((-1, 1))
        g = cairo.LinearGradient(0, y, 0, y + 360)
        g.add_color_stop_rgba(0, 0.7, 0.9, 1.0, 0.75)
        g.add_color_stop_rgba(1, 0.5, 0.8, 1.0, 0.0)
        c.set_source(g)
        c.rectangle(wx - 7, y, 14, 360)
        c.fill()
        for k in range(8):
            yy = y + ((t * 200 + k * 45) % 360)
            c.set_source_rgba(1, 1, 1, 0.55 * (1 - (yy - y) / 360))
            c.rectangle(wx - 3, yy, 6, 18)
            c.fill()
        glow_dot(c, wx, y + 330, 60, (150, 210, 255), 0.12)
    return y


def tower(c, x, y, h, t, col=(120, 220, 255)):
    c.set_source_rgba(0.9, 0.93, 1.0, 1)
    c.move_to(x - 16, y)
    c.line_to(x - 8, y - h)
    c.line_to(x + 8, y - h)
    c.line_to(x + 16, y)
    c.close_path()
    c.fill()
    for k in range(3):
        yy = y - h * (0.25 + 0.25 * k)
        c.set_source_rgba(*rgb(col)[:3], 0.95)
        c.rectangle(x - 13 + k * 1.5, yy - 3, 26 - k * 3, 6)
        c.fill()
        glow_dot(c, x, yy, 30, col, 0.25)
    blink = 1.0 if (t * 1.2 + x * 0.01) % 1 < 0.5 else 0.25
    c.set_source_rgba(0.6, 0.6, 0.65, 1)
    c.set_line_width(3)
    c.move_to(x, y - h)
    c.line_to(x, y - h - 30)
    c.stroke()
    glow_dot(c, x, y - h - 32, 22, (255, 90, 90), blink)


def dome(c, x, y, r, t):
    c.save()
    c.arc(x, y, r, math.pi, TAU)
    c.close_path()
    g = cairo.LinearGradient(x - r, y - r, x + r, y)
    g.add_color_stop_rgba(0, 0.6, 0.85, 1.0, 0.35)
    g.add_color_stop_rgba(1, 0.3, 0.5, 0.9, 0.15)
    c.set_source(g)
    c.fill_preserve()
    c.set_source_rgba(0.8, 0.92, 1.0, 0.8)
    c.set_line_width(3)
    c.stroke()
    c.restore()
    for k in range(1, 4):                                  # frame lines
        a = math.pi + k * math.pi / 4
        c.set_source_rgba(0.8, 0.92, 1.0, 0.35)
        c.set_line_width(1.5)
        c.move_to(x, y)
        c.line_to(x + r * math.cos(a), y + r * math.sin(a))
        c.stroke()
    for k in range(5):                                     # plants inside
        px = x - r * 0.6 + k * r * 0.3
        glow_dot(c, px, y - 14, 18, (120, 255, 200), 0.5)
        c.set_source_rgba(0.45, 1.0, 0.8, 0.9)
        c.arc(px, y - 12, 7, 0, TAU)
        c.fill()
    # sparkle on the glass
    s = (t * 0.3) % 1
    glow_dot(c, x - r * 0.5 + s * r, y - r * 0.7, 14, (255, 255, 255), 0.6)


def light_path(c, pts, t, col=(140, 220, 255)):
    c.new_path()
    c.move_to(*pts[0])
    for i in range(1, len(pts) - 2, 3):
        c.curve_to(*pts[i], *pts[i + 1], *pts[i + 2])
    c.set_source_rgba(*rgb(col)[:3], 0.15)
    c.set_line_width(16)
    c.stroke_preserve()
    c.set_source_rgba(*rgb(col)[:3], 0.7)
    c.set_line_width(3)
    c.stroke()


def bezier_point(p0, p1, p2, p3, u):
    v = 1 - u
    return (v ** 3 * p0[0] + 3 * v * v * u * p1[0] + 3 * v * u * u * p2[0] + u ** 3 * p3[0],
            v ** 3 * p0[1] + 3 * v * v * u * p1[1] + 3 * v * u * u * p2[1] + u ** 3 * p3[1])


def spaceship(c, x, y, s, t, ang=0.0, col=(120, 220, 255)):
    c.save()
    c.translate(x, y)
    c.rotate(ang)
    c.scale(s, s)
    for k in range(14):                                     # engine trail
        glow_dot(c, -60 - k * 16, math.sin(t * 6 + k) * 2, 22 - k, col, 0.35 * (1 - k / 14))
    c.set_source_rgba(0.92, 0.94, 1.0, 1)
    c.move_to(-60, -16)
    c.curve_to(-10, -26, 40, -18, 70, 0)
    c.curve_to(40, 18, -10, 26, -60, 16)
    c.close_path()
    c.fill()
    c.set_source_rgba(*rgb(col)[:3], 1)
    c.move_to(-50, -14)
    c.line_to(-72, -34)
    c.line_to(-30, -18)
    c.close_path()
    c.fill()
    c.move_to(-50, 14)
    c.line_to(-72, 34)
    c.line_to(-30, 18)
    c.close_path()
    c.fill()
    c.set_source_rgba(0.1, 0.2, 0.45, 1)
    c.save()
    c.translate(28, -4)
    c.scale(20, 9)
    c.arc(0, 0, 1, 0, TAU)
    c.restore()
    c.fill()
    glow_dot(c, 34, -6, 14, (180, 240, 255), 0.6)
    for k in range(3):
        c.set_source_rgba(*rgb(col)[:3], 0.9 if (t * 2 + k * 0.3) % 1 < 0.6 else 0.3)
        c.arc(-20 + k * 16, 6, 3, 0, TAU)
        c.fill()
    c.restore()


def fairy(c, x, y, s, t, col=(255, 200, 250), trail=True, seed=0):
    """A tiny glowing fairy with flapping wings; leaves a sparkle trail along its recent path."""
    c.save()
    c.translate(x, y)
    c.scale(s, s)
    flap = math.sin(t * 28 + seed) * 0.5 + 0.5
    for side in (-1, 1):
        for k, (ww, hh, oy) in enumerate(((26, 15, -8), (18, 10, 6))):
            c.save()
            c.translate(side * 4, oy)
            c.rotate(side * (0.5 + 0.7 * flap) * (1 if k == 0 else 0.7))
            c.scale(ww, hh * (0.6 + 0.4 * flap))
            c.arc(side * 0.9, 0, 1, 0, TAU)
            c.restore()
            c.set_source_rgba(*[0.55 + 0.45 * v / 255 for v in col], 0.75)
            c.fill_preserve()
            c.set_source_rgba(1, 1, 1, 0.9)
            c.set_line_width(1.2)
            c.stroke()
    glow_dot(c, 0, 0, 46, col, 1.0)
    glow_dot(c, 0, 0, 16, (255, 255, 255), 0.9)
    c.set_source_rgba(1, 1, 1, 1)
    c.arc(0, -10, 5, 0, TAU)
    c.fill()
    c.save()
    c.scale(4, 10)
    c.arc(0, 0.4, 1, 0, TAU)
    c.restore()
    c.fill()
    c.restore()


def fairy_path(t, cx, cy, rx, ry, sp, ph):
    return (cx + rx * math.sin(t * sp + ph) + rx * 0.3 * math.sin(t * sp * 2.3 + ph * 2),
            cy + ry * math.sin(t * sp * 1.7 + ph) * 0.6)


def fairy_with_trail(c, t, cx, cy, rx, ry, sp, ph, s=1.0, col=(255, 200, 250)):
    for k in range(18):
        tt = t - k * 0.035
        x, y = fairy_path(tt, cx, cy, rx, ry, sp, ph)
        glow_dot(c, x, y + 6, 10 * s * (1 - k / 18), col, 0.6 * (1 - k / 18))
    x, y = fairy_path(t, cx, cy, rx, ry, sp, ph)
    fairy(c, x, y, s, t, col, seed=ph)


# ------------------------------------------------------------------ spirits (glowing animal companions)
def _spirit_fill(c, col, a=0.55):
    a = min(1.0, a * 1.35)
    c.set_source_rgba(*[0.35 + 0.65 * v for v in rgb(col)[:3]], a)
    c.fill_preserve()
    c.set_source_rgba(1, 1, 1, 0.75)
    c.set_line_width(2.2)
    c.stroke()


def spirit(c, kind, x, y, s, t, col):
    """kind: whale, hawk, fox, bear, butterfly, nightingale, koi, phoenix, hare, owl, beaver, hummingbird, stag,
    dolphin, dragon, moth, swan, lynx, parrot. Translucent, glowing, gently moving."""
    c.save()
    c.translate(x, y + math.sin(t * 1.6) * 8 * s)
    c.scale(s, s)
    glow_dot(c, 0, 0, 200, col, 0.5)
    # spark trail
    for k in range(10):
        a = t * 1.5 + k * 0.6
        glow_dot(c, -110 - k * 14 + 8 * math.sin(a), 20 * math.sin(a * 1.3), 10 - k * 0.6, col, 0.5)
    birds = {"hawk": (1.4, 0.4), "nightingale": (0.8, 0.9), "phoenix": (1.6, 0.6), "owl": (1.0, 1.4),
             "hummingbird": (0.7, 0.6), "swan": (1.3, 0.5), "parrot": (1.0, 0.8)}
    swim = {"whale": 1.6, "koi": 0.9, "dolphin": 1.2}
    quad = {"fox": (1.0, 0.7, "ears"), "bear": (1.3, 1.0, "round"), "hare": (0.8, 0.8, "long"), "stag": (1.1, 0.9, "antlers"),
            "lynx": (1.0, 0.8, "tufts"), "beaver": (1.0, 0.8, "round")}
    if kind in birds:
        span, body = birds[kind]
        flap = math.sin(t * (9 if kind == "hummingbird" else 3.5))
        for side in (-1, 1):
            c.new_path()
            c.move_to(0, -6)
            c.curve_to(side * 40 * span, -60 * span * flap - 20, side * 90 * span, -40 * span * flap - 10,
                       side * 110 * span, -20 * flap)
            c.curve_to(side * 70 * span, 0, side * 30 * span, 6, 0, 8)
            c.close_path()
            _spirit_fill(c, col, 0.45)
        c.new_path()
        c.save()
        c.scale(26 * body, 16 * body)
        c.arc(0, 0, 1, 0, TAU)
        c.restore()
        _spirit_fill(c, col, 0.7)
        c.new_path()
        c.arc(26 * body, -10 * body, 12 * body, 0, TAU)
        _spirit_fill(c, col, 0.75)
        c.move_to(36 * body, -12 * body)
        c.line_to(50 * body, -8 * body)
        c.line_to(36 * body, -4 * body)
        c.close_path()
        c.set_source_rgba(1, 0.95, 0.8, 0.9)
        c.fill()
        if kind in ("phoenix", "parrot", "swan"):                     # long tail feathers
            for k in range(3):
                c.new_path()
                c.move_to(-24, 4)
                c.curve_to(-60, 20 + k * 10, -90, 10 + k * 18 + 10 * math.sin(t * 2 + k), -130, 30 + k * 16)
                c.set_source_rgba(*rgb(col)[:3], 0.6)
                c.set_line_width(6)
                c.stroke()
        if kind == "owl":
            for dx in (-8, 8):
                c.set_source_rgba(1, 1, 0.85, 0.95)
                c.arc(26 + dx * 0.6, -12, 4, 0, TAU)
                c.fill()
        c.set_source_rgba(1, 1, 1, 1)
        c.arc(30 * body, -13 * body, 2.6, 0, TAU)
        c.fill()
    elif kind in swim:
        L = swim[kind]
        wag = math.sin(t * 2.5)
        c.new_path()
        c.move_to(80 * L, 0)
        c.curve_to(70 * L, -36 * L, -20 * L, -40 * L, -70 * L, -8 * L + wag * 6)
        c.line_to(-100 * L, -30 * L + wag * 14)
        c.line_to(-92 * L, 0 + wag * 8)
        c.line_to(-100 * L, 30 * L + wag * 14)
        c.line_to(-70 * L, 8 * L + wag * 6)
        c.curve_to(-20 * L, 36 * L, 70 * L, 30 * L, 80 * L, 0)
        c.close_path()
        _spirit_fill(c, col, 0.5)
        c.new_path()
        c.move_to(0, -30 * L)
        c.line_to(-14 * L, -54 * L)
        c.line_to(-26 * L, -28 * L)
        c.close_path()
        _spirit_fill(c, col, 0.5)
        c.set_source_rgba(1, 1, 1, 1)
        c.arc(54 * L, -8 * L, 3.2, 0, TAU)
        c.fill()
        if kind == "whale":
            for k in range(4):
                c.set_source_rgba(1, 1, 1, 0.35)
                c.set_line_width(2)
                c.move_to(-30 * L + k * 22 * L, 18 * L)
                c.line_to(-26 * L + k * 22 * L, 26 * L)
                c.stroke()
    elif kind in quad:
        L, hgt, ears = quad[kind]
        step = math.sin(t * 5)
        for k, lx in enumerate((-36, -20, 22, 38)):
            sw = step * (1 if k % 2 else -1) * 10
            c.set_source_rgba(*rgb(col)[:3], 0.55)
            c.set_line_width(9)
            c.set_line_cap(cairo.LINE_CAP_ROUND)
            c.move_to(lx * L, 0)
            c.line_to(lx * L + sw, 52 * hgt)
            c.stroke()
        c.new_path()
        c.save()
        c.scale(56 * L, 26 * hgt)
        c.arc(0, 0, 1, 0, TAU)
        c.restore()
        _spirit_fill(c, col, 0.6)
        hx, hy = 58 * L, -24 * hgt
        c.new_path()                                   # neck
        c.move_to(36 * L, -16 * hgt)
        c.line_to(hx - 6, hy - 14)
        c.line_to(hx + 6, hy + 14)
        c.line_to(44 * L, 10)
        c.close_path()
        _spirit_fill(c, col, 0.6)
        c.new_path()
        c.arc(hx, hy, 24 * hgt, 0, TAU)
        _spirit_fill(c, col, 0.7)
        c.new_path()                                   # snout
        c.move_to(hx + 14, hy - 10)
        c.line_to(hx + 44 * hgt, hy + 4)
        c.line_to(hx + 12, hy + 14)
        c.close_path()
        _spirit_fill(c, col, 0.75)
        c.new_path()
        if ears == "ears" or ears == "tufts":
            for dx in (-8, 8):
                c.move_to(hx + dx - 7, hy - 14)
                c.line_to(hx + dx, hy - 40)
                c.line_to(hx + dx + 7, hy - 14)
            _spirit_fill(c, col, 0.7)
        elif ears == "long":
            for dx in (-6, 8):
                c.save()
                c.translate(hx + dx, hy - 34)
                c.scale(5, 22)
                c.arc(0, 0, 1, 0, TAU)
                c.restore()
            _spirit_fill(c, col, 0.7)
        elif ears == "round":
            for dx in (-12, 12):
                c.new_sub_path()
                c.arc(hx + dx, hy - 18, 7, 0, TAU)
            _spirit_fill(c, col, 0.7)
        elif ears == "antlers":
            c.set_source_rgba(1, 1, 1, 0.8)
            c.set_line_width(3)
            for side in (-1, 1):
                c.move_to(hx + side * 6, hy - 16)
                c.line_to(hx + side * 18, hy - 50)
                c.move_to(hx + side * 12, hy - 34)
                c.line_to(hx + side * 30, hy - 40)
                c.move_to(hx + side * 16, hy - 44)
                c.line_to(hx + side * 6, hy - 62)
            c.stroke()
        tail = {"fox": 1.0, "beaver": 0.8}.get(kind, 0.45)
        c.new_path()
        c.move_to(-54 * L, -4)
        c.curve_to(-90 * L, -30 * tail + step * 6, -120 * L * tail, -10, -100 * L * tail, 14)
        c.curve_to(-80 * L, 10, -60 * L, 8, -54 * L, 4)
        _spirit_fill(c, col, 0.55)
        c.set_source_rgba(1, 1, 1, 1)
        c.arc(hx + 8, hy - 4, 3, 0, TAU)
        c.fill()
    elif kind in ("butterfly", "moth"):
        flap = 0.35 + 0.65 * abs(math.sin(t * 4))
        for side in (-1, 1):
            for k, (wx, wy, rx, ry) in enumerate(((44, -26, 46, 36), (34, 24, 32, 26))):
                c.new_path()
                c.save()
                c.translate(side * wx * flap, wy)
                c.scale(rx * flap, ry)
                c.arc(0, 0, 1, 0, TAU)
                c.restore()
                _spirit_fill(c, col, 0.45)
        c.new_path()
        c.save()
        c.scale(6, 34)
        c.arc(0, 0, 1, 0, TAU)
        c.restore()
        _spirit_fill(c, col, 0.9)
    elif kind == "dragon":
        c.new_path()
        pts = [(-160 + i * 20, 22 * math.sin(i * 0.6 - t * 3)) for i in range(15)]
        c.move_to(*pts[0])
        for p in pts[1:]:
            c.line_to(*p)
        c.set_source_rgba(*rgb(col)[:3], 0.6)
        c.set_line_width(22)
        c.set_line_cap(cairo.LINE_CAP_ROUND)
        c.stroke()
        hx, hy = pts[-1]
        c.new_path()
        c.save()
        c.translate(hx + 20, hy)
        c.scale(30, 18)
        c.arc(0, 0, 1, 0, TAU)
        c.restore()
        _spirit_fill(c, col, 0.75)
        c.set_source_rgba(1, 1, 1, 0.85)
        c.set_line_width(3)
        c.move_to(hx + 14, hy - 14)
        c.line_to(hx, hy - 40)
        c.move_to(hx + 26, hy - 14)
        c.line_to(hx + 22, hy - 42)
        c.stroke()
        c.set_source_rgba(1, 1, 1, 1)
        c.arc(hx + 32, hy - 4, 3, 0, TAU)
        c.fill()
    c.restore()


SPIRITS = {"Max": "whale", "Sid": "hawk", "Penny": "fox", "Bruno": "bear", "Remy": "butterfly", "Nova": "nightingale",
           "Finn": "koi", "Blaze": "phoenix", "Eddy": "hare", "Rita": "owl", "Felix": "beaver", "Paige": "hummingbird",
           "Percy": "stag", "Ana": "dolphin", "Rosa": "moth", "Will": "swan", "Fiona": "lynx", "Tara": "parrot",
           "Otto": "dragon"}


def mushroom(c, x, y, s, col, t):
    """A giant glowing mushroom for framing the foreground."""
    c.set_source_rgba(0.85, 0.85, 0.95, 0.95)
    c.move_to(x - 14 * s, y)
    c.curve_to(x - 10 * s, y - 80 * s, x - 18 * s, y - 140 * s, x - 8 * s, y - 180 * s)
    c.line_to(x + 8 * s, y - 180 * s)
    c.curve_to(x + 18 * s, y - 140 * s, x + 10 * s, y - 80 * s, x + 14 * s, y)
    c.close_path()
    c.fill()
    pulse = 0.75 + 0.25 * math.sin(t * 1.8 + x)
    glow_dot(c, x, y - 190 * s, 160 * s, col, 0.55 * pulse)
    c.save()
    c.translate(x, y - 180 * s)
    c.scale(90 * s, 46 * s)
    c.arc(0, 0, 1, math.pi, TAU)
    c.restore()
    c.set_source_rgba(*[v / 255 for v in col], 0.95)
    c.fill()
    for k in range(6):
        c.set_source_rgba(1, 1, 1, 0.8)
        c.arc(x - 60 * s + k * 24 * s, y - 196 * s - 14 * s * math.sin(k * 0.9 + 0.6), 5 * s, 0, TAU)
        c.fill()
