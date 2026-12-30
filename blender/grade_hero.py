"""Finish a golden-hour render: soft bloom, warm sunset grade (teal shadows, orange highlights), vignette.
python grade_hero.py in.png out.png
"""
import sys

import numpy as np
from PIL import Image, ImageFilter


LOOKS = {
    "golden": dict(th=0.72, b1=0.45, b2=0.55, b2c=(1.0, 0.8, 0.6), sh=(0.93, 1.0, 1.06), hi=(1.08, 0.98, 0.86),
                   sat=1.18, con=1.06, glow=(0.62, 0.18, 0.12, (1.0, 0.7, 0.35))),
    "vivid": dict(th=0.8, b1=0.25, b2=0.3, b2c=(1.0, 0.85, 0.7), sh=(0.94, 1.0, 1.07), hi=(1.05, 1.0, 0.92),
                  sat=1.32, con=1.1, glow=(0.62, 0.18, 0.05, (1.0, 0.8, 0.5))),
    "moon": dict(th=0.55, b1=0.6, b2=0.75, b2c=(0.85, 0.85, 1.0), sh=(0.92, 0.98, 1.1), hi=(1.08, 1.02, 0.94),
                 sat=1.38, con=1.12, glow=(0.3, 0.15, 0.08, (0.6, 0.7, 1.0))),
}


def grade(src, dst, look="golden"):
    grade_img(Image.open(src), look).save(dst)


_MAPS = {}


def _static_maps(h, wd, look):
    """Sun haze and vignette depend only on the frame size and look: worked out once, then reused (same numbers)."""
    key = (h, wd, look)
    if key not in _MAPS:
        L = LOOKS[look]
        yy, xx = np.mgrid[0:h, 0:wd].astype(np.float32)
        gx, gy, gs, gc = L["glow"]
        sx, sy = wd * gx, h * gy
        d = np.hypot((xx - sx) / wd, (yy - sy) / wd)
        haze = (np.exp(-(d / 0.35) ** 2) * gs)[..., None] * np.array(gc, np.float32)
        v = np.hypot((xx - wd / 2) / (wd / 2), (yy - h / 2) / (h / 2))
        vig = (1 - 0.22 * np.clip(v - 0.55, 0, 1) ** 1.5)[..., None]
        _MAPS[key] = (haze, vig)
    return _MAPS[key]


def grade_img(im, look="golden"):
    L = LOOKS[look]
    im = im.convert("RGB")
    a = np.asarray(im).astype(np.float32) / 255.0
    lum = a @ np.array([0.2126, 0.7152, 0.0722], np.float32)
    # bloom from the bright parts
    bright = np.clip((a - L["th"]) / (1 - L["th"]), 0, 1) * a
    b = Image.fromarray((bright * 255).astype(np.uint8))
    w = im.width
    g1 = np.asarray(b.filter(ImageFilter.GaussianBlur(w / 160))).astype(np.float32) / 255
    g2 = np.asarray(b.filter(ImageFilter.GaussianBlur(w / 45))).astype(np.float32) / 255
    a = a + L["b1"] * g1 + L["b2"] * g2 * np.array(L["b2c"], np.float32)
    # split tone
    l = lum[..., None]
    shadow = np.array(L["sh"], np.float32)
    high = np.array(L["hi"], np.float32)
    a = a * (shadow * (1 - l) + high * l)
    # gentle contrast and saturation
    l2 = (a @ np.array([0.2126, 0.7152, 0.0722], np.float32))[..., None]
    a = l2 + (a - l2) * L["sat"]
    a = 0.5 + (a - 0.5) * L["con"]
    # warm sun haze from the top right and vignette
    h, wd = a.shape[:2]
    haze, vig = _static_maps(h, wd, look)
    a = a + haze
    a = a * vig
    return Image.fromarray((np.clip(a, 0, 1) * 255).astype(np.uint8))


if __name__ == "__main__":
    grade(sys.argv[1], sys.argv[2])
