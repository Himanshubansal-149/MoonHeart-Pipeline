"""Finish the radcliffe_wave.py frames: glow, a smear and colour split while time rewinds, word-by-word titles,
the 'million years ago' counter, labels on the galaxy view, watermark and credit. Silent (music added on YouTube).

Usage: python blender/compose_radcliffe.py <frames_dir> <out.mp4>
"""
import json
import subprocess
import sys
from pathlib import Path

import imageio_ffmpeg
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

W, H, FPS = 1080, 1920, 30
FONT = "C:/Windows/Fonts/bahnschrift.ttf"
WHITE, ORANGE = (255, 255, 255), (255, 166, 52)
T_RW0, T_RW1, T_OUT = 9.0, 10.6, 20.6
O, Wt = ORANGE, WHITE
LINES = [
    (0.2, 4.2, [[("A WAVE ", Wt), ("9,000 LIGHT-YEARS", O), (" LONG", Wt)], [("RIDES RIGHT BESIDE OUR SUN", Wt)]]),
    (4.4, 6.6, [[("IT'S CALLED THE", Wt)], [("RADCLIFFE WAVE", O)]]),
    (6.7, 8.8, [[("AND IT ", Wt), ("RIPPLES", O)], [("LIKE A STADIUM WAVE", Wt)]]),
    (8.9, 10.8, [[("NOW LET'S", Wt)], [("REWIND", O), (" TIME", Wt)]]),
    (10.9, 15.4, [[("OUR SUN DRIFTS INTO", Wt)], [("ORION'S STAR NURSERY", O)]]),
    (15.6, 20.4, [[("14 MILLION", O), (" YEARS AGO", Wt)], [("WE FLEW RIGHT ", Wt), ("THROUGH IT", O)]]),
    (20.6, 24.6, [[("ITS DUST MAY HAVE", Wt)], [("RAINED DOWN ON ", Wt), ("EARTH", O)]]),
    (24.8, 29.0, [[("AND THE WAVE IS STILL", Wt)], [("RIPPLING", O), (" TODAY", Wt)]]),
    (29.2, 33.7, [[("AND WE'RE STILL RIDING", Wt)], [("RIGHT ", Wt), ("BESIDE IT", O)]]),
]
_fonts = {}


def font(size, style="Bold Condensed"):
    k = (size, style)
    if k not in _fonts:
        f = ImageFont.truetype(FONT, size)
        f.set_variation_by_name(style)
        _fonts[k] = f
    return _fonts[k]


def smooth(a, b, t):
    u = max(0.0, min(1.0, (t - a) / (b - a)))
    return u * u * (3 - 2 * u)


def bloom(a):
    img = Image.fromarray((np.clip(a, 0, 1) * 255).astype(np.uint8))
    small = img.resize((W // 4, H // 4), Image.BILINEAR)
    br = np.clip(np.asarray(small, np.float32) / 255 - 0.55, 0, 1) / 0.45
    b = Image.fromarray((br * 255).astype(np.uint8))
    g1 = np.asarray(b.filter(ImageFilter.GaussianBlur(4)).resize((W, H), Image.BILINEAR), np.float32) / 255
    g2 = np.asarray(b.filter(ImageFilter.GaussianBlur(20)).resize((W, H), Image.BILINEAR), np.float32) / 255
    out = a + g1 * 0.4 + g2 * 0.45
    return 1 - (1 - np.clip(out, 0, 3) / 3) ** 3


def words_of(lines):
    """Split each line's coloured parts into words, keeping order, for the word-by-word reveal."""
    out = []
    for parts in lines:
        row = []
        for txt, col in parts:
            for i, w in enumerate(txt.split(" ")):
                if w:
                    row.append((w, col))
        out.append(row)
    return out


def draw_titles(d, t, size=76):
    for t0, t1, lines in LINES:
        if not (t0 <= t <= t1):
            continue
        out_a = 1 - smooth(t1 - 0.25, t1, t)
        f = font(size)
        sp = d.textlength(" ", font=f)
        k = 0
        for li, row in enumerate(words_of(lines)):
            total = sum(d.textlength(w, font=f) for w, _ in row) + sp * (len(row) - 1)
            x = (W - total) / 2
            y = 205 + li * 86
            for w, col in row:
                a = smooth(t0 + k * 0.09, t0 + k * 0.09 + 0.16, t) * out_a
                k += 1
                if a > 0:
                    rise = (1 - a) * 14
                    d.text((x, y + rise), w, font=f, fill=col + (int(255 * a),),
                           stroke_width=3, stroke_fill=(0, 0, 0, int(200 * a)))
                x += d.textlength(w, font=f) + sp


def counter(d, t, myr_val):
    a = smooth(T_RW0, T_RW0 + 0.3, t) * (1 - smooth(28.4, 28.9, t))
    if a <= 0:
        return
    if t >= T_OUT:
        v = myr_val * (1 - smooth(T_OUT + 0.8, T_OUT + 6.4, t))
    else:
        v = myr_val
    big, small = font(92), font(34, "SemiBold Condensed")
    if t >= T_OUT + 6.4:
        txt = "TODAY"
        w = d.textlength(txt, font=big)
        d.text(((W - w) / 2, 1440), txt, font=big, fill=ORANGE + (int(255 * a),), stroke_width=3,
               stroke_fill=(0, 0, 0, int(200 * a)))
        return
    num = f"{max(0.0, v):.1f}"
    label = "MILLION YEARS AGO"
    wn, wl = d.textlength(num, font=big), d.textlength(label, font=small)
    x = (W - wn - 16 - wl) / 2
    d.text((x, 1440), num, font=big, fill=ORANGE + (int(255 * a),), stroke_width=3, stroke_fill=(0, 0, 0, int(200 * a)))
    d.text((x + wn + 16, 1440 + 50), label, font=small, fill=WHITE + (int(235 * a),), stroke_width=2,
           stroke_fill=(0, 0, 0, int(200 * a)))
    if T_RW0 <= t < T_RW1:                          # rewind marker
        cx, cy = W / 2, 1400
        for dx in (-26, 4):
            d.polygon([(cx + dx + 22, cy - 16), (cx + dx + 22, cy + 16), (cx + dx - 4, cy)],
                      fill=(255, 255, 255, int(220 * a)))


def labels(d, t, lab):
    a = smooth(23.2, 24.2, t) * (1 - smooth(29.4, 30.2, t))
    if a <= 0:
        return
    f = font(34, "SemiBold Condensed")
    for key, txt, off in (("wave", "RADCLIFFE WAVE", (60, -120)), ("sun", "OUR SUN", (-150, 90))):
        x, y, z = lab[key]
        if key == "wave":                           # the streak behind the Sun (the anchor saved is 55 units ahead)
            sx, sy, _ = lab["sun"]
            x, y = sx + (sx - x) * 0.9, sy + (sy - y) * 0.9
        if z <= 0:
            continue
        px, py = x * W, y * H
        tx, ty = px + off[0], py + off[1]
        d.line([(px, py), (tx, ty + 18)], fill=(255, 255, 255, int(200 * a)), width=2)
        d.ellipse([px - 5, py - 5, px + 5, py + 5], outline=(255, 255, 255, int(230 * a)), width=2)
        w = d.textlength(txt, font=f)
        lx = tx - w / 2
        d.text((lx, ty - 20), txt, font=f, fill=WHITE + (int(255 * a),), stroke_width=2,
               stroke_fill=(0, 0, 0, int(200 * a)))


def overlay(t, lab):
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    draw_titles(d, t)
    counter(d, t, lab["myr"])
    labels(d, t, lab)
    sh = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    sh.putalpha(layer.split()[3].filter(ImageFilter.GaussianBlur(8)).point(lambda v: int(v * 0.5)))
    sh.alpha_composite(layer)
    d2 = ImageDraw.Draw(sh)
    wm = "@MoonSpirit-Garden"
    fw = font(28, "SemiBold Condensed")
    d2.text((W - 40 - d2.textlength(wm, font=fw), 70), wm, font=fw, fill=(255, 255, 255, 120))
    cr = "Galaxy map: N. Risinger after NASA/JPL-Caltech/R. Hurt  ·  illustration, not to scale  ·  wave height exaggerated"
    fc = font(19, "SemiLight Condensed")
    d2.text(((W - d2.textlength(cr, font=fc)) / 2, H - 120), cr, font=fc, fill=(255, 255, 255, 105))
    return sh


def main(frames, out):
    files = sorted(frames.glob("f*.png"))
    ff = imageio_ffmpeg.get_ffmpeg_exe()
    out.parent.mkdir(parents=True, exist_ok=True)
    p = subprocess.Popen([ff, "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
                          "-c:v", "libx264", "-preset", "slow", "-crf", "16", "-pix_fmt", "yuv420p",
                          "-movflags", "+faststart", str(out)], stdin=subprocess.PIPE, stderr=subprocess.DEVNULL)
    recent = []
    for i, f in enumerate(files):
        t = i / FPS
        lab = json.loads(f.with_suffix(".json").read_text())
        a = np.asarray(Image.open(f).convert("RGB"), np.float32) / 255
        recent = (recent + [a])[-4:]
        rw = smooth(T_RW0, T_RW0 + 0.25, t) * (1 - smooth(T_RW1 - 0.25, T_RW1, t))
        if rw > 0:                                  # rewind: smear and a slight colour split
            w = np.array([0.15, 0.2, 0.25, 0.4][-len(recent):])
            a = sum(x * k for x, k in zip(recent, w / w.sum())) * rw + a * (1 - rw)
            s = int(6 * rw)
            if s:
                a = a.copy()
                a[:, s:, 0] = a[:, :-s, 0]
                a[:, :-s, 2] = a[:, s:, 2]
        img = Image.fromarray((bloom(a) * 255).astype(np.uint8)).convert("RGBA")
        img.alpha_composite(overlay(t, lab))
        p.stdin.write(img.convert("RGB").tobytes())
        if i % 120 == 0:
            print("composed", i, flush=True)
    p.stdin.close()
    p.wait()
    print("wrote", out)


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
