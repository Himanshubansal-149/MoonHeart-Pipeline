"""Blaze's fire spirit, painted in code (style guide: owner's image pict/allspirits/).

A posable 2D character: flame hair in three nested layers, big amber anime eyes, open smile, blush,
a glowing body that becomes a curling flame tail, embers and sparkles. Every part reads a pose, so
the spirit can turn, look away, lean into flight, wave, giggle or light a lantern, and its flames
flicker with time t.

python fire_spirit.py <out_dir>            -> pose sheet for review
draw(pose, t, size) -> PIL RGBA image       (used by scene compositing)
"""
import math
import random
import sys
from pathlib import Path

import cairo
import numpy as np
from PIL import Image, ImageFilter

# ---------------------------------------------------------------- palette (sampled from the style guide)
RED = (0.86, 0.17, 0.05)
ORANGE = (1.0, 0.45, 0.07)
GOLD = (1.0, 0.7, 0.14)
YELLOW = (1.0, 0.9, 0.45)
CREAM = (1.0, 0.98, 0.84)
SKIN_HI = (1.0, 0.93, 0.6)
SKIN = (1.0, 0.78, 0.32)
SKIN_EDGE = (0.98, 0.53, 0.14)
LINE = (0.78, 0.3, 0.07)
DARK = (0.3, 0.09, 0.03)


def mix(a, b, u):
    return tuple(x + (y - x) * u for x, y in zip(a, b))


def lin(ctx, x0, y0, x1, y1, stops):
    g = cairo.LinearGradient(x0, y0, x1, y1)
    for s in stops:
        g.add_color_stop_rgba(*s) if len(s) == 5 else g.add_color_stop_rgb(*s)
    return g


def rad(ctx, cx, cy, r, stops, fx=None, fy=None):
    g = cairo.RadialGradient(cx if fx is None else fx, cy if fy is None else fy, 0, cx, cy, r)
    for s in stops:
        g.add_color_stop_rgba(*s) if len(s) == 5 else g.add_color_stop_rgb(*s)
    return g


def ellipse(ctx, cx, cy, rx, ry):
    ctx.save()
    ctx.translate(cx, cy)
    ctx.scale(max(rx, 0.01), max(ry, 0.01))
    ctx.arc(0, 0, 1, 0, 2 * math.pi)
    ctx.restore()


def smooth_path(ctx, pts, closed=True, move=True):
    """Catmull-Rom through pts as bezier curves."""
    n = len(pts)
    if move:
        ctx.move_to(*pts[0])
    rng = range(n if closed else n - 1)
    for i in rng:
        p0 = pts[(i - 1) % n] if closed or i > 0 else pts[i]
        p1 = pts[i]
        p2 = pts[(i + 1) % n]
        p3 = pts[(i + 2) % n] if closed or i + 2 < n else p2
        c1 = (p1[0] + (p2[0] - p0[0]) / 6, p1[1] + (p2[1] - p0[1]) / 6)
        c2 = (p2[0] - (p3[0] - p1[0]) / 6, p2[1] - (p3[1] - p1[1]) / 6)
        ctx.curve_to(*c1, *c2, *p2)
    if closed:
        ctx.close_path()


# ---------------------------------------------------------------- flames
def _lick_pts(L, W, bend, curl, wav, ph, n=26):
    """Outline of a flowing flame lick along an S-curved spine that curls at the tip (local: base at 0,0, grows up)."""
    x, y, sp = 0.0, 0.0, []
    for i in range(n + 1):
        u = i / n
        th = bend * u + curl * u ** 2.6 + wav * math.sin(u * math.pi * 1.6 + ph) * u
        sp.append((x, y, th, u))
        x += math.sin(th) * L / n
        y -= math.cos(th) * L / n
    left, right = [], []
    for x, y, th, u in sp[:-1]:
        w = W * (1 - u) ** 0.9 * (0.75 + 0.25 * math.sin(min(1.0, u * 2.5) * math.pi / 2))
        nx, ny = math.cos(th), math.sin(th)
        left.append((x - nx * w, y - ny * w))
        right.append((x + nx * w, y + ny * w))
    tip = sp[-1][:2]
    base = [(math.sin(a_) * W * 0.78, math.cos(a_) * W * 0.55) for a_ in (math.radians(60), 0.0, math.radians(-60))]
    return left + [tip] + right[::-1] + base, tip


def flame(ctx, x, y, ang, L, W, curl=0.0, alpha=1.0, layers=3, streaks=True, bend=0.0, wav=0.25, ph=0.0,
          cols=((ORANGE, RED), (GOLD, ORANGE), (CREAM, GOLD))):
    """Flowing flame lick: red outside, orange middle, yellow-white core, soft light streak."""
    ctx.save()
    ctx.translate(x, y)
    ctx.rotate(ang)
    for i, (sc, (cb, ct)) in enumerate(zip((1.0, 0.7, 0.42)[:layers], cols)):
        pts, tip = _lick_pts(L * sc, W * (0.72 + 0.28 * sc), bend, curl * 2.2, wav, ph)
        ctx.save()
        ctx.translate(0, W * 0.12 * i)
        smooth_path(ctx, pts)
        ctx.set_source(lin(ctx, 0, W * 0.5, tip[0], tip[1],
                           [(0, *cb, alpha), (0.55, *mix(cb, ct, 0.55), alpha * 0.97), (1, *ct, alpha * 0.9)]))
        ctx.fill()
        ctx.restore()
    if streaks and L > 50:
        pts, tip = _lick_pts(L * 0.8, W * 0.3, bend, curl * 2.2, wav, ph, n=12)
        mid = pts[:13]
        ctx.move_to(*mid[1])
        for q in mid[2:]:
            ctx.line_to(*q)
        ctx.set_source_rgba(*YELLOW, 0.3 * alpha)
        ctx.set_line_width(max(1.5, W * 0.09))
        ctx.set_line_cap(cairo.LINE_CAP_ROUND)
        ctx.stroke()
    ctx.restore()


def star4(ctx, x, y, r, alpha=1.0, col=CREAM):
    ctx.save()
    ctx.translate(x, y)
    ctx.move_to(0, -r)
    for k in range(4):
        a1 = math.pi / 2 * k
        a2 = a1 + math.pi / 2
        ctx.curve_to(r * 0.12 * math.sin(a1 + 0.8), -r * 0.12 * math.cos(a1 + 0.8),
                     r * 0.12 * math.sin(a2 - 0.8), -r * 0.12 * math.cos(a2 - 0.8),
                     r * math.sin(a2), -r * math.cos(a2))
    ctx.close_path()
    ctx.set_source(rad(ctx, 0, 0, r, [(0, 1, 1, 1, alpha), (0.5, *col, alpha * 0.9), (1, *GOLD, alpha * 0.4)]))
    ctx.fill()
    ctx.restore()


# ---------------------------------------------------------------- face parts
def eye(ctx, cx, cy, w, h, gx, gy, sq, blink, side):
    if blink > 0.8:                                  # happy closed eye ^
        ctx.set_line_cap(cairo.LINE_CAP_ROUND)
        ctx.move_to(cx - w * sq, cy + h * 0.15)
        ctx.curve_to(cx - w * 0.5 * sq, cy - h * 0.55, cx + w * 0.5 * sq, cy - h * 0.55, cx + w * sq, cy + h * 0.15)
        ctx.set_source_rgb(*DARK)
        ctx.set_line_width(w * 0.2)
        ctx.stroke()
        return
    hh = h * (1 - blink)
    ctx.save()
    ellipse(ctx, cx, cy, w * sq, hh)
    ctx.clip()
    ellipse(ctx, cx, cy, w * sq, hh)
    ctx.set_source_rgb(1.0, 0.98, 0.95)
    ctx.fill()
    ix, iy = cx + gx * w * 0.28 * sq, cy + gy * h * 0.14
    ellipse(ctx, ix, iy + h * 0.03, w * 0.97 * sq, h * 1.0)
    ctx.set_source(rad(ctx, ix, iy + h * 0.5, h * 1.5, [(0, 1.0, 0.82, 0.3), (0.32, 1.0, 0.55, 0.08), (0.62, 0.62, 0.2, 0.03), (1, 0.26, 0.07, 0.02)]))
    ctx.fill()
    ellipse(ctx, ix, iy - h * 0.05, w * 0.42 * sq, h * 0.5)
    ctx.set_source_rgb(0.2, 0.05, 0.02)
    ctx.fill()
    # warm glint arc in the lower iris
    ctx.save()
    ellipse(ctx, ix, iy, w * 0.86 * sq, h * 0.92)
    ctx.clip()
    ellipse(ctx, ix, iy + h * 0.75, w * 0.7 * sq, h * 0.42)
    ctx.set_source_rgba(1.0, 0.88, 0.45, 0.75)
    ctx.fill()
    ctx.restore()
    # highlights
    ellipse(ctx, ix - w * 0.3 * sq, iy - h * 0.36, w * 0.3 * sq, h * 0.32)
    ctx.set_source_rgb(1, 1, 1)
    ctx.fill()
    ellipse(ctx, ix + w * 0.34 * sq, iy + h * 0.3, w * 0.13 * sq, h * 0.13)
    ctx.fill()
    star4(ctx, ix + w * 0.32 * sq, iy - h * 0.3, w * 0.17, 0.95)
    ctx.restore()
    # thick upper lash with a flick at the outer corner
    ctx.set_line_cap(cairo.LINE_CAP_ROUND)
    ctx.save()
    ctx.translate(cx, cy)
    ctx.scale(w * sq, hh)
    ctx.arc(0, 0, 1.0, math.radians(195), math.radians(345))
    ctx.restore()
    ctx.set_source_rgb(*DARK)
    ctx.set_line_width(w * 0.2)
    ctx.stroke()
    ox = cx + side * w * sq * 0.97
    oy = cy - hh * 0.3
    ctx.move_to(ox, oy)
    ctx.line_to(ox + side * w * 0.28 * sq, oy - h * 0.26)
    ctx.set_line_width(w * 0.13)
    ctx.stroke()
    # soft lower lid line
    ctx.save()
    ctx.translate(cx, cy)
    ctx.scale(w * sq, hh)
    ctx.arc(0, 0, 1.0, math.radians(30), math.radians(150))
    ctx.restore()
    ctx.set_source_rgba(*LINE, 0.45)
    ctx.set_line_width(w * 0.05)
    ctx.stroke()


def mouth(ctx, x, y, w, open_, smile=1.0):
    ctx.set_line_join(cairo.LINE_JOIN_ROUND)
    if open_ < 0.15:                              # closed smile
        ctx.move_to(x - w, y)
        ctx.curve_to(x - w * 0.4, y + w * 0.55 * smile, x + w * 0.4, y + w * 0.55 * smile, x + w, y)
        ctx.set_source_rgb(*DARK)
        ctx.set_line_width(w * 0.14)
        ctx.set_line_cap(cairo.LINE_CAP_ROUND)
        ctx.stroke()
        return
    h = w * 1.05 * open_
    ctx.move_to(x - w, y)
    ctx.curve_to(x - w * 0.45, y + w * 0.16, x + w * 0.45, y + w * 0.16, x + w, y)
    ctx.curve_to(x + w * 0.92, y + h * 1.2, x - w * 0.92, y + h * 1.2, x - w, y)
    ctx.close_path()
    ctx.save()
    ctx.clip_preserve()
    ctx.set_source_rgb(0.55, 0.11, 0.07)
    ctx.fill_preserve()
    ellipse(ctx, x, y + h * 0.95, w * 0.62, h * 0.45)
    ctx.set_source_rgb(1.0, 0.47, 0.45)
    ctx.fill()
    ctx.restore()
    ctx.move_to(x - w, y)
    ctx.curve_to(x - w * 0.45, y + w * 0.16, x + w * 0.45, y + w * 0.16, x + w, y)
    ctx.curve_to(x + w * 0.92, y + h * 1.2, x - w * 0.92, y + h * 1.2, x - w, y)
    ctx.close_path()
    ctx.set_source_rgb(*LINE)
    ctx.set_line_width(w * 0.09)
    ctx.stroke()


# ---------------------------------------------------------------- the character
POSES = {
    "wave": dict(lean=0.06, tilt=0.12, turn=0.35, gaze=(0.7, -0.3), arms=[(-112, 30), (100, 170)], mouth=1.0, blink=0.0, wind=0.0),
    "light": dict(lean=-0.38, tilt=-0.08, turn=-0.62, gaze=(-1.0, 0.25), arms=[(-135, 122), (-100, 150)], mouth=0.75, blink=0.0,
                  wind=0.45, hand_flame=True),
    "giggle": dict(lean=0.0, tilt=0.2, turn=0.2, gaze=(0, 0), arms=[(-70, 100), (72, 96)], mouth=1.0, blink=1.0, wind=0.0),
    "zoom": dict(lean=-0.72, tilt=-0.05, turn=-0.8, gaze=(-1.0, 0.0), arms=[(105, 180), (125, 150)], mouth=1.0, blink=0.0, wind=0.95),
    "hello": dict(lean=0.0, tilt=-0.06, turn=0.0, gaze=(0.0, 0.0), arms=[(-112, 55), (104, 168)], mouth=1.0, blink=0.0, wind=0.0),
}


def _arm(ctx, sx, sy, hx, hy, r0=33, r1=28):
    dx, dy = hx - sx, hy - sy
    L = math.hypot(dx, dy) or 1
    nx, ny = -dy / L, dx / L
    ctx.set_line_cap(cairo.LINE_CAP_ROUND)
    ctx.move_to(sx, sy)
    ctx.line_to(hx, hy)
    ctx.set_source_rgba(*LINE, 0.55)
    ctx.set_line_width(r0 * 2 + 5)
    ctx.stroke()
    ctx.move_to(sx, sy)
    ctx.line_to(hx, hy)
    ctx.set_source(lin(ctx, sx, sy, hx, hy, [(0, *SKIN), (1, *SKIN_HI)]))
    ctx.set_line_width(r0 * 2)
    ctx.stroke()
    ellipse(ctx, hx, hy, 34, 32)                   # mitten hand
    ctx.set_source(rad(ctx, hx, hy, 34, [(0, *SKIN_HI), (0.7, *SKIN), (1, *SKIN_EDGE)], fx=hx - 8, fy=hy - 8))
    ctx.fill_preserve()
    ctx.set_source_rgba(*LINE, 0.8)
    ctx.set_line_width(2.5)
    ctx.stroke()
    ux, uy = dx / L, dy / L                        # little thumb
    ellipse(ctx, hx + nx * 24 + ux * 4, hy + ny * 24 + uy * 4, 11, 11)
    ctx.set_source_rgb(*SKIN_HI)
    ctx.fill_preserve()
    ctx.set_source_rgba(*LINE, 0.7)
    ctx.set_line_width(2)
    ctx.stroke()


def paint(ctx, pose, t):
    P = dict(POSES["hello"])
    P.update(pose if isinstance(pose, dict) else POSES[pose])
    wind = P["wind"]
    rr = random.Random(7)
    fl = lambda k, sp=6.0, amt=1.0: amt * (math.sin(t * sp + k * 1.7) * 0.6 + math.sin(t * sp * 1.9 + k * 0.9) * 0.4)
    ctx.save()
    ctx.rotate(P["lean"])
    hx, hy, rx, ry = 0.0, -70.0, 150.0, 136.0
    neck = (0.0, hy + ry * 0.82)
    T = P["turn"]

    # ---------- tail: one big flowing lick curling down and to the side
    sway = 0.25 * math.sin(t * 2.2) + 0.6 * wind
    flame(ctx, 0, 205, math.pi - 0.25 + sway * 0.5, 250, 66, curl=0.45 + 0.1 * math.sin(t * 2.5), bend=-0.6, wav=0.45, ph=t * 3,
          cols=((GOLD, RED), (YELLOW, ORANGE), (CREAM, GOLD)))
    for k, (bx, by, ang, L, W) in enumerate([(-55, 200, -0.55, 80, 20), (52, 205, 0.6, 75, 18), (-20, 300, -0.9, 60, 14)]):
        flame(ctx, bx, by, ang + wind * 0.9 + 0.12 * fl(k + 20), L * (1 + 0.15 * fl(k + 30, 7)), W, 0.2 * fl(k + 40),
              bend=0.3 * fl(k + 44, 3), ph=t * 4 + k, alpha=0.95)
    # ---------- chubby bean body with a bright core
    body = [(-46, 58), (-80, 112), (-86, 172), (-64, 226), (0, 250), (64, 226), (86, 172), (80, 112), (46, 58)]
    smooth_path(ctx, body)
    ctx.set_source(rad(ctx, 0, 150, 125, [(0, *CREAM), (0.35, 1.0, 0.86, 0.4), (0.75, *GOLD), (1, *ORANGE)]))
    ctx.fill_preserve()
    ctx.set_source_rgba(*LINE, 0.55)
    ctx.set_line_width(2.5)
    ctx.stroke()
    for k in range(3):                              # living fire inside the belly
        flame(ctx, -28 + 28 * k, 235, (k - 1) * 0.3 + wind * 0.5, 110 + 10 * fl(k, 5), 24, 0.25 * fl(k + 3), bend=0.2 * fl(k + 6, 3),
              alpha=0.4, layers=2, streaks=False, cols=((YELLOW, GOLD), (CREAM, YELLOW)), ph=t * 5 + k)

    # ---------- head group
    ctx.save()
    ctx.translate(*neck)
    ctx.rotate(P["tilt"])
    ctx.translate(-neck[0], -neck[1])
    # back hair: broad flowing licks making a big soft mass around the head
    for k in range(13):
        u = -1 + 2 * k / 12
        phi = u * math.radians(122)
        bx = hx + math.sin(phi) * rx * 0.7
        by = hy - math.cos(phi) * ry * 0.7
        L = (170 + 140 * (1 - abs(u)) ** 1.3) * rr.uniform(0.88, 1.08)
        if abs(u) > 0.7:
            L *= 0.55
        side = 1 if u >= 0 else -1
        ang = phi * 0.7 + wind * 0.9 * (1 - 0.3 * abs(u)) + 0.06 * fl(k)
        flame(ctx, bx, by, ang, L * (1 + 0.2 * wind) * (1 + 0.07 * fl(k + 5, 7)), rr.uniform(68, 82),
              curl=side * rr.uniform(0.55, 0.85) + 0.1 * fl(k + 9, 4), bend=-side * rr.uniform(0.05, 0.2), wav=0.55, ph=t * 3.5 + k)
    # the big curl on top
    flame(ctx, hx + 10, hy - ry * 0.75, 0.1 + wind * 0.8 + 0.05 * fl(99), 330 * (1 + 0.06 * fl(98, 6)), 85, curl=1.1, bend=-0.35, wav=0.35,
          ph=t * 3)
    # a few licks rising off the crown for volume
    for k, (u, L) in enumerate([(-0.6, 130), (-0.2, 170), (0.25, 160), (0.62, 120)]):
        sd = 1 if u > 0 else -1
        flame(ctx, hx + u * rx, hy - ry * 0.55, u * 0.7 + wind * 0.8 + 0.08 * fl(k + 50), L * (1 + 0.1 * fl(k + 60, 8)), 46,
              curl=sd * 0.75 + 0.15 * fl(k + 70, 4), bend=-sd * 0.15, wav=0.5, ph=t * 4 + k, alpha=0.97)
    # head
    ellipse(ctx, hx, hy, rx, ry)
    ctx.set_source(rad(ctx, hx - rx * 0.12, hy + ry * 0.3, rx * 1.25,
                       [(0, *SKIN_HI), (0.55, 1.0, 0.82, 0.38), (0.85, *SKIN), (1, *SKIN_EDGE)]))
    ctx.fill_preserve()
    ctx.set_source_rgba(*LINE, 0.75)
    ctx.set_line_width(3)
    ctx.stroke()
    # hair cap with a soft wavy hairline
    hl = [(0.99, 0.12), (0.86, -0.16), (0.62, -0.42), (0.3, -0.55), (0.0, -0.5), (-0.3, -0.56), (-0.62, -0.44), (-0.86, -0.18), (-0.99, 0.12)]
    hpts = [(hx + (x_ + 0.1 * T * (1 - abs(x_))) * rx, hy + y_ * ry) for x_, y_ in hl]
    ctx.move_to(*hpts[-1])
    ctx.save()
    ctx.translate(hx, hy)
    ctx.scale(rx * 1.02, ry * 1.02)
    ctx.arc(0, 0, 1.0, math.radians(172), math.radians(368))
    ctx.restore()
    smooth_path(ctx, hpts, closed=False, move=False)
    ctx.close_path()
    ctx.set_source(lin(ctx, 0, hy - ry, 0, hy + ry * 0.1, [(0, *RED), (0.5, *ORANGE), (1, *GOLD)]))
    ctx.fill()
    # fringe: swooping strands sweeping across the forehead, tips curling at the brows
    for k, (u, ang, L, W, c) in enumerate([(-0.62, 2.55, 125, 34, 0.75), (-0.25, 2.8, 140, 38, 0.7), (0.15, -2.8, 135, 36, -0.75),
                                           (0.55, -2.55, 118, 32, -0.7)]):
        flame(ctx, hx + (u + 0.1 * T) * rx, hy - ry * 0.97, ang + 0.05 * fl(k + 80, 3), L * (1 + 0.05 * fl(k + 81, 5)), W, curl=c, bend=-c * 0.6,
              wav=0.2, ph=t * 2 + k, layers=1, cols=((mix(RED, ORANGE, 0.5), GOLD),))
    # face
    fx = hx + T * 48
    ey = hy + 30
    gx, gy = P["gaze"]
    for side in (-1, 1):
        sq = 1 - 0.28 * max(0.0, side * -T) - 0.1 * max(0.0, side * T)
        ex = fx + side * 74 * (1 - 0.18 * abs(T)) + T * 6 * side * -1
        eye(ctx, ex, ey, 54, 63, gx, gy, sq, P["blink"], side)
        ctx.set_line_cap(cairo.LINE_CAP_ROUND)       # brows
        ctx.move_to(ex - 20 * sq, ey - 86)
        ctx.curve_to(ex - 8 * sq, ey - 94, ex + 8 * sq, ey - 94, ex + 20 * sq, ey - 88)
        ctx.set_source_rgba(0.85, 0.36, 0.08, 0.9)
        ctx.set_line_width(6)
        ctx.stroke()
    for side in (-1, 1):                            # blush
        bx = fx + side * 112 * (1 - 0.15 * abs(T))
        ellipse(ctx, bx, hy + 80, 36, 20)
        ctx.set_source(rad(ctx, bx, hy + 80, 36, [(0, 1.0, 0.45, 0.42, 0.65), (1, 1.0, 0.5, 0.42, 0.0)]))
        ctx.fill()
    mouth(ctx, fx + T * 6, hy + 92, 30, P["mouth"])
    ellipse(ctx, hx - rx * 0.5, hy + ry * 0.05, 24, 13)  # cheek shine
    ctx.set_source_rgba(1, 1, 1, 0.22)
    ctx.fill()
    ctx.restore()                                    # end head group

    # ---------- short stubby arms from the body (in front)
    for side, (ax, ay) in zip((-1, 1), P["arms"]):
        _arm(ctx, side * 66, 112, ax + 3 * math.sin(t * 3 + side), ay + 3 * math.cos(t * 3 + side))
    if P.get("hand_flame"):
        hxf = (P["arms"][0][0] + P["arms"][1][0]) / 2 - 20
        hyf = min(P["arms"][0][1], P["arms"][1][1]) - 18
        flame(ctx, hxf, hyf, -0.3 + 0.1 * fl(90), 90 * (1 + 0.15 * fl(91, 9)), 24, 0.3 * fl(92), bend=-0.2, ph=t * 6, alpha=1.0)
        star4(ctx, hxf - 40, hyf - 60, 14, 0.9)
    ctx.restore()

    # ---------- embers and sparkles drifting up (world space)
    for k in range(16):
        a = k * 2.399
        u = (k * 0.618 + t * 0.18) % 1
        r = 240 + 60 * math.sin(k * 1.3)
        x = math.cos(a) * r + 40 * wind * u * 3
        y = 150 - u * 620 + math.sin(a) * 60
        s = 1 - abs(u - 0.5) * 1.6
        if s <= 0:
            continue
        flame(ctx, x, y, 0.3 * math.sin(t * 3 + k) + wind * 0.8, 34 * s + 8, 10 * s + 3, 0.4 * math.sin(t * 4 + k),
              alpha=0.95 * s, layers=2, streaks=False, ph=k)
    for k in range(7):
        a = k * 1.9 + 0.5
        tw = 0.5 + 0.5 * math.sin(t * 5 + k * 2.1)
        star4(ctx, math.cos(a) * (220 + 40 * (k % 3)), -40 + math.sin(a) * 260, 10 + 10 * tw, 0.4 + 0.6 * tw)


def draw(pose="hello", t=0.0, size=1024, glow=True):
    W = H = size
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H)
    ctx = cairo.Context(surf)
    s = size / 1024
    ctx.translate(W / 2, H * 0.52)
    ctx.scale(s, s)
    ctx.set_line_join(cairo.LINE_JOIN_ROUND)
    paint(ctx, pose, t)
    surf.flush()
    buf = np.ndarray((H, W, 4), np.uint8, surf.get_data()).copy()
    a = buf[..., 3:4].astype(np.float32)
    rgb = buf[..., [2, 1, 0]].astype(np.float32) * 255 / np.maximum(a, 1)
    img = np.dstack([np.clip(rgb, 0, 255), a]).astype(np.uint8)
    im = Image.fromarray(img, "RGBA")
    if not glow:
        return im
    al = im.split()[3]
    out = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    for r_, col, k in ((int(90 * s), (255, 150, 40), 0.35), (int(28 * s), (255, 190, 70), 0.55)):
        g = al.filter(ImageFilter.GaussianBlur(r_))
        g = g.point(lambda v, k=k: int(min(255, v * k * 1.6)))
        layer = Image.new("RGBA", (W, H), col + (0,))
        layer.putalpha(g)
        out = Image.alpha_composite(out, layer)
    return Image.alpha_composite(out, im)


if __name__ == "__main__":
    od = Path(sys.argv[1] if len(sys.argv) > 1 else "out")
    od.mkdir(parents=True, exist_ok=True)
    names = ["hello", "wave", "light", "giggle", "zoom"]
    tiles = []
    for nm in names:
        im = draw(nm, t=0.7, size=1024)
        im.save(od / f"fire_{nm}.png")
        bg = Image.new("RGBA", im.size, (42, 52, 92, 255))
        tiles.append(Image.alpha_composite(bg, im).convert("RGB").resize((560, 560), Image.LANCZOS))
    sheet = Image.new("RGB", (560 * len(tiles), 560))
    for i, tl in enumerate(tiles):
        sheet.paste(tl, (i * 560, 0))
    sheet.save(od / "fire_poses.jpg", quality=92)
