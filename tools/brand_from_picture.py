"""Make Moonheart's profile picture, banner and watermark from the owner's picture.

Run:  .venv/Scripts/python tools/brand_from_picture.py [path/to/picture.png]
Default source: pics/ (the newest image there). Writes PNGs to brand/.
Crop boxes are fractions of the source size, so a new picture of similar
layout (subject in the middle) works without changes.
"""
from __future__ import annotations

import sys
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "brand"

def source_path() -> Path:
    if len(sys.argv) > 1:
        return Path(sys.argv[1])
    pics = sorted((ROOT / "pics").glob("*.*"), key=lambda p: p.stat().st_mtime)
    if not pics:
        sys.exit("No picture found in pics/")
    return pics[-1]


def crop_frac(im: Image.Image, cx: float, cy: float, side: float) -> Image.Image:
    """Square crop centred at (cx, cy), side as a fraction of image height."""
    w, h = im.size
    s = side * h
    left = min(max(cx * w - s / 2, 0), w - s)
    top = min(max(cy * h - s / 2, 0), h - s)
    return im.crop((int(left), int(top), int(left + s), int(top + s)))


def cover(im: Image.Image, w: int, h: int) -> Image.Image:
    """Scale to fill w x h, cropping the overflow evenly."""
    k = max(w / im.width, h / im.height)
    big = im.resize((round(im.width * k), round(im.height * k)), Image.LANCZOS)
    x, y = (big.width - w) // 2, (big.height - h) // 2
    return big.crop((x, y, x + w, y + h))


def profile(src: Image.Image) -> Path:
    # Head and shoulders of the central figure; YouTube crops to a circle.
    # Tight on the face and chest: the picture shows at 98 px, so less is more.
    sq = crop_frac(src, 0.485, 0.30, 0.44)
    path = OUT / "profile_800.png"
    sq.resize((800, 800), Image.LANCZOS).save(path, optimize=True)
    return path


BANNER_W, BANNER_H = 2560, 1440
SAFE_W, SAFE_H = 1546, 423  # the centre strip every device shows (phones show only this)
# Point of the picture that must sit in the middle of that strip: between the
# hero's face and the wolf's head. Fractions of source width and height.
BANNER_FOCUS = (0.57, 0.253)


def banner(src: Image.Image) -> Path:
    """Scale and shift the art so BANNER_FOCUS lands in the centre of the
    all-devices strip, using the smallest scale that still fills the canvas.
    YouTube prints the channel name under the banner, so no text is added."""
    w, h = BANNER_W, BANNER_H
    fx, fy = BANNER_FOCUS[0] * src.width, BANNER_FOCUS[1] * src.height
    s = max(
        (w / 2) / fx, (w / 2) / (src.width - fx),
        (h / 2) / fy, (h / 2) / (src.height - fy),
    )
    big = src.resize((round(src.width * s), round(src.height * s)), Image.LANCZOS)
    left, top = round(fx * s - w / 2), round(fy * s - h / 2)
    img = big.crop((left, top, left + w, top + h))
    path = OUT / "banner_2560x1440.jpg"
    img.save(path, quality=92, optimize=True)  # JPEG keeps it well under YouTube's 6 MB

    # Preview with the phone strip outlined, for checking before upload.
    preview = img.resize((w // 2, h // 2), Image.LANCZOS)
    x0, y0 = (w - SAFE_W) // 4, (h - SAFE_H) // 4
    ImageDraw.Draw(preview).rectangle([x0, y0, x0 + SAFE_W // 2, y0 + SAFE_H // 2], outline=(255, 80, 80), width=3)
    preview.save(OUT / "banner_preview.jpg", quality=85)
    return path


def watermark(src: Image.Image) -> Path:
    size = 150
    face = crop_frac(src, 0.485, 0.24, 0.26).resize((size * 4, size * 4), Image.LANCZOS)
    mask = Image.new("L", face.size, 0)
    ImageDraw.Draw(mask).ellipse([0, 0, face.width - 1, face.height - 1], fill=255)
    out = Image.new("RGBA", face.size, (0, 0, 0, 0))
    out.paste(face, (0, 0), mask)
    path = OUT / "watermark_150.png"
    out.resize((size, size), Image.LANCZOS).save(path, optimize=True)
    return path


def main() -> None:
    src_path = source_path()
    src = Image.open(src_path).convert("RGB")
    OUT.mkdir(exist_ok=True)
    print(f"source: {src_path.name} {src.size}")
    for path in (profile(src), banner(src), watermark(src)):
        print(f"{path.relative_to(ROOT)}  {path.stat().st_size // 1024} KB")


if __name__ == "__main__":
    main()
