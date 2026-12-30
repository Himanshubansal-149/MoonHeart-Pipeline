"""Cut a spirit painting out of its white background and place it into a rendered frame.

cutout:  python spirit_cutout.py cut <in.png> <out_rgba.png>
place:   python spirit_cutout.py place <frame.png> <spirit_rgba.png> <out.png> <cx> <cy> <height_px> [glow_r,g,b]

The background is found by flood-filling near-white pixels from the image border, so pale
pixels inside the body stay solid. Around the silhouette the white is "un-mixed" so the soft
glow and loose sparkles keep their see-through falloff instead of a hard white fringe.
"""
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFilter


def cut(src, dst, white_tol=18):
    im = Image.open(src).convert("RGB")
    a = np.asarray(im).astype(np.float32) / 255.0
    near = (a.min(axis=2) > 1 - white_tol / 255.0)
    m = Image.fromarray((near * 255).astype(np.uint8), "L").copy()
    w, h = m.size
    for p in [(0, 0), (w - 1, 0), (0, h - 1), (w - 1, h - 1), (w // 2, 0), (w // 2, h - 1), (0, h // 2), (w - 1, h // 2)]:
        if m.getpixel(p) == 255:
            ImageDraw.floodfill(m, p, 128)
    bg = np.asarray(m) == 128
    # a pixel on the far side of the background: how much of it is not white
    alpha_glow = np.clip((1 - a.min(axis=2)) * 1.6, 0, 1)
    alpha = np.where(bg, alpha_glow, 1.0)
    # soften the cut line by a pixel
    al = Image.fromarray((alpha * 255).astype(np.uint8), "L").filter(ImageFilter.GaussianBlur(0.8))
    alpha = np.maximum(np.asarray(al).astype(np.float32) / 255.0, np.where(bg, 0, 0.0))
    alpha = np.where(~bg, np.maximum(alpha, 0.98), alpha)
    # un-mix white from the colour: c = a*col + (1-a)*1  ->  col = (c - (1-a)) / a
    col = np.where(alpha[..., None] > 0.02, (a - (1 - alpha[..., None])) / np.maximum(alpha[..., None], 0.02), 0)
    col = np.clip(col, 0, 1)
    out = np.dstack([col, alpha])
    ys, xs = np.where(alpha > 0.03)
    out = out[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
    Image.fromarray((out * 255).astype(np.uint8), "RGBA").save(dst)


def place(frame, spirit, dst, cx, cy, hpx, glow=(1.0, 0.55, 0.15), glow_amt=0.35):
    fr = Image.open(frame).convert("RGB")
    sp = Image.open(spirit).convert("RGBA")
    s = hpx / sp.height
    sp = sp.resize((max(1, int(sp.width * s)), int(hpx)), Image.LANCZOS)
    f = np.asarray(fr).astype(np.float32) / 255.0
    H, W = f.shape[:2]
    # warm light the spirit throws on its surroundings
    yy, xx = np.mgrid[0:H, 0:W]
    d = np.sqrt((xx - cx) ** 2 + (yy - cy) ** 2) / (hpx * 0.9)
    light = np.exp(-d * d)[..., None] * np.array(glow, np.float32) * glow_amt
    f = 1 - (1 - f) * (1 - light)                 # screen blend
    x0, y0 = int(cx - sp.width / 2), int(cy - sp.height / 2)
    s_ = np.asarray(sp).astype(np.float32) / 255.0
    rgb, al = s_[..., :3], s_[..., 3:4]
    xa, ya = max(0, x0), max(0, y0)
    xb, yb = min(W, x0 + sp.width), min(H, y0 + sp.height)
    sub = f[ya:yb, xa:xb]
    rs, als = rgb[ya - y0:yb - y0, xa - x0:xb - x0], al[ya - y0:yb - y0, xa - x0:xb - x0]
    f[ya:yb, xa:xb] = sub * (1 - als) + rs * als
    # a little bloom from the spirit itself so it glows like the rest of the frame
    lay = np.zeros_like(f)
    lay[ya:yb, xa:xb] = rs * als
    b = Image.fromarray((np.clip(lay, 0, 1) * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(hpx * 0.06))
    f = 1 - (1 - f) * (1 - np.asarray(b).astype(np.float32) / 255.0 * 0.45)
    Image.fromarray((np.clip(f, 0, 1) * 255).astype(np.uint8)).save(dst)


if __name__ == "__main__":
    if sys.argv[1] == "cut":
        cut(sys.argv[2], sys.argv[3])
    else:
        g = tuple(float(v) for v in sys.argv[8].split(",")) if len(sys.argv) > 8 else (1.0, 0.55, 0.15)
        place(sys.argv[2], sys.argv[3], sys.argv[4], float(sys.argv[5]), float(sys.argv[6]), float(sys.argv[7]), g)
