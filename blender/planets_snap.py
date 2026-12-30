"""Blender scene: "How planets actually move". First the picture most people have (a flat, still solar system,
drawn from above, then a fly-in to a fiery Sun with golden orbit rings); then "in reality": the Sun races
forward and every planet traces a glowing spiral behind it; at the end we pull out to the galaxy.

Run with Blender:  blender -b --factory-startup --python blender/planets_snap.py -- <out_dir> [frames|a-b|all]
Shots: A 0-3.4 s top-down | B 3.4-6.0 fly-in, 3D | C 6.0-10.8 in reality | D 10.8-13.5 galaxy.
"""
import math
import os
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import bpy  # noqa: E402
from mathutils import Quaternion, Vector  # noqa: E402

from blib import FPS, H, emission, faded, link, look_at, material, planet_mat, points_object, reset, \
    saturn_ring, sphere  # noqa: E402

ARGS = sys.argv[sys.argv.index("--") + 1:]
OUT = Path(ARGS[0])
SECONDS = 13.5
FRAMES = int(FPS * SECONDS)
if len(ARGS) < 2 or ARGS[1] == "all":
    ONLY, RANGE = None, False
elif "-" in ARGS[1]:
    _a, _b = map(int, ARGS[1].split("-"))
    ONLY, RANGE = list(range(_a, _b + 1)), True
else:
    ONLY, RANGE = [int(x) for x in ARGS[1].split(",")], False

TA, TB, TC, TD = 0.0, 3.4, 6.0, 10.8          # shot starts
R_SUN = 1.3
# name, orbit radius, period in the still picture (shot A), period "in reality" (C, D), size, map, colour, bands
PLANETS = [
    ("mercury", 3.0, 1.25, 0.9, 0.22, "mercury.png", None, None),
    ("venus", 4.1, 1.6, 1.4, 0.36, None, (0.93, 0.8, 0.55), ((0.9, 0.74, 0.48), (0.98, 0.9, 0.72), 4)),
    ("earth", 5.3, 1.95, 2.0, 0.38, "earth.jpg", None, None),
    ("mars", 6.6, 2.3, 2.9, 0.29, "mars.jpg", None, None),
    ("jupiter", 9.0, 2.65, 6.5, 0.85, "jupiter.jpg", None, None),
    ("saturn", 11.6, 2.95, 10.0, 0.72, None, None, ((0.78, 0.64, 0.42), (0.95, 0.87, 0.66), 9)),
    ("uranus", 14.2, 3.2, 15.0, 0.5, None, None, ((0.55, 0.82, 0.86), (0.68, 0.9, 0.92), 3)),
    ("neptune", 16.8, 3.35, 20.0, 0.48, None, None, ((0.18, 0.33, 0.85), (0.3, 0.48, 0.95), 4)),
]
SLOW_B = 2.6                                  # shot B: the still picture turns slower than shot A
RG, SPEED = 300.0, 3.2                        # "in reality": the Sun's path curves round the galaxy
PLANE = math.radians(32)                      # the planets' plane leans from "square to the motion"
BLUE = (0.12, 0.36, 1.0)


def smooth(a, b, t):
    u = max(0.0, min(1.0, (t - a) / (b - a)))
    return u * u * (3 - 2 * u)


def catmull(keys, t):
    """keys: (time, value) with Vector or float values; smooth through all of them."""
    if t <= keys[0][0]:
        return keys[0][1]
    if t >= keys[-1][0]:
        return keys[-1][1]
    i = max(j for j in range(len(keys) - 1) if keys[j][0] <= t)
    (t0, p0), (t1, p1) = keys[i], keys[i + 1]
    u = (t - t0) / (t1 - t0)
    m0 = (keys[i + 1][1] - keys[i - 1][1]) / (keys[i + 1][0] - keys[i - 1][0]) * (t1 - t0) if i > 0 else p0 * 0
    m1 = (keys[i + 2][1] - keys[i][1]) / (keys[i + 2][0] - keys[i][0]) * (t1 - t0) if i + 2 < len(keys) else p0 * 0
    return ((2 * u ** 3 - 3 * u ** 2 + 1) * p0 + (u ** 3 - 2 * u ** 2 + u) * m0 + (-2 * u ** 3 + 3 * u ** 2) * p1
            + (u ** 3 - u ** 2) * m1)


# ------------------------------------------------------------------ the still picture (shots A and B)
def still_angle(p, t):
    a0 = math.pi / 2                          # all lined up above the Sun at the start
    if t < TB:
        return a0 + 2 * math.pi * t / p[2]
    return a0 + 2 * math.pi * TB / p[2] + 2 * math.pi * (t - TB) / (p[2] * SLOW_B)


def still_pos(p, t):
    a = still_angle(p, t)
    return Vector((p[1] * math.cos(a), p[1] * math.sin(a), 0.0))


# ------------------------------------------------------------------ in reality (shots C and D)
def sun_frame(t):
    f = SPEED * t / RG
    pos = Vector((RG * math.sin(f), RG * (1 - math.cos(f)), 0.0))
    T = Vector((math.cos(f), math.sin(f), 0.0))
    N = Vector((-math.sin(f), math.cos(f), 0.0))
    return pos, T, N, Vector((0, 0, 1))


def real_pos(p, t):
    s, T, N, B = sun_frame(t)
    a = 2 * math.pi * t / p[3] + sum(map(ord, p[0])) % 628 / 100
    U, V = N, B * math.cos(PLANE) + T * math.sin(PLANE)
    return s + U * (p[1] * math.cos(a)) + V * (p[1] * math.sin(a))


# ------------------------------------------------------------------ drawing helpers
def strip(ob, pts, eye, px, fades, world_w=None):
    """Camera-facing strip ~px pixels wide (or at least world_w[i] units), brightness per point."""
    n = len(pts)
    k = 2 * math.tan(bpy.context.scene.camera.data.angle / 2) / H
    verts, faces, fade = [], [], []
    for i, p in enumerate(pts):
        d = pts[min(i + 1, n - 1)] - pts[max(i - 1, 0)]
        to_cam = eye - p
        side = d.cross(to_cam)
        if side.length < 1e-12:
            side = Vector((0, 0, 1))
        half = k * to_cam.length * (px[i] if isinstance(px, list) else px) / 2
        if world_w:
            half = max(half, world_w[i] / 2)
        side = side.normalized() * half
        verts += [p - side, p + side]
        fade += [fades[i], fades[i]]
        if i:
            j = 2 * i
            faces.append((j - 2, j - 1, j + 1, j))
    me = ob.data
    me.clear_geometry()
    me.from_pydata(verts, [], faces)
    me.attributes.new("fade", "FLOAT", "POINT").data.foreach_set("value", fade)


def line_ob(name, color, strength):
    ob = link(bpy.data.objects.new(name, bpy.data.meshes.new(name)))
    m = faded(name + "_m", color, strength, see_through=True)
    m.surface_render_method = "BLENDED"
    ob.data.materials.append(m)
    return ob


def sun_mat():
    """Fiery surface: dark red granules in the middle, hot yellow towards the edge, slowly boiling."""
    def b(nt):
        n = nt.nodes
        tc = n.new("ShaderNodeTexCoord")
        t4 = n.new("ShaderNodeValue")
        t4.name = "time"
        big = n.new("ShaderNodeTexNoise")
        big.noise_dimensions = "4D"
        big.inputs["Scale"].default_value = 3.6
        big.inputs["Detail"].default_value = 12.0
        big.inputs["Roughness"].default_value = 0.68
        big.inputs["Distortion"].default_value = 0.6
        nt.links.new(tc.outputs["Object"], big.inputs["Vector"])
        nt.links.new(t4.outputs[0], big.inputs["W"])
        cells = n.new("ShaderNodeTexVoronoi")
        cells.voronoi_dimensions = "4D"
        cells.feature = "SMOOTH_F1"
        cells.inputs["Scale"].default_value = 15.0
        nt.links.new(tc.outputs["Object"], cells.inputs["Vector"])
        nt.links.new(t4.outputs[0], cells.inputs["W"])
        mix = n.new("ShaderNodeMath")
        mix.operation = "MULTIPLY_ADD"
        nt.links.new(cells.outputs["Distance"], mix.inputs[0])
        mix.inputs[1].default_value = 0.9
        nt.links.new(big.outputs["Fac"], mix.inputs[2])
        lw = n.new("ShaderNodeLayerWeight")
        lw.inputs["Blend"].default_value = 0.3
        edge = n.new("ShaderNodeMath")
        edge.operation = "MULTIPLY_ADD"
        nt.links.new(lw.outputs["Facing"], edge.inputs[0])
        edge.inputs[1].default_value = 0.9
        nt.links.new(mix.outputs[0], edge.inputs[2])
        ramp = n.new("ShaderNodeValToRGB")
        e = ramp.color_ramp.elements
        e[0].position, e[0].color = 0.3, (0.45, 0.02, 0.0, 1)
        e[1].position, e[1].color = 0.8, (1.0, 0.85, 0.35, 1)
        m1 = e.new(0.45)
        m1.color = (0.95, 0.2, 0.01, 1)
        m2 = e.new(0.62)
        m2.color = (1.0, 0.55, 0.04, 1)
        mr = n.new("ShaderNodeMapRange")                  # the ramp works on 0..1
        mr.inputs["From Min"].default_value, mr.inputs["From Max"].default_value = 0.0, 2.0
        nt.links.new(edge.outputs[0], mr.inputs["Value"])
        nt.links.new(mr.outputs["Result"], ramp.inputs[0])
        em = n.new("ShaderNodeEmission")
        em.inputs[1].default_value = 1.7
        nt.links.new(ramp.outputs[0], em.inputs[0])
        return em.outputs[0]
    return material("sun_m", b)


def corona():
    """Flames and streamers round the Sun: a card that faces the camera, glowing streaks that flicker outward."""
    def b(nt):
        n = nt.nodes
        tc = n.new("ShaderNodeTexCoord")
        t4 = n.new("ShaderNodeValue")
        t4.name = "time"
        sep = n.new("ShaderNodeSeparateXYZ")
        nt.links.new(tc.outputs["Object"], sep.inputs[0])
        r = n.new("ShaderNodeVectorMath")
        r.operation = "LENGTH"
        nt.links.new(tc.outputs["Object"], r.inputs[0])
        nrm = n.new("ShaderNodeVectorMath")
        nrm.operation = "NORMALIZE"
        nt.links.new(tc.outputs["Object"], nrm.inputs[0])
        sc = n.new("ShaderNodeVectorMath")
        sc.operation = "SCALE"
        sc.inputs["Scale"].default_value = 5.0
        nt.links.new(nrm.outputs[0], sc.inputs[0])
        rz = n.new("ShaderNodeMath")
        rz.operation = "MULTIPLY_ADD"
        nt.links.new(r.outputs["Value"], rz.inputs[0])
        rz.inputs[1].default_value = 0.6
        nt.links.new(t4.outputs[0], rz.inputs[2])
        cmb = n.new("ShaderNodeCombineXYZ")
        sep2 = n.new("ShaderNodeSeparateXYZ")
        nt.links.new(sc.outputs[0], sep2.inputs[0])
        nt.links.new(sep2.outputs[0], cmb.inputs[0])
        nt.links.new(sep2.outputs[1], cmb.inputs[1])
        nt.links.new(rz.outputs[0], cmb.inputs[2])
        noise = n.new("ShaderNodeTexNoise")
        noise.inputs["Scale"].default_value = 0.95
        noise.inputs["Detail"].default_value = 5.0
        noise.inputs["Roughness"].default_value = 0.7
        nt.links.new(cmb.outputs[0], noise.inputs["Vector"])
        streak = n.new("ShaderNodeMapRange")
        streak.inputs["From Min"].default_value, streak.inputs["From Max"].default_value = 0.5, 0.72
        nt.links.new(noise.outputs["Fac"], streak.inputs["Value"])
        fall = n.new("ShaderNodeMapRange")               # bright at the Sun's edge, gone by 2.6 radii
        fall.inputs["From Min"].default_value, fall.inputs["From Max"].default_value = R_SUN * 0.97, R_SUN * 1.85
        fall.inputs["To Min"].default_value, fall.inputs["To Max"].default_value = 1.0, 0.0
        nt.links.new(r.outputs["Value"], fall.inputs["Value"])
        pw = n.new("ShaderNodeMath")
        pw.operation = "POWER"
        nt.links.new(fall.outputs["Result"], pw.inputs[0])
        pw.inputs[1].default_value = 2.2
        mul = n.new("ShaderNodeMath")
        mul.operation = "MULTIPLY_ADD"
        nt.links.new(streak.outputs["Result"], mul.inputs[0])
        mul.inputs[1].default_value = 1.0
        mul.inputs[2].default_value = 0.08
        amt = n.new("ShaderNodeMath")
        amt.operation = "MULTIPLY"
        nt.links.new(mul.outputs[0], amt.inputs[0])
        nt.links.new(pw.outputs[0], amt.inputs[1])
        gain = n.new("ShaderNodeMath")
        gain.name = "gain"
        gain.operation = "MULTIPLY"
        nt.links.new(amt.outputs[0], gain.inputs[0])
        gain.inputs[1].default_value = 4.0
        em = n.new("ShaderNodeEmission")
        em.inputs[0].default_value = (1.0, 0.55, 0.12, 1)
        nt.links.new(gain.outputs[0], em.inputs[1])
        tr = n.new("ShaderNodeBsdfTransparent")
        add = n.new("ShaderNodeAddShader")
        nt.links.new(em.outputs[0], add.inputs[0])
        nt.links.new(tr.outputs[0], add.inputs[1])
        return add.outputs[0]
    m = material("corona_m", b)
    m.surface_render_method = "BLENDED"
    s = R_SUN * 2.7
    me = bpy.data.meshes.new("corona")
    me.from_pydata([(-s, -s, 0), (s, -s, 0), (s, s, 0), (-s, s, 0)], [], [(0, 1, 2, 3)])
    ob = link(bpy.data.objects.new("corona", me))
    ob.data.materials.append(m)
    ob.rotation_mode = "QUATERNION"
    return ob, m


def world():
    """Sky: deep navy for the still picture ('navy'), black for reality, the galaxy band and dust ('gal')."""
    w = bpy.context.scene.world
    nt = w.node_tree
    n = nt.nodes
    for x in list(n):
        n.remove(x)
    out = n.new("ShaderNodeOutputWorld")
    tc = n.new("ShaderNodeTexCoord")
    navy = n.new("ShaderNodeValue")
    navy.name = "navy"
    gal = n.new("ShaderNodeValue")
    gal.name = "gal"
    bn = n.new("ShaderNodeCombineXYZ")
    bn.name = "bandn"
    # navy: a soft blue haze
    hz = n.new("ShaderNodeTexNoise")
    hz.inputs["Scale"].default_value = 1.4
    hz.inputs["Detail"].default_value = 4.0
    nt.links.new(tc.outputs["Generated"], hz.inputs["Vector"])
    hc = n.new("ShaderNodeMix")
    hc.data_type = "RGBA"
    nt.links.new(hz.outputs["Fac"], hc.inputs[0])
    hc.inputs[6].default_value = (0.006, 0.01, 0.028, 1)
    hc.inputs[7].default_value = (0.02, 0.035, 0.085, 1)
    # galaxy: a bright band across the sky, with orange dust beside it
    d = n.new("ShaderNodeVectorMath")
    d.operation = "DOT_PRODUCT"
    nt.links.new(tc.outputs["Generated"], d.inputs[0])
    nt.links.new(bn.outputs[0], d.inputs[1])
    ab = n.new("ShaderNodeMath")
    ab.operation = "ABSOLUTE"
    nt.links.new(d.outputs["Value"], ab.inputs[0])
    band = n.new("ShaderNodeMapRange")
    band.inputs["From Min"].default_value, band.inputs["From Max"].default_value = 0.0, 0.22
    band.inputs["To Min"].default_value, band.inputs["To Max"].default_value = 1.0, 0.0
    nt.links.new(ab.outputs[0], band.inputs["Value"])
    bp = n.new("ShaderNodeMath")
    bp.operation = "POWER"
    nt.links.new(band.outputs["Result"], bp.inputs[0])
    bp.inputs[1].default_value = 2.0
    bnz = n.new("ShaderNodeTexNoise")                     # streaky light inside the band
    bnz.inputs["Scale"].default_value = 7.0
    bnz.inputs["Detail"].default_value = 10.0
    nt.links.new(tc.outputs["Generated"], bnz.inputs["Vector"])
    bm = n.new("ShaderNodeMath")
    bm.operation = "MULTIPLY"
    nt.links.new(bp.outputs[0], bm.inputs[0])
    nt.links.new(bnz.outputs["Fac"], bm.inputs[1])
    bandc = n.new("ShaderNodeMix")
    bandc.data_type, bandc.blend_type = "RGBA", "MULTIPLY"
    bandc.inputs[0].default_value = 1.0
    bandc.inputs[6].default_value = (0.33, 0.42, 0.65, 1)
    gray = n.new("ShaderNodeCombineColor")
    for k in range(3):
        nt.links.new(bm.outputs[0], gray.inputs[k])
    nt.links.new(gray.outputs[0], bandc.inputs[7])
    dust = n.new("ShaderNodeTexNoise")
    dust.inputs["Scale"].default_value = 2.5
    dust.inputs["Detail"].default_value = 12.0
    dust.inputs["Roughness"].default_value = 0.65
    nt.links.new(tc.outputs["Generated"], dust.inputs["Vector"])
    dr = n.new("ShaderNodeMapRange")
    dr.inputs["From Min"].default_value, dr.inputs["From Max"].default_value = 0.5, 0.75
    nt.links.new(dust.outputs["Fac"], dr.inputs["Value"])
    near = n.new("ShaderNodeMapRange")
    near.inputs["From Min"].default_value, near.inputs["From Max"].default_value = 0.05, 0.6
    near.inputs["To Min"].default_value, near.inputs["To Max"].default_value = 1.0, 0.0
    nt.links.new(ab.outputs[0], near.inputs["Value"])
    dm = n.new("ShaderNodeMath")
    dm.operation = "MULTIPLY"
    nt.links.new(dr.outputs["Result"], dm.inputs[0])
    nt.links.new(near.outputs["Result"], dm.inputs[1])
    dustc = n.new("ShaderNodeMix")
    dustc.data_type = "RGBA"
    nt.links.new(dm.outputs[0], dustc.inputs[0])
    dustc.inputs[6].default_value = (0, 0, 0, 1)
    dustc.inputs[7].default_value = (0.5, 0.26, 0.07, 1)
    gsum = n.new("ShaderNodeMix")
    gsum.data_type, gsum.blend_type = "RGBA", "ADD"
    gsum.inputs[0].default_value = 1.0
    nt.links.new(bandc.outputs[2], gsum.inputs[6])
    nt.links.new(dustc.outputs[2], gsum.inputs[7])
    # pick: black, navy or galaxy
    m1 = n.new("ShaderNodeMix")
    m1.data_type = "RGBA"
    nt.links.new(navy.outputs[0], m1.inputs[0])
    m1.inputs[6].default_value = (0, 0, 0, 1)
    nt.links.new(hc.outputs[2], m1.inputs[7])
    m2 = n.new("ShaderNodeMix")
    m2.data_type = "RGBA"
    nt.links.new(gal.outputs[0], m2.inputs[0])
    nt.links.new(m1.outputs[2], m2.inputs[6])
    nt.links.new(gsum.outputs[2], m2.inputs[7])
    bg = n.new("ShaderNodeBackground")
    nt.links.new(m2.outputs[2], bg.inputs[0])
    nt.links.new(bg.outputs[0], out.inputs[0])
    return navy, gal, bn


def stars(n, radius, color, strength, seed):
    rnd = random.Random(seed)
    pts = [Vector((rnd.gauss(0, 1), rnd.gauss(0, 1), rnd.gauss(0, 1))).normalized() * radius for _ in range(n)]
    rads = [radius * 0.0009 * (0.45 + rnd.random() ** 10 * 3.0) for _ in range(n)]
    return points_object(f"stars{seed}", pts, rads, emission(f"star{seed}", color, strength))


# ------------------------------------------------------------------ cameras, shot by shot
def cam_A(t):
    d = 47.0 - 4.0 * smooth(0.0, TB, t)
    rot = math.radians(-8 + 10 * t / TB)
    up = Vector((-math.sin(rot), math.cos(rot), 0))
    return Vector((0, -1.5, d)), Vector((0, -1.5, 0)), up


def cam_B(t, keys):
    eye = catmull([(k[0], k[1]) for k in keys], t)
    tgt = catmull([(k[0], k[2]) for k in keys], t)
    return eye, tgt, Vector((0, 0, 1))


def cam_C(t):
    s, T, N, B = sun_frame(t)
    side1 = (-N * 0.92 + B * 0.42 - T * 0.25).normalized()
    side2 = (-N * 1.0 + B * 0.12 + T * 0.05).normalized()
    front = (T * 1.0 + B * 0.25 + N * 0.18).normalized()
    close = (T * 0.55 - N * 0.75 + B * 0.25).normalized()
    keys = [(6.0, side1, 34.0, -4.5), (7.3, side1, 31.0, -5.0), (8.1, side2, 32.0, -6.5), (8.25, side2, 32.0, -6.5),
            (8.6, front, 24.0, -6.0), (10.0, front, 17.0, -4.0), (10.25, close, 7.0, -1.5), (10.8, close, 5.2, -1.2)]
    dirs = [(k[0], k[1]) for k in keys]
    d = catmull(dirs, t).normalized()
    dist = catmull([(k[0], k[2]) for k in keys], t)
    back = catmull([(k[0], k[3]) for k in keys], t)
    lift = 4.5 * (1 - smooth(8.2, 8.6, t))                  # side views: the Sun sits high in the frame
    tgt = s + T * back - B * lift
    roll = 0.42 * (1 - smooth(8.2, 8.6, t))                # side views lean, so the Sun's path runs diagonally
    return tgt + d * dist, tgt, Quaternion(-d, roll) @ B


def cam_D(t):
    s, T, N, B = sun_frame(t)
    u = smooth(TD, SECONDS, t)
    d = (N * 0.55 + B * 0.78 - T * 0.3).normalized()
    dist = 42.0 + 48.0 * u
    tgt = s - T * (14.0 + 26.0 * u)
    up = (T * -0.6 + B * 0.4 + N * 0.2).normalized()
    up = Quaternion(-d, -0.55) @ up
    return tgt + d * dist, tgt, up


def build():
    reset()
    sc = bpy.context.scene
    sc.eevee.taa_render_samples = 24
    navy, gal, bandn = world()
    st1 = stars(3500, 3000, (0.9, 0.93, 1.0), 2.0, 1)
    st2 = stars(1800, 3000, (0.45, 0.85, 1.0), 2.6, 2)
    sun = sphere("sun", R_SUN, sun_mat(), seg=128)
    cor, corm = corona()
    light = link(bpy.data.objects.new("light", bpy.data.lights.new("light", "POINT")))
    light.data.energy, light.data.use_shadow = 7000.0, False
    bodies, still_lines, rings, trails = [], [], [], []
    for p in PLANETS:
        ob = sphere(p[0], p[4], planet_mat(p[0] + "_m", p[5], p[6] or (0.8, 0.8, 0.8), p[7]), seg=96)
        ob.rotation_euler = (math.radians(70), 0, 0)
        if p[0] == "saturn":
            r = saturn_ring(p[4])
            r.parent = ob
        bodies.append((p, ob))
        inner = p[1] < 7
        still_lines.append((p, line_ob(p[0] + "_draw", (1.0, 0.62, 0.3) if inner else (0.92, 0.9, 0.95), 2.2)))
        rings.append((p, line_ob(p[0] + "_ring", (1.0, 0.66, 0.22), 1.5)))
        trails.append((p, line_ob(p[0] + "_trail", BLUE, 1.35)))
    sun_trail = line_ob("sun_trail", (1.0, 0.8, 0.35), 2.2)
    rnd = random.Random(7)
    NDUST = 700
    dust = [(rnd.random(), Vector((rnd.gauss(0, 1), rnd.gauss(0, 1), rnd.gauss(0, 1))).normalized(),
             rnd.uniform(0.008, 0.025)) for _ in range(NDUST)]
    dust_ob = points_object("dust", [(0, 0, 0)] * NDUST, [0.0] * NDUST, emission("dust_m", (1.0, 0.7, 0.25), 2.4))
    cam = link(bpy.data.objects.new("cam", bpy.data.cameras.new("cam")))
    cam.data.angle = math.radians(50)
    cam.data.clip_start, cam.data.clip_end = 0.02, 20000
    sc.camera = cam
    # shot B keys: past Earth, then the Sun up close, then pulling back over the golden rings
    earth = PLANETS[2]

    def around(t, az, el, dist, side=0.0):
        e = still_pos(earth, t).normalized()
        tang = Vector((-e.y, e.x, 0))
        dvec = (e * math.cos(az) + tang * math.sin(az)) * math.cos(el) + Vector((0, 0, math.sin(el)))
        tgt = tang * side
        return dvec * dist, tgt
    a_eye, a_tgt, _ = cam_A(TB)
    ev, tg = around(3.75, 0.5, 0.45, 9.0, 0.4)
    bkeys = [(TB - 0.4, cam_A(TB - 0.4)[0], cam_A(TB - 0.4)[1]), (TB, a_eye, a_tgt), (3.75, ev, tg)]
    for tk, az, el, dist, side in [(4.15, 0.35, 0.05, 5.4, 1.0), (4.7, 0.25, 0.1, 9.5, 0.6),
                                   (5.4, 0.12, 0.2, 21.0, 0.0), (6.0, 0.05, 0.26, 29.0, 0.0)]:
        ev, tg = around(tk, az, el, dist, side)
        bkeys.append((tk, ev, tg))

    def at(f):
        t = f / FPS
        sc.frame_set(f + 1)
        real = t >= TC
        if t < TB:
            eye, tgt, up = cam_A(t)
        elif t < TC:
            eye, tgt, _ = cam_B(t, bkeys)
            w = smooth(TB, 3.8, t)                         # the view turns from straight down to level
            up = (cam_A(TB)[2] * (1 - w) + Vector((0, 0, 1)) * w).normalized()
        elif t < TD:
            eye, tgt, up = cam_C(t)
        else:
            eye, tgt, up = cam_D(t)
        look_at(cam, eye, tgt, up)
        cam.data.angle = math.radians(42 + 8 * smooth(TB, 3.9, t))
        st1.location = st2.location = eye
        navy.outputs[0].default_value = 1.0 - smooth(TB - 0.1, TB + 0.35, t)
        gal.outputs[0].default_value = smooth(TD, TD + 0.8, t)
        if t >= TD - 0.1:
            fwd = (tgt - eye).normalized()
            right = fwd.cross(up).normalized()
            for k, v in enumerate(right):
                bandn.inputs[k].default_value = v
        s = sun_frame(t)[0] if real else Vector((0, 0, 0))
        sun.location = light.location = s
        sun.rotation_euler[2] = t * 0.15
        for m in (sun.data.materials[0], corm):
            m.node_tree.nodes["time"].outputs[0].default_value = t * 0.12
        to_cam = (eye - s).normalized()
        cor.location = s - to_cam * 0.05
        cor.rotation_quaternion = to_cam.to_track_quat("Z", "Y")
        corm.node_tree.nodes["gain"].inputs[1].default_value = 1.4 if t < TB else (3.0 if not real else 1.6)
        for p, ob in bodies:
            ob.location = real_pos(p, t) if real else still_pos(p, t)
            ob.rotation_euler[2] = t * 1.2
            sd = ob.data.materials[0].node_tree.nodes["sundir"]
            for k, v in enumerate((s - ob.location).normalized()):
                sd.inputs[k].default_value = v
        # shot A: each planet draws its orbit as it goes
        hand = smooth(TB - 0.05, TB + 0.35, t)
        for p, ob in still_lines:
            ob.hide_render = hand >= 1.0
            if hand < 1.0:
                a1 = still_angle(p, t)
                span = min(still_angle(p, min(t, TB)) - math.pi / 2, 2 * math.pi * 0.995)
                n = max(2, int(220 * span / (2 * math.pi)) + 2)
                pts = [Vector((p[1] * math.cos(a1 - span * (1 - i / (n - 1))),
                               p[1] * math.sin(a1 - span * (1 - i / (n - 1))), 0)) for i in range(n)]
                fades = [(0.45 + 0.55 * (i / (n - 1)) ** 3) * (1 - hand) for i in range(n)]
                strip(ob, pts, eye, 2.2, fades)
        # shot B: golden rings
        for p, ob in rings:
            ob.hide_render = not (hand > 0 and t < TC)
            if hand > 0 and t < TC:
                pts = [Vector((p[1] * math.cos(2 * math.pi * i / 360), p[1] * math.sin(2 * math.pi * i / 360), 0))
                       for i in range(361)]
                strip(ob, pts, eye, 3.2, [hand] * 361)
        # in reality: spirals behind each planet, the Sun's bright wake
        L = 9.0 if t < TD else 9.0 + 26.0 * smooth(TD, SECONDS, t)
        for p, ob in trails:
            ob.hide_render = not real
            if real:
                n = int(min(2600, 60 + 110 * L / p[3]))
                pts = [real_pos(p, t - L + L * i / (n - 1)) for i in range(n)]
                fades = [(i / (n - 1)) ** 0.9 for i in range(n)]
                strip(ob, pts, eye, 3.4 if t < TD else 2.6, fades)
        sun_trail.hide_render = not real
        if real:
            Ls = 14.0 if t < TD else 14.0 + 120.0 * smooth(TD, SECONDS, t)
            n = 240
            pts = [sun_frame(t - Ls * (1 - i / (n - 1)) ** 1.6)[0] for i in range(n)]
            dt = [Ls * (1 - i / (n - 1)) ** 1.6 for i in range(n)]
            fades = [0.25 + 0.75 * (i / (n - 1)) ** 2.0 for i in range(n)]
            wake = smooth(10.0, 10.3, t) * (1 - smooth(TD - 0.05, TD + 0.3, t))   # a glowing wake, close up only
            ww = [R_SUN * 0.9 * wake * max(0.0, 1 - d / 1.2) ** 2 for d in dt]
            strip(sun_trail, pts, eye, 5.0 if t < TD else 7.0, fades, ww)
        # gold dust shed behind the Sun (close shots)
        show = 10.0 <= t < TD
        co, rad = [], []
        for u, off, size in dust:
            if show:
                back = u * 2.2
                sp, T_, N_, B_ = sun_frame(t - back)
                spin = Quaternion(T_, t * 0.8 + u * 9)
                co.append(sp + (spin @ off) * (R_SUN * (0.9 + 2.6 * u)))
                rad.append(size * (1 - 0.6 * u))
            else:
                co.append(eye + Vector((0, 0, -500)))
                rad.append(0.0)
        dust_ob.data.vertices.foreach_set("co", [c for p_ in co for c in p_])
        dust_ob.data.attributes["rad"].data.foreach_set("value", rad)
        dust_ob.data.update()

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
