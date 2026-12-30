"""Blender scene, 12 s: "The Sun doesn't pull planets... it warps space-time".

A glowing purple grid (space-time) sags into a deep funnel under the Sun; the planets roll round its walls,
each making its own little dent. Camera: side view into the funnel, up to a top-down view where the grid looks
flat, then back down below the rim to reveal how deep the funnel really is.

Run with Blender:  blender -b --factory-startup --python blender/spacetime.py -- <out_dir> [frames|a-b|all]
Planet maps and the Sun come from planets_snap36.py (NASA public domain, Solar System Scope CC BY 4.0).
"""
import math
import os
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import bpy  # noqa: E402
from mathutils import Vector  # noqa: E402

# reuse the approved planets Short's helpers (Sun, corona, neon lines, Saturn's rings, stars)
_src = (Path(__file__).parent / "planets_snap36.py").read_text(encoding="utf-8").rsplit("\nrender()", 1)[0]
_g = {"__file__": str(Path(__file__).parent / "planets_snap36.py"), "__name__": "snap36"}
exec(compile(_src, "planets_snap36.py", "exec"), _g)
for _k in ("FPS", "H", "TEX", "SSS", "emission", "link", "look_at", "planet_mat", "points_object", "reset", "sphere",
           "smooth", "sun_mat", "corona_card", "saturn_rings", "clouds_mat", "stars", "glow_mat", "hide_neon"):
    globals()[_k] = _g[_k]
from blib import glass  # noqa: E402

ARGS = sys.argv[sys.argv.index("--") + 1:]
OUT = Path(ARGS[0])
SECONDS = 12.0
FRAMES = int(FPS * SECONDS)
if len(ARGS) < 2 or ARGS[1] == "all":
    ONLY, RANGE = None, False
elif "-" in ARGS[1]:
    _a, _b = map(int, ARGS[1].split("-"))
    ONLY, RANGE = list(range(_a, _b + 1)), True
else:
    ONLY, RANGE = [int(x) for x in ARGS[1].split(",")], False

EXT, STEP, SUB = 15.0, 0.5, 0.125      # grid half-size, line spacing, point spacing along a line
DEPTH, A, POW = 9.0, 1.2, 1.6          # the funnel: z = -DEPTH * (A / sqrt(r^2 + A^2))^POW
R_SUN = 0.75
# name, orbit radius, size, texture, start angle
PLANETS = [
    ("mercury", 2.2, 0.22, "mercury.png", 0.3),
    ("venus", 3.0, 0.36, SSS + "2k_venus_atmosphere.jpg", 2.1),
    ("earth", 4.0, 0.4, SSS + "2k_earth_daymap.jpg", 4.0),
    ("mars", 5.0, 0.3, "mars.jpg", 5.5),
    ("jupiter", 7.0, 0.9, "jupiter.jpg", 1.2),
    ("saturn", 9.0, 0.75, SSS + "2k_saturn.jpg", 3.3),
    ("uranus", 11.0, 0.5, SSS + "2k_uranus.jpg", 5.0),
    ("neptune", 12.8, 0.48, SSS + "2k_neptune.jpg", 0.9),
]
CORE, GLOW = (0.86, 0.32, 1.0), (0.6, 0.05, 0.92)


def well(r):
    return -DEPTH * (A / math.sqrt(r * r + A * A)) ** POW


def period(p):
    return 3.2 * (p[1] / 2.2) ** 1.5


def planet_xy(p, t):
    a = p[4] + 2 * math.pi * t / period(p)
    return p[1] * math.cos(a), p[1] * math.sin(a)


def height(x, y, pxy):
    z = well(math.hypot(x, y))
    for (px, py), p in pxy:                         # each planet's own small dent
        d2 = (x - px) ** 2 + (y - py) ** 2
        z -= p[2] * 1.1 * math.exp(-d2 / (p[2] * 1.8) ** 2)
    return z


def edge_fade(x, y):
    m = max(abs(x), abs(y))
    return 1 - smooth(EXT - 3.5, EXT, m)


# ------------------------------------------------------------------ camera: Catmull-Rom through the keys
# (t, azimuth deg, elevation deg, distance, target z, lens deg)
KEYS = [(-1.0, -110, 5, 19.5, -4.6, 42), (0.0, -100, 6, 19, -4.6, 42), (2.4, -82, 10, 18, -4.4, 42),
        (3.6, -50, 88.5, 31, -1.5, 40), (7.0, -15, 88.5, 28, -1.5, 40), (8.6, 10, 10, 17, -4.6, 42),
        (12.0, 45, 4, 13, -5.2, 46), (13.0, 55, 3, 12.5, -5.3, 46)]


def cam_params(t):
    i = max(1, min(len(KEYS) - 3, next(k for k in range(1, len(KEYS)) if KEYS[k][0] >= t) - 1))
    if KEYS[i + 1][0] < t:
        i += 1
    p0, p1, p2, p3 = KEYS[i - 1], KEYS[i], KEYS[i + 1], KEYS[min(i + 2, len(KEYS) - 1)]
    u = (t - p1[0]) / (p2[0] - p1[0])
    u = u * u * (3 - 2 * u) * 0.5 + u * 0.5        # ease a little, keep moving through the keys
    out = []
    for k in range(1, 6):
        a, b, c, d = p0[k], p1[k], p2[k], p3[k]
        out.append(0.5 * ((2 * b) + (-a + c) * u + (2 * a - 5 * b + 4 * c - d) * u * u + (-a + 3 * b - 3 * c + d) * u ** 3))
    return out


def camera_at(t):
    az, el, dist, tz, lens = cam_params(t)
    el = min(el, 89.0)
    az, el = math.radians(az), math.radians(el)
    tgt = Vector((0, 0, tz))
    eye = tgt + dist * Vector((math.cos(el) * math.cos(az), math.cos(el) * math.sin(az), math.sin(el)))
    up = Vector((-math.sin(el) * math.cos(az), -math.sin(el) * math.sin(az), math.cos(el)))
    return eye, tgt, up, lens


# ------------------------------------------------------------------ neon lines, many per object
def multi_strip(ob, lines, eye, px):
    """lines: [(points, fades)]; camera-facing strips of ~px pixels, all in one mesh."""
    k = 2 * math.tan(bpy.context.scene.camera.data.angle / 2) / H
    verts, faces, fade = [], [], []
    for pts, fds in lines:
        n = len(pts)
        base = len(verts)
        for i, p in enumerate(pts):
            d = pts[min(i + 1, n - 1)] - pts[max(i - 1, 0)]
            to_cam = eye - p
            side = d.cross(to_cam)
            if side.length < 1e-12:
                side = Vector((0, 0, 1))
            side = side.normalized() * (k * to_cam.length * px / 2)
            verts += [p - side, p + side]
            fade += [fds[i], fds[i]]
            if i:
                j = base + 2 * i
                faces.append((j - 2, j - 1, j + 1, j))
    me = ob.data
    me.clear_geometry()
    me.from_pydata(verts, [], faces)
    me.attributes.new("fade", "FLOAT", "POINT").data.foreach_set("value", fade)


def neon_pair(name, core, glow, sc=1.0):
    obs = []
    for part, col, st in (("glow", glow, 0.28 * sc), ("core", core, 1.15 * sc)):
        ob = link(bpy.data.objects.new(f"{name}_{part}", bpy.data.meshes.new(f"{name}_{part}")))
        ob.data.materials.append(glow_mat(f"{name}_{part}_m", col, st))
        obs.append(ob)
    return obs


def set_pair(obs, lines, eye, px):
    multi_strip(obs[0], lines, eye, px * 4.0)
    multi_strip(obs[1], lines, eye, px)


def build():
    reset()
    sc = bpy.context.scene
    sc.eevee.taa_render_samples = 32
    sc.view_settings.look = "Medium High Contrast"
    st1 = stars(1400, 3000, (0.85, 0.88, 1.0), 2.4, 3, big=3.0)
    st2 = stars(500, 3000, (0.8, 0.6, 1.0), 2.2, 8, big=3.5)
    sun = sphere("sun", R_SUN, sun_mat(), seg=128)
    halo, halom = corona_card("halo", 3.0, False)
    flames, flamesm = corona_card("flames", 2.0, True)
    bodies = []
    for p in PLANETS:
        ob = sphere(p[0], p[2], planet_mat(p[0] + "_m", p[3], (0.8, 0.8, 0.8), None), seg=96)
        ob.rotation_mode = "XYZ"
        bodies.append((p, ob))
        if p[0] == "saturn":
            r = saturn_rings(p[2])
            r.parent = ob
            r.rotation_euler = (math.radians(-64), 0, 0)
    earth_ob = bodies[2][1]
    cl = sphere("clouds", PLANETS[2][2] * 1.012, clouds_mat(), seg=96)
    grid = neon_pair("grid", CORE, GLOW, 1.0)
    orbits = neon_pair("orbits", (1.0, 1.0, 1.0), (0.7, 0.6, 1.0), 0.55)
    # a faint see-through sheet under the lines, brightest where the funnel turns edge-on
    nn = int(2 * EXT / STEP) + 1
    sheet_me = bpy.data.meshes.new("sheet")
    vs = [(-EXT + i * STEP, -EXT + j * STEP, 0) for j in range(nn) for i in range(nn)]
    fs = [(j * nn + i, j * nn + i + 1, (j + 1) * nn + i + 1, (j + 1) * nn + i) for j in range(nn - 1) for i in range(nn - 1)]
    sheet_me.from_pydata(vs, [], fs)
    for pl in sheet_me.polygons:
        pl.use_smooth = True
    sheet = link(bpy.data.objects.new("sheet", sheet_me))
    sm = glass("sheet_m", (0.6, 0.15, 1.0), 0.5, power=2.5, edge=True)
    sm.surface_render_method = "BLENDED"
    sheet.data.materials.append(sm)
    cam = link(bpy.data.objects.new("cam", bpy.data.cameras.new("cam")))
    cam.data.clip_start, cam.data.clip_end = 0.02, 20000
    sc.camera = cam
    n_line = int(2 * EXT / SUB) + 1
    along = [-EXT + i * SUB for i in range(n_line)]
    offs = [-EXT + i * STEP for i in range(nn)]

    def at(f):
        t = f / FPS
        sc.frame_set(f + 1)
        eye, tgt, up, lens = camera_at(t)
        look_at(cam, eye, tgt, up)
        cam.data.angle = math.radians(lens)
        st1.location = st2.location = eye
        pxy = [(planet_xy(p, t), p) for p in PLANETS]
        # grid lines both ways
        lines = []
        for c in offs:
            for horiz in (True, False):
                pts, fds = [], []
                for s in along:
                    x, y = (s, c) if horiz else (c, s)
                    pts.append(Vector((x, y, height(x, y, pxy))))
                    fds.append(edge_fade(x, y))
                lines.append((pts, fds))
        set_pair(grid, lines, eye, 1.6 - 0.35 * smooth(2.8, 3.6, t) * (1 - smooth(7.0, 8.0, t)))
        # the sheet follows the same surface
        co = []
        for v in sheet_me.vertices:
            x, y = v.co.x, v.co.y
            co.extend((x, y, height(x, y, pxy) - 0.01))
        sheet_me.vertices.foreach_set("co", co)
        sheet_me.update()
        # planets ride the surface; each leaves a thin orbit trail on it
        olines = []
        for (xy, p), (_, ob) in zip(pxy, bodies):
            z = height(xy[0], xy[1], pxy)
            ob.location = Vector((xy[0], xy[1], z + p[2] * 0.95))
            ob.rotation_euler = (math.radians(90 - 23), 0, t * 0.6)
            sd = ob.data.materials[0].node_tree.nodes["sundir"]
            for k, v in enumerate((sun.location - ob.location).normalized()):
                sd.inputs[k].default_value = v
            span, n = 0.7 * period(p), 120
            pts, fds = [], []
            for i in range(n):
                tt = t - span * (1 - i / (n - 1))
                a = p[4] + 2 * math.pi * tt / period(p)
                x, y = p[1] * math.cos(a), p[1] * math.sin(a)
                pts.append(Vector((x, y, well(p[1]) + 0.03)))
                fds.append(0.9 * (i / (n - 1)) ** 1.5)
            olines.append((pts, fds))
        set_pair(orbits, olines, eye, 1.3)
        cl.location = earth_ob.location
        cl.rotation_euler = (math.radians(90 - 23), 0, t * 0.75)
        csd = cl.data.materials[0].node_tree.nodes["sundir"]
        for k, v in enumerate((sun.location - earth_ob.location).normalized()):
            csd.inputs[k].default_value = v
        # the Sun at the bottom of the funnel
        s = Vector((0, 0, well(0) + R_SUN * 0.55))
        sun.location = s
        sun.rotation_euler[2] = t * 0.05
        to_cam = (eye - s).normalized()
        for card, m, gain in ((halo, halom, 0.4), (flames, flamesm, 2.0)):
            card.location = s - to_cam * 0.02
            card.scale = (0.5, 0.5, 0.5)
            card.rotation_quaternion = to_cam.to_track_quat("Z", "Y")
            m.node_tree.nodes["time"].outputs[0].default_value = t * 0.18
            m.node_tree.nodes["gain"].inputs[1].default_value = gain
        sun.data.materials[0].node_tree.nodes["time"].outputs[0].default_value = t * 0.08

    return at


def render():
    at = build()
    sc = bpy.context.scene
    if os.environ.get("PREVIEW"):
        sc.render.resolution_percentage, sc.eevee.taa_render_samples = 35, 8
    OUT.mkdir(parents=True, exist_ok=True)
    for f in (ONLY or range(1, FRAMES + 1)):
        out = OUT / f"f{f:04d}.png"
        if (ONLY and not RANGE) or not out.exists():
            at(f - 1)
            bpy.context.view_layer.update()
            sc.render.filepath = str(out)
            bpy.ops.render.render(write_still=True)
        print(f"rendered {f}/{FRAMES}", flush=True)


render()
