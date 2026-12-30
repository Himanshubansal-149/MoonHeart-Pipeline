"""Encode one animated clip: grade every raw frame in memory, draw the name tags (labels.jsonl) and the shot's
caption, and stream the frames into FFmpeg (no graded copies on disk).

python anim_encode.py <clip_dir> <shot> <out.mp4> [--fps 30] [--caption-in 0.6]
"""
import json
import subprocess
import sys
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).parent))
from grade_hero import grade_img  # noqa: E402
from scene_overlay import TEXT, words  # noqa: E402
from town_overlay import COL, EXTRA, ICONS, tag  # noqa: E402

FF = str(Path(__file__).resolve().parents[1] / ".venv/Lib/site-packages/imageio_ffmpeg/binaries/ffmpeg-win-x86_64-v9.0.2.exe")


def frame_image(raw, labels, shot, k_cap, look="vivid"):
    im = grade_img(Image.open(raw), look).convert("RGBA")
    k = im.height / 1080
    size = int((38 if len(labels) > 1 else 46) * k)
    for L in labels:
        if 0 <= L["x"] <= 1 and 0 <= L["y"] <= 1:
            col = tuple(L["col"]) if "col" in L else COL.get(L["key"], (255, 255, 255))
            tag(im, L["text"], L["x"] * im.width, L["y"] * im.height, col, size)
    for fn, cx, cy, hh in ICONS.get(shot, []):
        ic = Image.open("D:/ytp-media/work/longvid/scene_assets/" + fn).convert("RGBA")
        h = int(im.height * hh)
        ic = ic.resize((int(ic.width * h / ic.height), h))
        im.alpha_composite(ic, (int(cx * im.width - ic.width / 2), int(cy * im.height - h / 2)))
    im = im.convert("RGB")
    capt = TEXT.get(int(shot[1:])) if shot[0] == "g" and shot[1:].isdigit() else EXTRA.get(shot)
    if capt and k_cap > 0:
        cap = words(im, capt)
        im = Image.blend(im, cap, k_cap) if k_cap < 1 else cap
    return im


def main():
    a = sys.argv[1:]
    clip, shot, out = Path(a[0]), a[1], a[2]
    fps = int(a[a.index("--fps") + 1]) if "--fps" in a else 30
    cap_in = float(a[a.index("--caption-in") + 1]) if "--caption-in" in a else 0.6
    look = a[a.index("--look") + 1] if "--look" in a else "vivid"
    fs = clip.parent / "fstep.txt"                 # half-rendered clip: wait until RIFE has filled it in
    if fs.exists() and any(l.split()[:1] == [clip.name] and l.split()[1:2] != ["1"] for l in fs.read_text().splitlines()):
        import time
        while not (clip / "RIFE_DONE").exists():
            print(f"waiting for RIFE to fill {clip.name}", flush=True)
            time.sleep(300)
    labs = {}
    lines = []
    for lf in sorted(clip.glob("labels*.jsonl")):
        lines += lf.read_text(encoding="utf-8").splitlines()
    for line in lines:
        try:
            d = json.loads(line)
            labs[d["f"]] = d["labels"]
        except Exception:
            pass
    frames = sorted(clip.glob("f_*.jpg"))
    first = Image.open(frames[0])
    W, H = first.size
    p = subprocess.Popen([FF, "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
                          "-r", str(fps), "-i", "-", "-c:v", "libx264", "-preset", "medium", "-crf", "16",
                          "-pix_fmt", "yuv420p", out], stdin=subprocess.PIPE)
    cyc = 0                                        # looped clip: frame f shows the same picture as f % cycle
    lc = clip.parent / "loopclip.txt"
    if lc.exists():
        for l in lc.read_text().splitlines():
            if l.split()[:1] == [clip.name]:
                cyc = int(l.split()[1])
    cache = {}
    import io
    for i, fr in enumerate(frames):
        f = int(fr.stem[2:])
        t = f / fps
        k_cap = min(1.0, max(0.0, (t - cap_in) / 0.8))      # caption fades in after cap_in seconds
        key = (f % cyc, json.dumps(labs.get(f, []), sort_keys=True)) if cyc and k_cap >= 1.0 else None
        if key is not None and key in cache:       # same picture, same labels, caption fully in: reuse (lossless)
            raw = np.asarray(Image.open(io.BytesIO(cache[key])), np.uint8).tobytes()
        else:
            im = frame_image(fr, labs.get(f, []), shot, k_cap, look)
            raw = np.asarray(im, np.uint8).tobytes()
            if key is not None:
                b = io.BytesIO()
                im.save(b, "PNG", compress_level=1)
                cache[key] = b.getvalue()
        p.stdin.write(raw)
        if i % 100 == 0:
            print(f"{i}/{len(frames)}", flush=True)
    p.stdin.close()
    p.wait()
    print("encoded", out)


if __name__ == "__main__":
    main()
