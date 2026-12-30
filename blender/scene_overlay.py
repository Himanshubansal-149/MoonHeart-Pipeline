"""Finish a long-video scene still: approved grade + on-screen words.

python scene_overlay.py <raw.png> <out.png> <scene_no>
"""
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

sys.path.insert(0, str(Path(__file__).parent))
from grade_hero import grade

FONT = "C:/Windows/Fonts/bahnschrift.ttf"

# scene -> list of (text, size_px_at_1080, x_frac, y_frac, colour)
TEXT = {
    1: [("Welcome to the world of spirits", 92, 0.5, 0.2, (255, 248, 232)), ("MoonSpirit Garden", 58, 0.5, 0.3, (255, 214, 150))],
    4: [("Watch the full video.", 80, 0.7, 0.36, (255, 248, 232)), ("Don't skip any part.", 64, 0.7, 0.46, (255, 214, 150))],
    5: [("Go see for yourself", 84, 0.5, 0.88, (255, 248, 232))],
    6: [("A new video every day", 84, 0.5, 0.78, (255, 248, 232)), ("Subscribe and turn on notifications", 50, 0.5, 0.87, (255, 214, 150))],
}


def words(im, items):
    W, H = im.size
    k = H / 1080
    glow = Image.new("RGBA", im.size, (0, 0, 0, 0))
    top = Image.new("RGBA", im.size, (0, 0, 0, 0))
    dg, dt = ImageDraw.Draw(glow), ImageDraw.Draw(top)
    for text, size, x, y, col in items:
        f = ImageFont.truetype(FONT, int(size * k))
        f.set_variation_by_name("Bold")
        pos = (x * W, y * H)
        dg.text(pos, text, font=f, fill=(255, 150, 60, 200), anchor="mm", stroke_width=int(10 * k), stroke_fill=(255, 140, 50, 160))
        dt.text(pos, text, font=f, fill=col + (255,), anchor="mm", stroke_width=int(3 * k), stroke_fill=(120, 50, 20, 200))
    glow = glow.filter(ImageFilter.GaussianBlur(18 * k))
    out = Image.alpha_composite(im.convert("RGBA"), glow)
    return Image.alpha_composite(out, top).convert("RGB")


if __name__ == "__main__":
    raw, dst, n = sys.argv[1], sys.argv[2], int(sys.argv[3])
    tmp = dst + ".graded.png"
    grade(raw, tmp, sys.argv[4] if len(sys.argv) > 4 else "golden")
    im = Image.open(tmp)
    if n in TEXT:
        im = words(im, TEXT[n])
    im.save(dst)
    Path(tmp).unlink()
