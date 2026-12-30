"""Frame-by-frame animation for the long-video scenes (town3d.py, scenes_garden.py).

The scene is built once; then for every frame the moving parts are updated and the frame is rendered:
- every bot pose recorded from B.float_pose is replayed at the new time (bob, sway, head turns, waving arms),
- fairies from spirits3d.flying_flock roam their sky loops and flap their wings,
- named props spin or swing (bell, windmill, saucers),
- the camera glides (slow push in and sideways drift, eased).
Frames are JPEG (quality 95), skipped when already on disk, so a crashed render resumes where it stopped.
Name-tag positions per frame go to labels.jsonl next to the frames.
"""
import json
import math
import time
from pathlib import Path

import bpy
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector

POSES = {}
SPIN = []          # (obj, axis_index, speed)
SWING = []         # (obj, axis_index, amplitude, speed)
ORBIT = []         # (obj, base Vector, radius, speed, phase)
CUSTOM = []        # fn(tt) for scene-specific motion
_orig_pose = None


def install(B):
    """Wrap B.float_pose so every call is remembered (last call per bot wins) and can be replayed."""
    global _orig_pose
    if _orig_pose is not None:
        return
    _orig_pose = B.float_pose
    _BM.append(B)

    def rec(rb, t, *a, **k):
        POSES[rb["root"].name] = (rb, a, k)
        return _orig_pose(rb, t, *a, **k)
    B.float_pose = rec


def _replay(tt):
    for name, (rb, a, k) in POSES.items():
        k2 = dict(k)
        arms = k2.get("arms")
        seed = k2.get("seed", 0)
        if arms:                                       # raised arms wave, others sway a little
            new = []
            for i, A in enumerate(arms):
                if A is None:
                    new.append(None)
                    continue
                fwd, out = A
                if fwd >= 2.3:
                    new.append((fwd + 0.12 * math.sin(tt * fq(3.1) + seed + i), out + 0.35 * math.sin(tt * fq(6.0) + seed * 1.7 + i)))
                else:
                    new.append((fwd + 0.06 * math.sin(tt * fq(1.9) + seed + i), out + 0.04 * math.sin(tt * fq(2.3) + seed)))
            k2["arms"] = new
        look = k2.get("look", (0.0, 0.0))
        k2["look"] = (look[0] + 0.08 * math.sin(tt * fq(0.7) + seed), look[1] + 0.03 * math.sin(tt * fq(0.9) + seed * 2))
        _orig_pose(rb, tt, *a, **k2)


_BM = []
LOOP = None        # (t_start, cycle_seconds): from t_start every flier repeats exactly once per cycle


def fq(f):
    """While a looped clip renders: the nearest rate with a whole number of turns per cycle, so sin(fq(f)*t+ph)
    repeats exactly every cycle. Otherwise f unchanged."""
    if LOOP is None:
        return f
    cs = LOOP[1]
    k = max(1, round(abs(f) * cs / (2 * math.pi)))
    return (2 * math.pi * k / cs) * (1 if f >= 0 else -1)


def lang(tt, f):
    """Angle f*tt, but from the loop start its rate is nudged to a whole number of turns per cycle (continuous)."""
    if LOOP is None or tt < LOOP[0]:
        return f * tt
    ta, cs = LOOP
    k = max(1, round(abs(f) * cs / (2 * math.pi))) * (1 if f >= 0 else -1)
    return f * ta + (2 * math.pi * k / cs) * (tt - ta)


def lterm(tt, A, f, ph, fn):
    """A*fn(f*tt+ph). From the loop start the rate becomes whole turns per cycle and the size shrinks/grows
    so the speed stays the same; value and speed are continuous at the switch."""
    if LOOP is None or tt < LOOP[0]:
        return A * fn(f * tt + ph)
    ta, cs = LOOP
    k = max(1, round(abs(f) * cs / (2 * math.pi)))
    f2 = 2 * math.pi * k / cs
    A2 = A * f / f2
    return A2 * fn(f * ta + ph + f2 * (tt - ta)) + (A - A2) * fn(f * ta + ph)


def _fly(tt):
    for o in bpy.data.objects:
        if not o.get("fly"):
            continue
        p0 = Vector(o["p0"])
        d = Vector(o["dir"])
        s = Vector(o["side"])
        rad = o["rad"]
        w = o["spd"] / max(rad, 0.1)
        a = tt * w + o["ph"]
        if LOOP is not None and tt >= LOOP[0]:  # same speed and heading, on a circle that closes once per cycle
            ta, cs = LOOP
            aa = ta * w + o["ph"]
            w2 = 2 * math.pi / cs
            r2 = o["spd"] / w2
            pa = p0 + (d * math.sin(aa) + s * (math.cos(aa) - 1.0)) * rad + Vector((0, 0, 0.25 * rad * math.sin(aa * 2.0)))
            p0 = pa - (d * math.sin(aa) + s * (math.cos(aa) - 1.0)) * r2 - Vector((0, 0, 0.25 * r2 * math.sin(aa * 2.0)))
            rad = r2
            a = aa + w2 * (tt - ta)
        o.location = p0 + (d * math.sin(a) + s * (math.cos(a) - 1.0)) * rad + Vector((0, 0, 0.25 * rad * math.sin(a * 2.0)))
        tan = d * math.cos(a) - s * math.sin(a)
        yaw = math.atan2(tan.y, tan.x) + math.pi / 2
        o.rotation_euler = (o["pitch"], o["roll"] - 0.35 * math.sin(a), yaw + (lang(tt, 3.0) if o["twirl"] else 0.0))
        for c in o.children:
            if "wing_s" in c:
                sgn = c["wing_s"]
                flap = math.sin(lang(tt, 2 * math.pi * 3.2) + o["ph"])
                c.rotation_euler.z = sgn * (0.5 + 0.45 * flap)


def update(tt):
    _replay(tt)
    _fly(tt)
    for ob, ax, sp in SPIN:
        ob.rotation_euler[ax] = tt * fq(sp)
    for ob, ax, amp, sp in SWING:
        ob.rotation_euler[ax] = amp * math.sin(tt * fq(sp))
    for ob, base, rad, sp, ph in ORBIT:
        a = tt * fq(sp) + ph
        rad = rad * sp / fq(sp)                    # looped: smaller circle at the same flying speed
        ob.location = base + Vector((math.cos(a) * rad, math.sin(a) * rad, 0.3 * math.sin(a * 2)))
    for fn in CUSTOM:
        fn(tt)


def ease(u):
    return u * u * (3 - 2 * u)


def render_clip(sc, cam, out_dir, n_frames, t0=1.0, fps=30, push=0.06, drift=0.5, lift=0.0, label_fn=None, f0=0, f1=None):
    """Render n_frames into out_dir/f_00000.jpg ... Skips frames already saved. label_fn(cam) -> list of labels."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    sc.render.image_settings.file_format = "JPEG"
    sc.render.image_settings.quality = 95
    bpy.context.view_layer.update()
    eye0 = cam.location.copy()
    fwd = (cam.matrix_world.to_3x3() @ Vector((0, 0, -1))).normalized()
    right = (cam.matrix_world.to_3x3() @ Vector((1, 0, 0))).normalized()
    focus = cam.data.dof.focus_distance if cam.data.dof.use_dof else 20.0
    tgt = eye0 + fwd * focus
    lab_path = out_dir / f"labels_{f0:05d}.jsonl"
    done = set()
    if lab_path.exists():
        for line in lab_path.read_text(encoding="utf-8").splitlines():
            try:
                done.add(json.loads(line)["f"])
            except Exception:
                pass
    f1 = n_frames if f1 is None else min(f1, n_frames)
    step = 1                                      # fstep.txt next to the clip folders: "<clip folder> <step>" renders every Nth frame
    fs = out_dir.parent / "fstep.txt"
    if fs.exists():
        for line in fs.read_text(encoding="utf-8").splitlines():
            bits = line.split()
            if len(bits) == 2 and bits[0] == out_dir.name:
                step = max(1, int(bits[1]))
    global LOOP
    cyc = 0                                       # loopclip.txt: "<clip folder> <cycle frames>" renders one cycle, then repeats it
    lc = out_dir.parent / "loopclip.txt"
    if lc.exists():
        for line in lc.read_text(encoding="utf-8").splitlines():
            bits = line.split()
            if len(bits) == 2 and bits[0] == out_dir.name:
                cyc = int(bits[1])
    if cyc:
        LOOP = (t0, cyc / fps)
        for B_ in _BM:
            B_.FQ = fq
        want = sorted(set(range(0, cyc, step)) | {cyc - 1})
        todo = [f for f in want if f0 <= f < f1 and (not (out_dir / f"f_{f:05d}.jpg").exists() or f not in done)]
    else:
        todo = [f for f in range(f0, f1, step) if not (out_dir / f"f_{f:05d}.jpg").exists() or f not in done]
    print(f"ANIM {out_dir.name}: {n_frames} frames, {len(todo)} to render", flush=True)
    import os
    if todo and os.environ.get("CULL"):           # drop scenery this clip's camera never sees
        import cull as CU
        views = []
        for u in (0.0, 0.5, 1.0):
            uu = ease(u)
            cam.location = eye0 + fwd * (focus * push * uu) + right * (drift * (uu - 0.5)) + Vector((0, 0, lift * uu))
            cam.rotation_euler = (tgt - cam.location).to_track_quat("-Z", "Y").to_euler()
            views.append(CU.snapshot(cam))
        cam.location = eye0
        CU.cull(sc, cam, views)
    for f in todo:
        tt = t0 + f / fps
        u = ease(f / max(n_frames - 1, 1)) if not cyc else 0.4 * (0.5 - 0.5 * math.cos(2 * math.pi * f / cyc))   # looped: a gentle glide in and back each cycle
        cam.location = eye0 + fwd * (focus * push * u) + right * (drift * (u - 0.5)) + Vector((0, 0, lift * u))
        cam.rotation_euler = (tgt - cam.location).to_track_quat("-Z", "Y").to_euler()
        if cam.data.dof.use_dof:
            cam.data.dof.focus_distance = (tgt - cam.location).length
        update(tt)
        bpy.context.view_layer.update()
        labs = label_fn(cam) if label_fn else []
        t_ = time.time()
        sc.render.filepath = str(out_dir / f"f_{f:05d}.jpg")
        bpy.ops.render.render(write_still=True)
        with open(lab_path, "a", encoding="utf-8") as fh:
            fh.write(json.dumps({"f": f, "labels": labs}) + "\n")
        print(f"FRAME {f} {time.time() - t_:.1f}s", flush=True)
    if cyc:
        _tile_loop(out_dir, n_frames, cyc, step)
    print("ANIM DONE", flush=True)


def _tile_loop(out_dir, n_frames, cyc, step):
    """Once the cycle's frames exist: RIFE fills the in-betweens of the cycle, then the cycle repeats to the clip's end."""
    import os
    import shutil
    import subprocess
    want = sorted(set(range(0, cyc, step)) | {cyc - 1})
    if not all((out_dir / f"f_{f:05d}.jpg").exists() for f in want):
        return
    root = Path(__file__).resolve().parents[1]
    if not (out_dir / "RIFE_DONE").exists():
        subprocess.run([str(root / ".venv/Scripts/python.exe"), str(Path(__file__).parent / "rife_review.py"), out_dir.name, str(cyc), "--auto"], check=True)
    labs = {}
    for lf in sorted(out_dir.glob("labels*.jsonl")):
        if lf.name == "labels_loop.jsonl":
            continue
        for line in lf.read_text(encoding="utf-8").splitlines():
            try:
                d = json.loads(line)
                labs[d["f"]] = d["labels"]
            except Exception:
                pass
    with open(out_dir / "labels_loop.jsonl", "w", encoding="utf-8") as fh:
        for f in range(cyc, n_frames):
            dst = out_dir / f"f_{f:05d}.jpg"
            if not dst.exists():
                try:
                    os.link(out_dir / f"f_{f % cyc:05d}.jpg", dst)     # same file on disk, no extra space
                except OSError:
                    shutil.copyfile(out_dir / f"f_{f % cyc:05d}.jpg", dst)
            fh.write(json.dumps({"f": f, "labels": labs.get(f % cyc, [])}) + "\n")
    print(f"LOOP {out_dir.name}: cycle {cyc} repeated to {n_frames}", flush=True)
