"""Fill every half-rendered clip with RIFE as soon as all its render chunks are done (runs until all are filled).

Clips in anim/fstep.txt render every 2nd frame. For each one, in queue order, this waits for the done markers of all
its chunks (from queue2.txt / queue3.txt), then runs `rife_review.py <clip> <frames> --auto`, which writes the
missing frames and labels into the clip folder and drops a RIFE_DONE marker. A PAUSE file stops it.
"""
import subprocess
import sys
import time
from pathlib import Path

A = Path("D:/ytp-media/work/longvid/anim")
ROOT = Path(__file__).resolve().parents[1]
PY = ROOT / ".venv/Scripts/python.exe"

half = {l.split()[0] for l in (A / "fstep.txt").read_text().splitlines() if len(l.split()) == 2 and l.split()[1] != "1"}
jobs = {}
for q in ("queue2.txt", "queue3.txt"):
    for line in (A / q).read_text().splitlines():
        b = line.split()
        if len(b) == 4 and f"anim_{b[0]}" in half:
            jobs.setdefault(b[0], {"n": int(b[3]), "keys": []})["keys"].append(f"{b[0]}_{b[1]}")

todo = [j for j in jobs if not (A / f"anim_{j}" / "RIFE_DONE").exists()]
print("clips to fill:", todo, flush=True)
while todo:
    if (ROOT / "PAUSE").exists():
        print("PAUSED", flush=True)
        sys.exit(0)
    ready = [j for j in todo if all((A / "done" / k).exists() for k in jobs[j]["keys"])]
    if not ready:
        time.sleep(120)
        continue
    j = ready[0]
    t = time.time()
    r = subprocess.run([str(PY), str(Path(__file__).parent / "rife_review.py"), f"anim_{j}", str(jobs[j]["n"]), "--auto"],
                       capture_output=True, text=True)
    ok = (A / f"anim_{j}" / "RIFE_DONE").exists()
    print(f"{j}: {'filled' if ok else 'FAILED'} in {time.time() - t:.0f}s {time.strftime('%H:%M')}", flush=True)
    if not ok:
        print(r.stdout[-800:], r.stderr[-1500:], flush=True)
        time.sleep(600)
        continue
    todo.remove(j)
print("ALL FILLED", flush=True)
