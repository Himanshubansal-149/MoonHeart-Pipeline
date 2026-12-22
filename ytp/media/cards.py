"""Generated visuals: text cards, diagrams and thumbnails, drawn locally with Pillow in the Moonheart palette.

Colours come from the channel banner: deep night blue to moon-blue. Font: Inter (SIL Open Font Licence).
"""
from __future__ import annotations

import hashlib
import math
import random
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

W, H = 1920, 1080
NIGHT = (4, 19, 83)        # #041353
DEEP = (11, 57, 172)       # #0b39ac
BLUE = (59, 115, 229)      # #3b73e5
MOON = (101, 173, 248)     # #65adf8
PALE = (169, 214, 249)     # #a9d6f9
WHITE = (245, 248, 255)
FONT_LICENCE = {"name": "Inter", "licence": "SIL Open Font Licence 1.1",
                "licence_url": "https://openfontlicense.org", "commercial_use": True}


class Fonts:
    def __init__(self, root: Path):
        self.path = root / "data" / "fonts" / "Inter.ttf"
        if not self.path.exists():
            raise FileNotFoundError("font missing: run `python -m ytp visuals setup`")
        self._cache: dict = {}

    def get(self, size: int, weight: str = "Regular") -> ImageFont.FreeTypeFont:
        key = (size, weight)
        if key not in self._cache:
            f = ImageFont.truetype(str(self.path), size)
            try:
                f.set_variation_by_name(weight)
            except (OSError, ValueError):
                pass
            self._cache[key] = f
        return self._cache[key]


def font_setup(root: Path) -> str:
    import urllib.request
    d = root / "data" / "fonts"
    d.mkdir(parents=True, exist_ok=True)
    if not (d / "Inter.ttf").exists():
        urllib.request.urlretrieve("https://raw.githubusercontent.com/google/fonts/main/ofl/inter/"
                                   "Inter%5Bopsz%2Cwght%5D.ttf", d / "Inter.ttf")
        urllib.request.urlretrieve("https://raw.githubusercontent.com/google/fonts/main/ofl/inter/OFL.txt",
                                   d / "Inter-OFL.txt")
    return "font ready"


# ---------------------------------------------------------------- building blocks
def background(seed: str, size=(W, H)) -> Image.Image:
    """Night-sky gradient with a quiet, deterministic star field (same scene -> same stars)."""
    w, h = size
    grad = Image.linear_gradient("L").resize((w, h)).transpose(Image.Transpose.FLIP_TOP_BOTTOM)
    img = Image.composite(Image.new("RGB", (w, h), DEEP), Image.new("RGB", (w, h), NIGHT),
                          grad.point(lambda v: int(v * 0.55)))
    rnd = random.Random(int(hashlib.md5(seed.encode()).hexdigest()[:8], 16))
    d = ImageDraw.Draw(img)
    for _ in range(int(w * h / 9000)):
        x, y, r = rnd.randrange(w), rnd.randrange(h), rnd.choice([1, 1, 1, 2, 2, 3])
        c = rnd.choice([PALE, WHITE, MOON])
        d.ellipse([x - r, y - r, x + r, y + r], fill=tuple(int(v * rnd.uniform(0.35, 0.9)) for v in c))
    sw, sh = max(1, w // 8), max(1, h // 8)       # blur small, scale up: same look, ~50x faster
    glow = Image.new("L", (sw, sh), 0)
    ImageDraw.Draw(glow).ellipse([int(sw * 0.62), int(-sh * 0.35), int(sw * 1.25), int(sh * 0.55)], fill=90)
    glow = glow.filter(ImageFilter.GaussianBlur(20)).resize((w, h), Image.Resampling.BILINEAR)
    img.paste(Image.new("RGB", (w, h), MOON), mask=glow)
    return img


def wrap(draw: ImageDraw.ImageDraw, text: str, font, max_w: int) -> list[str]:
    lines, cur = [], ""
    for word in text.split():
        trial = (cur + " " + word).strip()
        if draw.textlength(trial, font=font) <= max_w or not cur:
            cur = trial
        else:
            lines.append(cur)
            cur = word
    return lines + ([cur] if cur else [])


def fit(draw, text: str, fonts: Fonts, max_w: int, max_h: int, start: int, weight="Bold", min_size=28):
    """Largest font size at which the wrapped text fits the box."""
    size = start
    while size > min_size:
        f = fonts.get(size, weight)
        lines = wrap(draw, text, f, max_w)
        if len(lines) * size * 1.22 <= max_h and all(draw.textlength(l, font=f) <= max_w for l in lines):
            return f, lines
        size -= 4
    f = fonts.get(min_size, weight)
    return f, wrap(draw, text, f, max_w)


def text_block(draw, xy, lines, font, fill, anchor_center=True, spacing=1.22):
    x, y = xy
    size = font.size
    for i, line in enumerate(lines):
        if anchor_center:
            draw.text((x, y + i * size * spacing), line, font=font, fill=fill, anchor="ma")
        else:
            draw.text((x, y + i * size * spacing), line, font=font, fill=fill)
    return y + len(lines) * size * spacing


def rounded(draw, box, fill, r=28, outline=None, width=0):
    draw.rounded_rectangle(box, radius=r, fill=fill, outline=outline, width=width)


# ---------------------------------------------------------------- card templates
def render(shot: dict, fonts: Fonts, seed: str) -> Image.Image:
    img = background(seed)
    d = ImageDraw.Draw(img)
    k = shot["kind"]
    if k == "title_card":
        f, lines = fit(d, shot["heading"], fonts, 1500, 420, 128, "ExtraBold")
        y = text_block(d, (W // 2, H // 2 - len(lines) * f.size * 0.7), lines, f, WHITE)
        if shot.get("text"):
            f2, l2 = fit(d, shot["text"], fonts, 1300, 160, 52, "Medium")
            text_block(d, (W // 2, y + 30), l2, f2, PALE)
    elif k == "big_number":
        f, lines = fit(d, shot["number"], fonts, 1600, 330, 300, "Black")
        f2, l2 = fit(d, shot["text"], fonts, 1400, 220, 72, "SemiBold")
        block = len(lines) * f.size * 1.22 + 40 + len(l2) * f2.size * 1.22
        y = text_block(d, (W // 2, (H - block) / 2), lines, f, MOON)
        text_block(d, (W // 2, y + 40), l2, f2, WHITE)
    elif k == "text":
        rounded(d, (180, 250, W - 180, H - 250), fill=(8, 28, 100), outline=BLUE, width=3)
        f, lines = fit(d, shot["text"], fonts, 1400, 460, 84, "SemiBold")
        text_block(d, (W // 2, H // 2 - len(lines) * f.size * 0.62), lines, f, WHITE)
    elif k == "steps":
        _heading(d, shot.get("heading"), fonts)
        items = shot["items"]
        top, gap = 300, (H - 380) / len(items)
        for i, item in enumerate(items):
            y = int(top + i * gap)
            d.ellipse([220, y, 320, y + 100], fill=BLUE)
            d.text((270, y + 50), str(i + 1), font=fonts.get(56, "Bold"), fill=WHITE, anchor="mm")
            f, lines = fit(d, item, fonts, 1300, int(min(gap - 20, 150)), 60, "Medium")
            text_block(d, (370, y + 50 - len(lines) * f.size * 0.61), lines, f, WHITE, anchor_center=False)
    elif k == "compare":
        _heading(d, shot.get("heading"), fonts)
        for i, row in enumerate(shot["rows"][:2]):
            x0 = 160 + i * 860
            rounded(d, (x0, 300, x0 + 740, 880), fill=(8, 28, 100), outline=MOON if i else BLUE, width=4)
            fl, ll = fit(d, row["label"], fonts, 640, 150, 64, "SemiBold")
            text_block(d, (x0 + 370, 360), ll, fl, PALE)
            fv, lv = fit(d, row["value"], fonts, 640, 300, 120, "ExtraBold")
            text_block(d, (x0 + 370, 625 - len(lv) * fv.size * 0.61), lv, fv, WHITE)
        d.text((W // 2, 590), "vs", font=fonts.get(54, "Bold"), fill=MOON, anchor="mm")
    elif k == "scale":
        _scale(d, shot, fonts)
    else:  # image fallback: caption card
        f, lines = fit(d, shot.get("text") or shot.get("heading") or "", fonts, 1500, 400, 96, "Bold")
        text_block(d, (W // 2, H // 2 - len(lines) * f.size * 0.62), lines, f, WHITE)
    return img


def _heading(d, heading, fonts):
    if heading:
        f, lines = fit(d, heading, fonts, 1600, 150, 76, "Bold")
        text_block(d, (W // 2, 110), lines[:2], f, WHITE)


def _scale(d, shot, fonts):
    """Horizontal bars, logarithmic when values span more than 50x (so tiny and huge both show)."""
    _heading(d, shot.get("heading"), fonts)
    rows = shot["rows"]
    vals = [r["number"] for r in rows]
    log = max(vals) / min(vals) > 50
    def length(v):
        if log:
            lo, hi = math.log10(min(vals)), math.log10(max(vals))
            return 0.08 + 0.92 * ((math.log10(v) - lo) / (hi - lo) if hi > lo else 1)
        return max(0.04, v / max(vals))
    top, gap = 300, (H - 400) / len(rows)
    bar_h = int(min(90, gap * 0.5))
    for i, r in enumerate(rows):
        y = int(top + i * gap)
        d.text((160, y), r["label"], font=fonts.get(48, "SemiBold"), fill=PALE)
        x1 = 160 + int(1250 * length(r["number"]))
        d.rounded_rectangle([160, y + 64, x1, y + 64 + bar_h], radius=bar_h // 2, fill=MOON if i % 2 else BLUE)
        d.text((x1 + 30, y + 64 + bar_h // 2), r["value"], font=fonts.get(48, "Bold"), fill=WHITE, anchor="lm")
    if log:
        d.text((W - 120, H - 70), "bar lengths on a log scale", font=fonts.get(30, "Regular"), fill=PALE, anchor="rm")


# ---------------------------------------------------------------- photos and thumbnails
def cover(img: Image.Image, size=(W, H)) -> Image.Image:
    """Crop-to-fill (no stretching)."""
    img = img.convert("RGB")
    w, h = size
    s = max(w / img.width, h / img.height)
    img = img.resize((max(w, int(img.width * s + 0.5)), max(h, int(img.height * s + 0.5))), Image.Resampling.LANCZOS)
    x, y = (img.width - w) // 2, (img.height - h) // 2
    return img.crop((x, y, x + w, y + h))


def thumbnail(photo: Image.Image | None, text: str, fonts: Fonts, variant: int, seed: str) -> Image.Image:
    """1280x720, image-led, one short line of text readable on a phone."""
    w, h = 1280, 720
    base = cover(photo, (w, h)) if photo is not None else background(seed, (w, h))
    shade = Image.new("L", (w, h), 0)
    sd = ImageDraw.Draw(shade)
    if variant == 0:      # text left, darkened left side
        for x in range(w):
            sd.line([(x, 0), (x, h)], fill=int(max(0, 200 - x * 0.32)))
    else:                 # text bottom, darkened bottom band
        for y in range(h):
            sd.line([(0, y), (w, y)], fill=int(max(0, (y - h * 0.45) * 0.62)))
    base.paste(Image.new("RGB", (w, h), NIGHT), mask=shade)
    d = ImageDraw.Draw(base)
    if variant == 0:
        f, lines = fit(d, text.upper(), fonts, 640, 520, 150, "Black", 60)
        y = (h - len(lines) * f.size * 1.08) / 2
        for i, line in enumerate(lines):
            d.text((60, y + i * f.size * 1.08), line, font=f, fill=WHITE, stroke_width=6, stroke_fill=NIGHT)
    else:
        f, lines = fit(d, text.upper(), fonts, 1160, 230, 140, "Black", 60)
        y = h - 40 - len(lines) * f.size * 1.08
        for i, line in enumerate(lines):
            d.text((w // 2, y + i * f.size * 1.08), line, font=f, fill=WHITE, anchor="ma",
                   stroke_width=6, stroke_fill=NIGHT)
        d.rectangle([w // 2 - 90, h - 26, w // 2 + 90, h - 18], fill=MOON)
    return base


def save_jpeg(img: Image.Image, path: Path, max_bytes: int | None = None) -> int:
    path.parent.mkdir(parents=True, exist_ok=True)
    for q in (92, 86, 80, 72, 64):
        img.save(path, "JPEG", quality=q, optimize=True)
        if max_bytes is None or path.stat().st_size <= max_bytes:
            break
    return path.stat().st_size
