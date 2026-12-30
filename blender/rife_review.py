"""RIFE test: a clip rendered at every 2nd frame -> full 30 fps by frame interpolation, kept in a separate review folder.

usage: rife_review.py <clip folder name> <frames> <real odd frame,...>
  e.g. rife_review.py anim_w08 2150 301,1001,1701
- even frames come straight from the render; odd frames are drawn by RIFE (rife-v4.6) between their neighbours
- name tags for odd frames are the average of the neighbours' tag positions
- the real odd frames that were rendered for checking are compared with RIFE's versions (numbers + crops)
- review folder: <clip>_rife/, review video: D:/ytp-media/preview/<clip>_rife_review.mp4
Nothing in the original clip folder is changed.
"""
import json
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np
from PIL import Image

A = Path("D:/ytp-media/work/longvid/anim")
EXE = Path("D:/ytp-media/tools/rife/rife-ncnn-vulkan-20221029-windows")
PY = Path(__file__).resolve().parents[1] / ".venv/Scripts/python.exe"
AUTO = "--auto" in sys.argv
argv = [a for a in sys.argv if a != "--auto"]
name, N = argv[1], int(argv[2])
checks = [int(v) for v in argv[3].split(",")] if len(argv) > 3 else []
S = A / name
R = S if AUTO else A / f"{name}_rife"
inp, outp = A / f"rife_{name}_in", A / f"rife_{name}_out"
if AUTO and (S / "RIFE_DONE").exists():          # already filled (looped clips fill their cycle while rendering)
    print("FILLED", name, "already", flush=True)
    sys.exit(0)
for d in (inp, outp, R):
    d.mkdir(exist_ok=True)

evens = list(range(0, N, 2))
for k, f in enumerate(evens):
    dst = inp / f"{k + 1:08d}.jpg"
    if not dst.exists():
        try:
            import os
            os.link(S / f"f_{f:05d}.jpg", dst)       # same file, no extra disk space
        except OSError:
            shutil.copyfile(S / f"f_{f:05d}.jpg", dst)
n_out = 2 * len(evens) - 1                       # output j sits exactly at time j/2 between the inputs
if len(list(outp.glob("*.jpg"))) < n_out:
    subprocess.run([str(EXE / "rife-ncnn-vulkan.exe"), "-i", str(inp), "-o", str(outp), "-m", str(EXE / "rife-v4.6"),
                    "-n", str(n_out), "-f", "%08d.jpg", "-g", "0", "-j", "1:1:1"], check=True)
outs = sorted(outp.glob("*.jpg"))
assert len(outs) == n_out, (len(outs), n_out)

src = {}
for f in range(N):
    if f % 2 == 0:
        p = S / f"f_{f:05d}.jpg"
        src[f] = "render"
    elif f not in checks and (S / f"f_{f:05d}.jpg").exists():   # a real render of this odd frame already exists: use it
        p = S / f"f_{f:05d}.jpg"
        src[f] = "render"
    elif f < n_out:
        p = outs[f]
        src[f] = "rife"
    else:                                       # very last odd frame has no frame after it: hold the last render
        p = S / f"f_{f - 1:05d}.jpg"
        src[f] = "hold"
    if AUTO:
        if src[f] != "render":
            shutil.copyfile(p, S / f"f_{f:05d}.jpg")
    else:
        shutil.copyfile(p, R / f"f_{f:05d}.jpg")

labs = {}
for lf in sorted(S.glob("labels*.jsonl")):
    for line in lf.read_text(encoding="utf-8").splitlines():
        try:
            d = json.loads(line)
            labs[d["f"]] = d["labels"]
        except Exception:
            pass
with open(R / ("labels_rife.jsonl" if AUTO else "labels_00000.jsonl"), "w", encoding="utf-8") as fh:
    for f in range(N):
        if AUTO and (src[f] == "render" or f in labs):
            continue
        if f % 2 == 0 or f + 1 >= N:
            L = labs.get(f if f % 2 == 0 else f - 1, [])
        else:
            a = {(x["key"], x["text"]): x for x in labs.get(f - 1, [])}   # key + text: stage labels all share key "_"
            b = {(x["key"], x["text"]): x for x in labs.get(f + 1, [])}
            L = [dict(a[k], x=(a[k]["x"] + b[k]["x"]) / 2, y=(a[k]["y"] + b[k]["y"]) / 2) for k in a if k in b]
        fh.write(json.dumps({"f": f, "labels": L}) + "\n")

rep = {"clip": name, "frames": N, "sources": {k: sum(1 for v in src.values() if v == k) for k in ("render", "rife", "hold")}, "checks": []}
tiles = []
for f in checks:
    real = np.asarray(Image.open(S / f"f_{f:05d}.jpg").convert("RGB"), np.float32)
    rif = np.asarray(Image.open(R / f"f_{f:05d}.jpg").convert("RGB"), np.float32)
    prev = np.asarray(Image.open(S / f"f_{f - 1:05d}.jpg").convert("RGB"), np.float32)
    d = np.abs(real - rif).mean(2)
    rep["checks"].append({"frame": f, "mean_diff_rife_vs_real": round(float(d.mean()), 3),
                          "pct_pixels_off_by_10": round(float((d > 10).mean() * 100), 3),
                          "mean_diff_real_vs_prev_frame": round(float(np.abs(real - prev).mean()), 3)})
    H, W = d.shape                               # crop around the worst 240x240 area
    g = d[: H // 60 * 60, : W // 60 * 60].reshape(H // 60, 60, W // 60, 60).mean((1, 3))
    r, c = np.unravel_index(g.argmax(), g.shape)
    y0, x0 = max(0, min(H - 360, r * 60 - 150)), max(0, min(W - 360, c * 60 - 150))
    tiles.append((f, Image.fromarray(real.astype(np.uint8)).crop((x0, y0, x0 + 360, y0 + 360)),
                  Image.fromarray(rif.astype(np.uint8)).crop((x0, y0, x0 + 360, y0 + 360))))
if tiles:
    sheet = Image.new("RGB", (730, 365 * len(tiles)), (0, 0, 0))
    for i, (f, a, b) in enumerate(tiles):
        sheet.paste(a, (0, i * 365))
        sheet.paste(b, (370, i * 365))
    sheet.save(R.parent / f"{name}_rife_check.jpg", quality=92)
(A / f"{name}_rife_report.json").write_text(json.dumps(rep, indent=1))
print(json.dumps(rep, indent=1), flush=True)

if AUTO:
    (S / "RIFE_DONE").write_text(json.dumps(rep["sources"]))
    print("FILLED", name, rep["sources"], flush=True)
    sys.exit(0)
out = f"D:/ytp-media/preview/{name}_rife_review.mp4"
subprocess.run([str(PY), str(Path(__file__).parent / "anim_encode.py"), str(R), name.replace("anim_", ""), out, "--look", "vivid"], check=True)
print("REVIEW READY", out, flush=True)
