"""Blender scene: "What if a black hole entered our Solar System?" on the space-time grid.

Mixes three references the owner gave (D:/ytp-media/references/): the purple space-time grid that sags under the Sun
(does-sun-pull-planets), the black hole that wrecks the planets (what-if-a), and the trails, labels and headline
style of our first Short and we-flew-through. One continuous camera move, 24 s.
The motion comes from blackhole_sim.py (real gravity for the planets; the black hole's path is steered).

Run with Blender:  blender -b --factory-startup --python blender/blackhole_scene.py -- <out_dir> [frames]
Writes <out_dir>/f0001.png ... and <out_dir>/labels.json for blender/compose_blackhole.py.
"""
import json
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import bpy  # noqa: E402
from bpy_extras.object_utils import world_to_camera_view  # noqa: E402
from mathutils import Vector  # noqa: E402

import blackhole_sim as SIM  # noqa: E402
from blib import (FPS, H, W, emission, glass, glow_ring, link, look_at, material, near_fade, planet_mat,  # noqa: E402
                  reset, ribbon, saturn_ring, set_ribbon, sphere, starfield, sun_surface, faded)

ARGS = sys.argv[sys.argv.index("--") + 1:]
OUT = Path(ARGS[0])
ONLY = None if len(ARGS) < 2 or ARGS[1] == "all" else [int(x) for x in ARGS[1].split(",")]
SIM.GM_HOLE = 4 * SIM.GM_SUN
SIM.HOLE_PULL = [(0.0, 0.0), (7.0, 0.0), (11.5, 1.0)]
FRAMES = int(SIM.FPS * SIM.SECONDS)

LOOK = {  # name: size, map, colour, gas bands, trail tint
    "mercury": (0.16, "mercury.png", None, None, (0.8, 0.78, 0.75)),
    "venus": (0.26, None, (0.93, 0.8, 0.55), ((0.9, 0.76, 0.5), (0.98, 0.9, 0.72), 4), (1.0, 0.88, 0.65)),
    "earth": (0.28, "earth.jpg", None, None, (0.55, 0.8, 1.0)),
    "mars": (0.21, "mars.jpg", None, None, (1.0, 0.6, 0.45)),
    "jupiter": (0.62, "jupiter.jpg", None, None, (1.0, 0.85, 0.65)),
    "saturn": (0.52, None, None, ((0.78, 0.66, 0.45), (0.95, 0.88, 0.68), 9), (1.0, 0.92, 0.7)),
    "uranus": (0.36, None, None, ((0.55, 0.82, 0.86), (0.68, 0.9, 0.92), 3), (0.65, 0.95, 1.0)),
    "neptune": (0.35, None, None, ((0.18, 0.33, 0.85), (0.3, 0.48, 0.95), 4), (0.55, 0.65, 1.0)),
}
TRAIL_S = 2.2                       # seconds of past path drawn behind each planet

# ---------------------------------------------------------------- the space-time grid
GRID_HALF, GRID_N = 70.0, 181       # 140 x 140 units, a line every ~0.78 units
SUN_DENT, SUN_SOFT = 6.0, 1.3
HOLE_DENT, HOLE_SOFT = 30.0, 0.7
FLOOR = -22.0


def depth(x, y, sun, hole, pull):
    """Height of space-time at (x, y): a funnel under the Sun, a far deeper one under the black hole."""
    z = 0.0
    if sun:
        z -= SUN_DENT / math.sqrt((x - sun[0]) ** 2 + (y - sun[1]) ** 2 + SUN_SOFT ** 2)
    z -= HOLE_DENT * (0.25 + 0.75 * pull) / math.sqrt((x - hole[0]) ** 2 + (y - hole[1]) ** 2 + HOLE_SOFT ** 2)
    return max(FLOOR, z)


def grid_mat(name, color, strength, alpha, far0=55.0, far1=95.0):
    """Glow that fades out far from the camera, so the sheet has no visible edge."""
    def b(nt):
        cd = nt.nodes.new("ShaderNodeCameraData")
        mr = nt.nodes.new("ShaderNodeMapRange")
        mr.inputs["From Min"].default_value, mr.inputs["From Max"].default_value = far0, far1
        mr.inputs["To Min"].default_value, mr.inputs["To Max"].default_value = alpha, 0.0
        nt.links.new(cd.outputs["View Distance"], mr.inputs["Value"])
        e = nt.nodes.new("ShaderNodeEmission")
        e.inputs[0].default_value = (*color, 1)
        e.inputs[1].default_value = strength
        tr = nt.nodes.new("ShaderNodeBsdfTransparent")
        mix = nt.nodes.new("ShaderNodeMixShader")
        nt.links.new(mr.outputs["Result"], mix.inputs[0])
        nt.links.new(tr.outputs[0], mix.inputs[1])
        nt.links.new(e.outputs[0], mix.inputs[2])
        return mix.outputs[0]
    return material(name, b)


def sun_mat(nt):
    tc = nt.nodes.new("ShaderNodeTexCoord")
    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 5.0
    noise.inputs["Detail"].default_value = 8.0
    nt.links.new(tc.outputs["Object"], noise.inputs["Vector"])
    lw = nt.nodes.new("ShaderNodeLayerWeight")       # bright yellow-white middle, deep orange-red rim
    lw.inputs["Blend"].default_value = 0.45
    mix = nt.nodes.new("ShaderNodeMath")
    mix.operation = "MULTIPLY_ADD"
    nt.links.new(lw.outputs["Facing"], mix.inputs[0])
    mix.inputs[1].default_value = 0.8
    nt.links.new(noise.outputs["Fac"], mix.inputs[2])
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    els = ramp.color_ramp.elements
    els[0].position, els[0].color = 0.35, (1.0, 0.92, 0.55, 1)
    els[1].position, els[1].color = 1.1, (0.9, 0.12, 0.0, 1)
    nt.links.new(mix.outputs[0], ramp.inputs[0])
    e = nt.nodes.new("ShaderNodeEmission")
    e.inputs[1].default_value = 2.2
    nt.links.new(ramp.outputs[0], e.inputs[0])
    return e.outputs[0]


def build_grid():
    import bmesh
    me = bpy.data.meshes.new("grid")
    bm = bmesh.new()
    vs = [[bm.verts.new((-GRID_HALF + 2 * GRID_HALF * i / (GRID_N - 1), -GRID_HALF + 2 * GRID_HALF * j / (GRID_N - 1), 0))
           for j in range(GRID_N)] for i in range(GRID_N)]
    for i in range(GRID_N - 1):
        for j in range(GRID_N - 1):
            bm.faces.new((vs[i][j], vs[i + 1][j], vs[i + 1][j + 1], vs[i][j + 1]))
    bm.to_mesh(me)
    bm.free()
    lines_me = me.copy()          # its own copy, made before any material: sharing one mesh crashes EEVEE
    sheet = link(bpy.data.objects.new("sheet", me))      # a faint purple skin
    sheet.data.materials.append(grid_mat("sheet_m", (0.16, 0.01, 0.3), 0.5, 0.3))
    sheet.location.z = -0.08                             # just under the lines, so it never hides them
    lines = link(bpy.data.objects.new("lines", lines_me))      # the glowing grid lines (same mesh, drawn as wires)
    lines.data.materials.append(grid_mat("lines_m", (0.8, 0.16, 0.95), 0.85, 1.0))
    wf = lines.modifiers.new("wire", "WIREFRAME")
    wf.thickness, wf.use_replace, wf.use_even_offset = 0.035, True, False
    return me, lines.data


# ---------------------------------------------------------------- camera
# time, aim (0 = Sun, 1 = black hole), distance, azimuth relative to the black hole's direction, elevation, aim height
KEYS = [
    (0.0, 0.0, 21.0, -150, 16, 0.55),
    (3.5, 0.0, 20.0, -125, 40, 0.45),
    (7.0, 0.0, 27.0, -100, 72, 0.3),
    (10.0, 0.32, 50.0, -92, 38, 0.2),
    (13.5, 0.45, 42.0, -86, 34, 0.2),
    (17.0, 0.6, 27.0, -80, 30, 0.3),
    (19.4, 0.92, 17.0, -72, 34, 0.35),
    (21.5, 1.0, 22.0, -60, 52, 0.25),
    (24.0, 1.0, 32.0, -45, 68, 0.15),
]


def camera_params(t):
    ks = KEYS
    i = max(j for j in range(len(ks) - 1) if ks[j][0] <= t) if t < ks[-1][0] else len(ks) - 2
    t0, t1 = ks[i][0], ks[i + 1][0]
    u = min(1.0, (t - t0) / (t1 - t0))
    vals = []
    for c in range(1, 6):
        def tan(j):
            if j in (0, len(ks) - 1):
                return 0.0
            return (ks[j + 1][c] - ks[j - 1][c]) / (ks[j + 1][0] - ks[j - 1][0])
        p0, p1 = ks[i][c], ks[i + 1][c]
        m0, m1 = tan(i) * (t1 - t0), tan(i + 1) * (t1 - t0)
        if c == 2:                                   # distance: smooth in log steps
            p0, p1 = math.log(p0), math.log(p1)
            m0 = (math.log(ks[i + 1][2]) - math.log(ks[i - 1][2])) / (ks[i + 1][0] - ks[i - 1][0]) * (t1 - t0) if 0 < i else 0.0
            m1 = ((math.log(ks[i + 2][2]) - math.log(ks[i][2])) / (ks[i + 2][0] - ks[i][0]) * (t1 - t0)
                  if i + 2 < len(ks) else 0.0)
        h00, h10, h01, h11 = 2*u**3 - 3*u**2 + 1, u**3 - 2*u**2 + u, -2*u**3 + 3*u**2, u**3 - u**2
        v = h00 * p0 + h10 * m0 + h01 * p1 + h11 * m1
        vals.append(math.exp(v) if c == 2 else v)
    return vals


# ---------------------------------------------------------------- build and fly
def build():
    reset()
    sim = SIM.simulate()
    gone = {n: f for f, kind, n in sim["events"]}
    grids = build_grid()
    base = [(v.co.x, v.co.y) for v in grids[0].vertices]
    stars = starfield(600, 5000, 1.4)

    sun = sphere("sun", 0.75, material("sun_m", sun_mat))
    halo = sphere("sun_halo", 1.7, glass("sun_halo_m", (1.0, 0.35, 0.05), 2.0, power=3.0, edge=False), seg=48)
    stream = ribbon("stream", (1.0, 0.55, 0.2), 5.0)            # the Sun's gas, torn towards the black hole
    hole = sphere("hole", 0.7, emission("hole_m", (0, 0, 0), 0.0))
    ring = glow_ring("hole_ring", 0.68, 1.6, (1.0, 0.92, 0.8), 7.0)
    disc = glow_ring("disc", 0.9, 3.2, (1.0, 0.5, 0.15), 6.0)   # appears once the Sun is eaten
    bodies, trails = {}, {}
    for n, _ in SIM.PLANETS:
        size, img, col, bands, tint = LOOK[n]
        ob = sphere(n, size, planet_mat(n + "_m", img, col or (0.8, 0.8, 0.8), bands), seg=48)
        ob.rotation_euler = (math.radians(70), 0, 0)
        if n == "saturn":
            saturn_ring(size).parent = ob
        for node in ob.data.materials[0].node_tree.nodes:   # night sides a little brighter than black
            if node.type == "MAP_RANGE":
                node.inputs["To Min"].default_value = 0.16
        bodies[n] = ob
        trails[n] = ribbon(n + "_trail", tint, 3.0)
    cam = link(bpy.data.objects.new("cam", bpy.data.cameras.new("cam")))
    cam.data.angle = math.radians(55)
    cam.data.clip_start, cam.data.clip_end = 0.05, 5000
    bpy.context.scene.camera = cam

    def frame_state(f):
        f = max(0, min(FRAMES - 1, f))
        t = f / FPS
        return t, sim["sun"][f], sim["hole"][f], SIM.keyed(SIM.HOLE_PULL, t)

    def lift(x, y, f, r=0.0):
        _, s, h, pull = frame_state(f)
        return Vector((x, y, depth(x, y, s, h, pull) + r))

    last_dir = [0.0]

    def at(f):
        t, s, h, pull = frame_state(f)
        # space-time bends under the Sun and the black hole
        zs = [depth(x, y, s, h, pull) for x, y in base]
        co = [c for (x, y), z in zip(base, zs) for c in (x, y, z)]
        for g in grids:
            g.vertices.foreach_set("co", co)
            g.update()
        hp = lift(h[0], h[1], f, 0.0)
        hp.z = FLOOR + 0.4
        hole.location = hp
        eaten_f = gone.get("sun")
        if s:
            sp = lift(s[0], s[1], f, 0.8)
            d = math.hypot(s[0] - h[0], s[1] - h[1])
            sun.hide_render = halo.hide_render = False
            sun.location = halo.location = sp
            stretch = max(0.0, (4.0 - d) / 4.0)                   # tides tear the Sun as it gets close
            to_h = (hp - sp).normalized()
            sun.rotation_mode = halo.rotation_mode = "QUATERNION"
            sun.rotation_quaternion = halo.rotation_quaternion = to_h.to_track_quat("Z", "Y")
            sun.scale = halo.scale = (1 - 0.35 * stretch, 1 - 0.35 * stretch, 1 + 2.2 * stretch)
            stream.hide_render = stretch <= 0.02
            if stretch > 0.02:
                pts = [sp.lerp(hp, i / 40) for i in range(41)]
                for i, p in enumerate(pts):          # the stream sags down into the funnel
                    p.z = lift(p.x, p.y, f).z + 0.3 * (1 - i / 40)
                set_ribbon(stream, pts, cam.matrix_world.translation, 6 + 24 * stretch, 0.4)
        else:
            sun.hide_render = halo.hide_render = stream.hide_render = True
        # after the Sun is eaten, a glowing disc spins round the black hole; just before, a flash
        disc.hide_render = not eaten_f or f < eaten_f
        if eaten_f and f >= eaten_f:
            grow = min(1.0, (f - eaten_f) / 20)
            disc.scale = [0.3 + 0.7 * grow] * 3
            disc.location = hole.location + Vector((0, 0, 0.6))
            disc.rotation_euler = (0, 0, t * 2.5)
        for n, _ in SIM.PLANETS:
            p = sim[n][max(0, min(FRAMES - 1, f))]
            ob, tr = bodies[n], trails[n]
            for ch in ob.children:
                ch.hide_render = p is None
            if p is None:
                ob.hide_render = True
                # the trail fades into the hole for half a second
                tr.hide_render = f - gone.get(n, 0) > 15
            else:
                ob.hide_render = tr.hide_render = False
                ob.location = lift(p[0], p[1], f, LOOK[n][0])
                ob.rotation_euler[2] = t * 1.5
                sd = ob.data.materials[0].node_tree.nodes["sundir"]
                ref = sun.location if s else hole.location
                for k, v in enumerate((ref - ob.location).normalized()):
                    sd.inputs[k].default_value = v
            if not tr.hide_render:
                hist = []
                for k in range(int(TRAIL_S * FPS), -1, -1):
                    q = sim[n][max(0, f - k)] if f - k >= 0 else None
                    if q:
                        hist.append(lift(q[0], q[1], f - k, LOOK[n][0] * 0.6))
                if len(hist) > 2:
                    set_ribbon(tr, hist, cam.matrix_world.translation, 4.5, 1.2)
        # camera
        w, dist, az_rel, el, aim_h = camera_params(t)
        sun_xy = Vector((s[0], s[1], 0)) if s else Vector((h[0], h[1], 0))
        hole_xy = Vector((h[0], h[1], 0))
        tgt = sun_xy.lerp(hole_xy, w)
        tgt.z = depth(tgt.x, tgt.y, s, h, pull) * aim_h
        if (hole_xy - sun_xy).length > 0.5:      # once Sun and hole merge, keep the last direction
            last_dir[0] = math.degrees(math.atan2(h[1] - sun_xy.y, h[0] - sun_xy.x))
        hole_dir = last_dir[0]
        az = math.radians(hole_dir + az_rel)
        el_r = math.radians(el)
        eye = tgt + Vector((math.cos(az) * math.cos(el_r), math.sin(az) * math.cos(el_r), math.sin(el_r))) * dist
        look_at(cam, eye, tgt, Vector((0, 0, 1)))
        stars.location = eye
        # the black hole's light ring and the disc face the camera
        to_cam = (eye - hole.location).normalized()
        ring.rotation_euler = to_cam.to_track_quat("Z", "Y").to_euler()
        ring.location = hole.location - to_cam * 0.1
        # where the labels go
        labels = []
        if s:
            labels.append(("sun", sun.location.copy()))
        labels.append(("hole", hole.location + Vector((0, 0, 1.0))))
        for n, _ in SIM.PLANETS:
            if not bodies[n].hide_render:
                labels.append((n, bodies[n].location.copy()))
        alive = sum(1 for n, _ in SIM.PLANETS if sim[n][f] is not None)
        d_au = math.hypot(sun_xy.x - h[0], sun_xy.y - h[1]) / 3.6
        return eye, labels, {"alive": alive, "hole_au": round(d_au, 2), "sun": bool(s)}

    return at


def render():
    at = build()
    sc = bpy.context.scene
    OUT.mkdir(parents=True, exist_ok=True)
    lpath = OUT / "labels.json"
    data = json.loads(lpath.read_text()) if lpath.exists() else {}
    for f in (ONLY or range(1, FRAMES + 1)):
        eye, labels, info = at(f - 1)
        bpy.context.view_layer.update()
        here = []
        for key, pos in labels:
            x, y, z = world_to_camera_view(sc, sc.camera, pos)
            if z > 0 and -0.1 < x < 1.1 and -0.1 < y < 1.1:
                here.append([key, round(x * W, 1), round((1 - y) * H, 1)])
        data[str(f)] = {**info, "labels": here}
        out = OUT / f"f{f:04d}.png"
        if ONLY or not out.exists():
            sc.render.filepath = str(out)
            bpy.ops.render.render(write_still=True)
        print(f"rendered {f}/{FRAMES}", flush=True)
    lpath.write_text(json.dumps(data))


render()
