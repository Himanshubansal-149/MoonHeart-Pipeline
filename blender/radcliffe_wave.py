"""Blender scene, 34 s: "We flew through it" — the Radcliffe Wave and Orion's star nursery.

The solar system (planets on helix trails, as in planets_snap36.py) rides beside the Radcliffe Wave, a long
rippling ribbon of pink star-forming gas over the Milky Way's disc. Time rewinds, the Sun drifts through Orion's
star nursery 14 million years ago, then the camera pulls out to the whole galaxy and dives back to the opening
view, so the Short loops.

Run with Blender:  blender -b --factory-startup --python blender/radcliffe_wave.py -- <out_dir> [frames|a-b|all]
Writes f0001.png... and f0001.json (screen positions for the labels). PREVIEW=1 renders small and fast.
Textures: NASA (public domain), Solar System Scope (CC BY 4.0), Milky Way map by Nick Risinger after
NASA/JPL-Caltech/R. Hurt (public domain); see textures/credits.json.
"""
import json
import math
import os
import random
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
import bpy  # noqa: E402
from bpy_extras.object_utils import world_to_camera_view  # noqa: E402
from mathutils import Quaternion, Vector, noise  # noqa: E402

from blib import FPS, H, TEX, emission, glass, link, look_at, material, planet_mat, points_object, reset, sphere  # noqa

ARGS = sys.argv[sys.argv.index("--") + 1:]
OUT = Path(ARGS[0])
SECONDS = 34.0
FRAMES = int(FPS * SECONDS)
if len(ARGS) < 2 or ARGS[1] == "all":
    ONLY, RANGE = None, False
elif "-" in ARGS[1]:
    _a, _b = map(int, ARGS[1].split("-"))
    ONLY, RANGE = list(range(_a, _b + 1)), True
else:
    ONLY, RANGE = [int(x) for x in ARGS[1].split(",")], False

SSS = "sss/"
R_SUN = 1.3
PLANETS = [  # name, orbit radius, -, period (clock seconds), size, texture
    ("mercury", 3.0, 0, 1.35, 0.22, "mercury.png"),
    ("venus", 4.1, 0, 2.1, 0.36, SSS + "2k_venus_atmosphere.jpg"),
    ("earth", 5.3, 0, 3.0, 0.4, SSS + "2k_earth_daymap.jpg"),
    ("mars", 6.6, 0, 4.3, 0.29, "mars.jpg"),
    ("jupiter", 9.0, 0, 9.7, 0.88, "jupiter.jpg"),
    ("saturn", 11.6, 0, 15.0, 0.74, SSS + "2k_saturn.jpg"),
    ("uranus", 14.2, 0, 22.0, 0.5, SSS + "2k_uranus.jpg"),
    ("neptune", 16.8, 0, 30.0, 0.48, SSS + "2k_neptune.jpg"),
]
CREAM_CORE, CREAM_GLOW = (1.0, 0.95, 0.86), (0.55, 0.6, 0.85)
GOLD = (1.0, 0.66, 0.22)
PLANE = math.radians(30)

# ------------------------------------------------------------------ the galaxy and the Sun's road through it
G = 2774.0                       # the map's width in scene units (1 unit ~ 50 light-years)
DISC_Z = -30.0                   # the disc sits below the wave (heights are exaggerated)
S0 = Vector((0.0, -520.0, 0.0))  # the Sun today, 26,000 light-years from the centre
T = Vector((-1.0, 0.0, 0.0))     # direction of travel round the galaxy
N = Vector((0.0, 1.0, 0.0))      # towards the galactic centre
B = Vector((0.0, 0.0, 1.0))
SPEED = 2.6                      # units per clock second
C0 = 40.0                        # clock today; the Sun is at S0
C_NEB = 10.0                     # clock when the Sun is in the heart of Orion's nursery (14 million years ago)
X_NEB = SPEED * (C_NEB - C0)     # -78: the nursery lies behind us on our road
T_RW0, T_RW1 = 9.0, 10.6         # rewind
T_OUT = 20.6                     # pull-out to the galaxy starts
C_RW_END = 3.0                   # clock after the rewind (17.5 million years ago)
WAVE_OMEGA = 2 * math.pi * 3 / SECONDS   # three ripples in the Short, so the end matches the start


def smooth(a, b, t):
    u = max(0.0, min(1.0, (t - a) / (b - a)))
    return u * u * (3 - 2 * u)


def _rate(t, rw, ff):
    """How fast the clock runs at video time t (1 = normal; negative = rewinding)."""
    r = 1.0
    r += (-rw - 1.0) * smooth(T_RW0, T_RW0 + 0.35, t)
    r += (rw + 1.4) * smooth(T_RW1 - 0.45, T_RW1, t)
    r += ff * smooth(T_OUT + 1.0, T_OUT + 3.5, t) * (1 - smooth(T_OUT + 6.5, T_OUT + 9.5, t))
    r += -0.4 * smooth(T_OUT + 7.0, SECONDS - 1.0, t)
    return r


_STEP = 1 / 300


def _clock_table(rw, ff):
    tab = [C0]
    for i in range(int(SECONDS / _STEP) + 2):
        tab.append(tab[-1] + _rate(i * _STEP, rw, ff) * _STEP)
    return tab


def _solve():
    """Rewind speed so the clock lands on C_RW_END; fast-forward so it is back at C0 when the Short ends."""
    lo, hi = 1.0, 200.0
    for _ in range(50):
        mid = (lo + hi) / 2
        tab = _clock_table(mid, 0.0)
        (lo, hi) = (mid, hi) if tab[int(T_RW1 / _STEP)] > C_RW_END else (lo, mid)
    rw = (lo + hi) / 2
    lo, hi = -5.0, 50.0
    for _ in range(50):
        mid = (lo + hi) / 2
        tab = _clock_table(rw, mid)
        (lo, hi) = (mid, hi) if tab[-2] < C0 else (lo, mid)
    return rw, (lo + hi) / 2


RW, FF = _solve()
_CLK = _clock_table(RW, FF)


def clock(t):
    x = max(0.0, t) / _STEP
    i = min(int(x), len(_CLK) - 2)
    return _CLK[i] + (_CLK[i + 1] - _CLK[i]) * (x - i)


def sun_at(c):
    return S0 + T * (SPEED * (c - C0))


def planet_pos(p, c):
    a = 2 * math.pi * c / p[3] + sum(map(ord, p[0])) % 628 / 100
    U, V = N, B * math.cos(PLANE) + T * math.sin(PLANE)
    return sun_at(c) + U * (p[1] * math.cos(a)) + V * (p[1] * math.sin(a))


def wave_base(x):
    """The wave's centre line at distance x along our road (x=0: the Sun today), in road coordinates."""
    y = (x - X_NEB) * (14.0 / -X_NEB) + 4.0 * math.sin((x - X_NEB) / 38.0)
    return y


def wave_amp(x):
    e = max(0.0, min(1.0, (x + 140) / 50)) * max(0.0, min(1.0, (130 - x) / 50))
    return 17.0 * e


def wave_z(x, t):
    return wave_amp(x) * math.sin(2 * math.pi * x / 120.0 - WAVE_OMEGA * t + 0.6)


def road(x, y, z):
    return S0 + T * x + N * y + B * z


def myr(t):
    """'Million years ago' shown on screen."""
    if t < T_RW1:
        return 17.5 * smooth(T_RW0, T_RW1, t) ** 0.7
    return 14.0 - (clock(t) - C_NEB) * 0.5


# ------------------------------------------------------------------ materials (glow lines as in planets_snap36)
def glow_mat(name, color, strength):
    def b(nt):
        n = nt.nodes
        a = n.new("ShaderNodeAttribute")
        a.attribute_name = "fade"
        m = n.new("ShaderNodeMath")
        m.operation = "MULTIPLY"
        m.inputs[1].default_value = strength
        nt.links.new(a.outputs["Fac"], m.inputs[0])
        e = n.new("ShaderNodeEmission")
        e.inputs[0].default_value = (*color, 1)
        nt.links.new(m.outputs[0], e.inputs[1])
        tr = n.new("ShaderNodeBsdfTransparent")
        add = n.new("ShaderNodeAddShader")
        nt.links.new(e.outputs[0], add.inputs[0])
        nt.links.new(tr.outputs[0], add.inputs[1])
        return add.outputs[0]
    m = material(name, b)
    m.surface_render_method = "BLENDED"
    return m


def neon(name, core, glow, sc=1.0):
    obs = []
    for part, col, st in (("glow", glow, 0.3 * sc), ("core", core, 1.4 * sc)):
        ob = link(bpy.data.objects.new(f"{name}_{part}", bpy.data.meshes.new(f"{name}_{part}")))
        ob.data.materials.append(glow_mat(f"{name}_{part}_m", col, st))
        obs.append(ob)
    return obs


def strip(ob, pts, eye, px, fades):
    n = len(pts)
    k = 2 * math.tan(bpy.context.scene.camera.data.angle / 2) / H
    verts, faces, fade = [], [], []
    for i, p in enumerate(pts):
        d = pts[min(i + 1, n - 1)] - pts[max(i - 1, 0)]
        to_cam = eye - p
        side = d.cross(to_cam)
        if side.length < 1e-12:
            side = Vector((0, 0, 1))
        side = side.normalized() * (k * to_cam.length * px / 2)
        verts += [p - side, p + side]
        fade += [fades[i], fades[i]]
        if i:
            j = 2 * i
            faces.append((j - 2, j - 1, j + 1, j))
    me = ob.data
    me.clear_geometry()
    me.from_pydata(verts, [], faces)
    me.attributes.new("fade", "FLOAT", "POINT").data.foreach_set("value", fade)


def set_neon(obs, pts, eye, px, fades):
    strip(obs[0], pts, eye, px * 4.5, fades)
    strip(obs[1], pts, eye, px, fades)


def hide_neon(obs, hide):
    for ob in obs:
        ob.hide_render = hide


def sun_mat():
    def b(nt):
        n = nt.nodes
        uv = n.new("ShaderNodeTexCoord")
        tm = n.new("ShaderNodeValue")
        tm.name = "time"
        boil = n.new("ShaderNodeTexNoise")
        boil.noise_dimensions = "4D"
        boil.inputs["Scale"].default_value = 6.0
        boil.inputs["Detail"].default_value = 4.0
        nt.links.new(uv.outputs["Object"], boil.inputs["Vector"])
        nt.links.new(tm.outputs[0], boil.inputs["W"])
        off = n.new("ShaderNodeVectorMath")
        off.operation = "MULTIPLY_ADD"
        nt.links.new(boil.outputs["Color"], off.inputs[0])
        off.inputs[1].default_value = (0.012, 0.012, 0.0)
        nt.links.new(uv.outputs["UV"], off.inputs[2])
        tex = n.new("ShaderNodeTexImage")
        tex.image = bpy.data.images.load(str(TEX / SSS / "2k_sun.jpg"))
        nt.links.new(off.outputs[0], tex.inputs[0])
        lw = n.new("ShaderNodeLayerWeight")
        lw.inputs["Blend"].default_value = 0.35
        rim = n.new("ShaderNodeMix")
        rim.data_type = "RGBA"
        nt.links.new(lw.outputs["Facing"], rim.inputs[0])
        nt.links.new(tex.outputs[0], rim.inputs[6])
        rim.inputs[7].default_value = (1.0, 0.86, 0.32, 1)
        em = n.new("ShaderNodeEmission")
        em.inputs[1].default_value = 2.1
        nt.links.new(rim.outputs[2], em.inputs[0])
        return em.outputs[0]
    return material("sun_m", b)


def corona_card(name, size, flames):
    def b(nt):
        n = nt.nodes
        tc = n.new("ShaderNodeTexCoord")
        tm = n.new("ShaderNodeValue")
        tm.name = "time"
        r = n.new("ShaderNodeVectorMath")
        r.operation = "LENGTH"
        nt.links.new(tc.outputs["Object"], r.inputs[0])
        fall = n.new("ShaderNodeMapRange")
        fall.inputs["From Min"].default_value = R_SUN * 0.96
        fall.inputs["From Max"].default_value = R_SUN * (1.75 if flames else 2.7)
        fall.inputs["To Min"].default_value, fall.inputs["To Max"].default_value = 1.0, 0.0
        nt.links.new(r.outputs["Value"], fall.inputs["Value"])
        pw = n.new("ShaderNodeMath")
        pw.operation = "POWER"
        nt.links.new(fall.outputs["Result"], pw.inputs[0])
        pw.inputs[1].default_value = 2.4 if flames else 2.6
        amt = pw
        if flames:
            nrm = n.new("ShaderNodeVectorMath")
            nrm.operation = "NORMALIZE"
            nt.links.new(tc.outputs["Object"], nrm.inputs[0])
            sc = n.new("ShaderNodeVectorMath")
            sc.operation = "SCALE"
            sc.inputs["Scale"].default_value = 3.2
            nt.links.new(nrm.outputs[0], sc.inputs[0])
            sep = n.new("ShaderNodeSeparateXYZ")
            nt.links.new(sc.outputs[0], sep.inputs[0])
            rz = n.new("ShaderNodeMath")
            rz.operation = "MULTIPLY_ADD"
            nt.links.new(r.outputs["Value"], rz.inputs[0])
            rz.inputs[1].default_value = 1.1
            nt.links.new(tm.outputs[0], rz.inputs[2])
            cmb = n.new("ShaderNodeCombineXYZ")
            nt.links.new(sep.outputs[0], cmb.inputs[0])
            nt.links.new(sep.outputs[1], cmb.inputs[1])
            nt.links.new(rz.outputs[0], cmb.inputs[2])
            nz = n.new("ShaderNodeTexNoise")
            nz.inputs["Scale"].default_value = 1.2
            nz.inputs["Detail"].default_value = 6.0
            nz.inputs["Roughness"].default_value = 0.62
            nz.inputs["Distortion"].default_value = 0.8
            nt.links.new(cmb.outputs[0], nz.inputs["Vector"])
            st = n.new("ShaderNodeMapRange")
            st.inputs["From Min"].default_value, st.inputs["From Max"].default_value = 0.47, 0.7
            nt.links.new(nz.outputs["Fac"], st.inputs["Value"])
            mul = n.new("ShaderNodeMath")
            mul.operation = "MULTIPLY"
            nt.links.new(st.outputs["Result"], mul.inputs[0])
            nt.links.new(pw.outputs[0], mul.inputs[1])
            amt = mul
        gain = n.new("ShaderNodeMath")
        gain.name = "gain"
        gain.operation = "MULTIPLY"
        nt.links.new(amt.outputs[0], gain.inputs[0])
        gain.inputs[1].default_value = 1.0
        em = n.new("ShaderNodeEmission")
        em.inputs[0].default_value = (1.0, 0.62, 0.16, 1) if flames else (1.0, 0.55, 0.15, 1)
        nt.links.new(gain.outputs[0], em.inputs[1])
        tr = n.new("ShaderNodeBsdfTransparent")
        add = n.new("ShaderNodeAddShader")
        nt.links.new(em.outputs[0], add.inputs[0])
        nt.links.new(tr.outputs[0], add.inputs[1])
        return add.outputs[0]
    m = material(name + "_m", b)
    m.surface_render_method = "BLENDED"
    s = R_SUN * size
    me = bpy.data.meshes.new(name)
    me.from_pydata([(-s, -s, 0), (s, -s, 0), (s, s, 0), (-s, s, 0)], [], [(0, 1, 2, 3)])
    ob = link(bpy.data.objects.new(name, me))
    ob.data.materials.append(m)
    ob.rotation_mode = "QUATERNION"
    ob.visible_shadow = False
    return ob, m


def clouds_mat():
    def b(nt):
        n = nt.nodes
        tex = n.new("ShaderNodeTexImage")
        tex.image = bpy.data.images.load(str(TEX / SSS / "2k_earth_clouds.jpg"))
        geo = n.new("ShaderNodeNewGeometry")
        sd = n.new("ShaderNodeCombineXYZ")
        sd.name = "sundir"
        dot = n.new("ShaderNodeVectorMath")
        dot.operation = "DOT_PRODUCT"
        nt.links.new(geo.outputs["Normal"], dot.inputs[0])
        nt.links.new(sd.outputs[0], dot.inputs[1])
        lit = n.new("ShaderNodeMapRange")
        lit.inputs["From Min"].default_value, lit.inputs["From Max"].default_value = -0.15, 1.0
        lit.inputs["To Min"].default_value, lit.inputs["To Max"].default_value = 0.03, 1.35
        nt.links.new(dot.outputs["Value"], lit.inputs["Value"])
        e = n.new("ShaderNodeEmission")
        e.inputs[0].default_value = (1, 1, 1, 1)
        nt.links.new(lit.outputs["Result"], e.inputs[1])
        tr = n.new("ShaderNodeBsdfTransparent")
        mix = n.new("ShaderNodeMixShader")
        nt.links.new(tex.outputs[0], mix.inputs[0])
        nt.links.new(tr.outputs[0], mix.inputs[1])
        nt.links.new(e.outputs[0], mix.inputs[2])
        return mix.outputs[0]
    m = material("clouds_m", b)
    m.surface_render_method = "BLENDED"
    return m


def saturn_rings(size):
    inner, outer, seg = size * 1.24, size * 2.3, 192
    verts, faces = [], []
    for i in range(seg + 1):
        a = 2 * math.pi * i / seg
        verts += [(inner * math.cos(a), inner * math.sin(a), 0), (outer * math.cos(a), outer * math.sin(a), 0)]
    for i in range(seg):
        j = 2 * i
        faces.append((j, j + 1, j + 3, j + 2))
    me = bpy.data.meshes.new("rings")
    me.from_pydata(verts, [], faces)
    uv = me.uv_layers.new(name="UVMap")
    for poly in me.polygons:
        for li in poly.loop_indices:
            vi = me.loops[li].vertex_index
            uv.data[li].uv = ((vi % 2) * 0.999 + 0.0005, 0.5)
    ob = link(bpy.data.objects.new("rings", me))

    def b(nt):
        n = nt.nodes
        tex = n.new("ShaderNodeTexImage")
        tex.image = bpy.data.images.load(str(TEX / SSS / "2k_saturn_ring_alpha.png"))
        tex.extension = "EXTEND"
        e = n.new("ShaderNodeEmission")
        e.inputs[1].default_value = 0.95
        nt.links.new(tex.outputs["Color"], e.inputs[0])
        tr = n.new("ShaderNodeBsdfTransparent")
        mix = n.new("ShaderNodeMixShader")
        nt.links.new(tex.outputs["Alpha"], mix.inputs[0])
        nt.links.new(tr.outputs[0], mix.inputs[1])
        nt.links.new(e.outputs[0], mix.inputs[2])
        return mix.outputs[0]
    m = material("rings_m", b)
    m.surface_render_method = "BLENDED"
    ob.data.materials.append(m)
    return ob


def glow_points_mat(name, strength):
    """Additive glowing points coloured by the per-point 'col' attribute; overall gain in node 'gain'."""
    def b(nt):
        n = nt.nodes
        a = n.new("ShaderNodeAttribute")
        a.attribute_name = "col"
        g = n.new("ShaderNodeValue")
        g.name = "gain"
        g.outputs[0].default_value = strength
        cd = n.new("ShaderNodeCameraData")             # points right by the lens fade (no big blocky dots)
        nr = n.new("ShaderNodeMapRange")
        nr.inputs["From Min"].default_value, nr.inputs["From Max"].default_value = 6.0, 24.0
        nt.links.new(cd.outputs["View Distance"], nr.inputs["Value"])
        gm = n.new("ShaderNodeMath")
        gm.operation = "MULTIPLY"
        nt.links.new(g.outputs[0], gm.inputs[0])
        nt.links.new(nr.outputs["Result"], gm.inputs[1])
        e = n.new("ShaderNodeEmission")
        nt.links.new(a.outputs["Color"], e.inputs[0])
        nt.links.new(gm.outputs[0], e.inputs[1])
        tr = n.new("ShaderNodeBsdfTransparent")
        add = n.new("ShaderNodeAddShader")
        nt.links.new(e.outputs[0], add.inputs[0])
        nt.links.new(tr.outputs[0], add.inputs[1])
        return add.outputs[0]
    m = material(name, b)
    m.surface_render_method = "BLENDED"
    return m


def cloud(name, coords, radii, colors, strength):
    return points_object(name, coords, radii, glow_points_mat(name + "_m", strength), colors)


def disc_mat():
    """The Milky Way map, glowing; dark parts see-through. Close up, fine mottling adds detail the map lacks."""
    def b(nt):
        n = nt.nodes
        tc = n.new("ShaderNodeTexCoord")
        tex = n.new("ShaderNodeTexImage")
        tex.image = bpy.data.images.load(str(TEX / "galaxy" / "milky_way_faceon.jpg"))
        tex.interpolation = "Cubic"
        nt.links.new(tc.outputs["UV"], tex.inputs[0])
        nz = n.new("ShaderNodeTexNoise")
        nz.inputs["Scale"].default_value = 0.09
        nz.inputs["Detail"].default_value = 8.0
        nz.inputs["Roughness"].default_value = 0.62
        nt.links.new(tc.outputs["Object"], nz.inputs["Vector"])
        mot = n.new("ShaderNodeMapRange")
        mot.inputs["From Min"].default_value, mot.inputs["From Max"].default_value = 0.3, 0.72
        mot.inputs["To Min"].default_value, mot.inputs["To Max"].default_value = 0.25, 1.9
        nt.links.new(nz.outputs["Fac"], mot.inputs["Value"])
        cd = n.new("ShaderNodeCameraData")                 # the mottling fades out far away (no shimmer)
        far = n.new("ShaderNodeMapRange")
        far.inputs["From Min"].default_value, far.inputs["From Max"].default_value = 250.0, 900.0
        far.inputs["To Min"].default_value, far.inputs["To Max"].default_value = 0.0, 1.0
        nt.links.new(cd.outputs["View Distance"], far.inputs["Value"])
        mm = n.new("ShaderNodeMix")
        mm.data_type = "FLOAT"
        nt.links.new(far.outputs["Result"], mm.inputs[0])
        nt.links.new(mot.outputs["Result"], mm.inputs[2])
        mm.inputs[3].default_value = 1.0
        mul = n.new("ShaderNodeMix")
        mul.data_type, mul.blend_type = "RGBA", "MULTIPLY"
        mul.inputs[0].default_value = 1.0
        nt.links.new(tex.outputs[0], mul.inputs[6])
        cc = n.new("ShaderNodeCombineColor")
        for k in range(3):
            nt.links.new(mm.outputs[0], cc.inputs[k])
        nt.links.new(cc.outputs[0], mul.inputs[7])
        hs = n.new("ShaderNodeHueSaturation")
        hs.inputs["Saturation"].default_value = 1.35
        tint = n.new("ShaderNodeMix")
        tint.data_type, tint.blend_type = "RGBA", "MULTIPLY"
        tint.inputs[0].default_value = 1.0
        nt.links.new(mul.outputs[2], tint.inputs[6])
        tint.inputs[7].default_value = (0.72, 0.9, 1.35, 1)
        nt.links.new(tint.outputs[2], hs.inputs["Color"])
        g = n.new("ShaderNodeValue")
        g.name = "gain"
        g.outputs[0].default_value = 1.0
        e = n.new("ShaderNodeEmission")
        nt.links.new(hs.outputs[0], e.inputs[0])
        nt.links.new(g.outputs[0], e.inputs[1])
        tr = n.new("ShaderNodeBsdfTransparent")
        add = n.new("ShaderNodeAddShader")
        nt.links.new(e.outputs[0], add.inputs[0])
        nt.links.new(tr.outputs[0], add.inputs[1])
        return add.outputs[0]
    m = material("disc_m", b)
    m.surface_render_method = "BLENDED"
    return m


def disc():
    s = G / 2
    me = bpy.data.meshes.new("disc")
    me.from_pydata([(-s, -s, 0), (s, -s, 0), (s, s, 0), (-s, s, 0)], [], [(0, 1, 2, 3)])
    uv = me.uv_layers.new(name="UVMap")
    for li, c in zip(range(4), ((0, 0), (1, 0), (1, 1), (0, 1))):
        uv.data[li].uv = c
    ob = link(bpy.data.objects.new("disc", me))
    ob.location = (0, 0, DISC_Z)
    m = disc_mat()
    ob.data.materials.append(m)
    return ob, m


def stars(n, radius, color, strength, seed, big=3.0):
    rnd = random.Random(seed)
    pts = [Vector((rnd.gauss(0, 1), rnd.gauss(0, 1), rnd.gauss(0, 1))).normalized() * radius for _ in range(n)]
    rads = [radius * 0.0008 * (0.45 + rnd.random() ** 10 * big) for _ in range(n)]
    return points_object(f"stars{seed}", pts, rads, emission(f"star{seed}", color, strength))


# ------------------------------------------------------------------ the wave, the nursery and the local stars
PINKS = np.array([(1.0, 0.32, 0.62), (1.0, 0.45, 0.72), (0.95, 0.2, 0.5), (1.0, 0.75, 0.88), (1.0, 0.95, 0.97)])


def make_wave():
    rng = np.random.default_rng(11)
    n = 150000
    xs = rng.uniform(-150, 140, n * 3)
    clump = np.array([0.5 + 0.5 * noise.noise(Vector((x / 9.0, 0.3, 1.7))) for x in xs])
    keep = rng.random(len(xs)) < (0.2 + 0.8 * clump ** 2)
    xs = xs[keep][:n]
    n = len(xs)
    wide = 1.0 + 0.6 * np.sin(xs / 23.0)
    dy = rng.normal(0, 3.3, n) * wide
    dz = rng.normal(0, 2.4, n) * wide
    kind = rng.choice(len(PINKS), n, p=[0.42, 0.28, 0.22, 0.06, 0.02])
    bright = rng.uniform(0.3, 1.0, n) ** 1.5
    col = PINKS[kind] * bright[:, None]
    rad = 0.035 + rng.random(n) ** 12 * 0.06
    base_y = np.array([wave_base(x) for x in xs]) + dy
    ob = cloud("wave", [(0, 0, 0)] * n, rad.tolist(), [tuple(c) for c in col], 2.4)
    return ob, xs, base_y, dz, rad


NEB_SIZE = Vector((46.0, 40.0, 30.0))


def nursery_volume():
    """Orion's star nursery as glowing gas: wispy pink outside, hot orange-white inside (an emission volume)."""
    me = bpy.data.meshes.new("nebvol")
    s = 1.0
    v = [(x, y, z) for x in (-s, s) for y in (-s, s) for z in (-s, s)]
    f = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]
    me.from_pydata(v, [], f)
    ob = link(bpy.data.objects.new("nebvol", me))
    ob.location = road(X_NEB, 0.0, 2.0)
    ob.scale = NEB_SIZE

    def b(nt):
        n = nt.nodes
        tc = n.new("ShaderNodeTexCoord")
        ln = n.new("ShaderNodeVectorMath")
        ln.operation = "LENGTH"
        nt.links.new(tc.outputs["Object"], ln.inputs[0])
        fall = n.new("ShaderNodeMapRange")
        fall.inputs["From Min"].default_value, fall.inputs["From Max"].default_value = 0.25, 1.0
        fall.inputs["To Min"].default_value, fall.inputs["To Max"].default_value = 1.0, 0.0
        nt.links.new(ln.outputs["Value"], fall.inputs["Value"])
        warp = n.new("ShaderNodeTexNoise")
        warp.inputs["Scale"].default_value = 1.3
        warp.inputs["Detail"].default_value = 3.0
        nt.links.new(tc.outputs["Object"], warp.inputs["Vector"])
        wv = n.new("ShaderNodeVectorMath")
        wv.operation = "MULTIPLY_ADD"
        nt.links.new(warp.outputs["Color"], wv.inputs[0])
        wv.inputs[1].default_value = (0.9, 0.9, 0.9)
        nt.links.new(tc.outputs["Object"], wv.inputs[2])
        nz = n.new("ShaderNodeTexNoise")
        nz.inputs["Scale"].default_value = 2.6
        nz.inputs["Detail"].default_value = 9.0
        nz.inputs["Roughness"].default_value = 0.66
        nz.inputs["Distortion"].default_value = 0.4
        nt.links.new(wv.outputs[0], nz.inputs["Vector"])
        wisp = n.new("ShaderNodeMapRange")
        wisp.inputs["From Min"].default_value, wisp.inputs["From Max"].default_value = 0.5, 0.78
        nt.links.new(nz.outputs["Fac"], wisp.inputs["Value"])
        pw = n.new("ShaderNodeMath")
        pw.operation = "POWER"
        pw.inputs[1].default_value = 1.8
        nt.links.new(wisp.outputs["Result"], pw.inputs[0])
        dens = n.new("ShaderNodeMath")
        dens.operation = "MULTIPLY"
        nt.links.new(pw.outputs[0], dens.inputs[0])
        nt.links.new(fall.outputs["Result"], dens.inputs[1])
        ramp = n.new("ShaderNodeValToRGB")
        cr = ramp.color_ramp
        cr.elements[0].position, cr.elements[0].color = 0.0, (0.55, 0.06, 0.25, 1)
        cr.elements[1].position, cr.elements[1].color = 0.55, (1.0, 0.36, 0.5, 1)
        e3 = cr.elements.new(0.85)
        e3.color = (1.0, 0.68, 0.42, 1)
        e4 = cr.elements.new(1.0)
        e4.color = (1.0, 0.92, 0.8, 1)
        core = n.new("ShaderNodeMath")
        core.operation = "MULTIPLY_ADD"
        nt.links.new(fall.outputs["Result"], core.inputs[0])
        core.inputs[1].default_value = 0.75
        nt.links.new(wisp.outputs["Result"], core.inputs[2])
        cm = n.new("ShaderNodeMath")
        cm.operation = "MULTIPLY"
        cm.inputs[1].default_value = 0.6
        nt.links.new(core.outputs[0], cm.inputs[0])
        nt.links.new(cm.outputs[0], ramp.inputs[0])
        g = n.new("ShaderNodeValue")
        g.name = "gain"
        g.outputs[0].default_value = 0.35
        st = n.new("ShaderNodeMath")
        st.operation = "MULTIPLY"
        nt.links.new(dens.outputs[0], st.inputs[0])
        nt.links.new(g.outputs[0], st.inputs[1])
        pv = n.new("ShaderNodeVolumePrincipled")
        pv.inputs["Density"].default_value = 0.0
        nt.links.new(ramp.outputs[0], pv.inputs["Emission Color"])
        nt.links.new(st.outputs[0], pv.inputs["Emission Strength"])
        return pv.outputs[0]

    m = bpy.data.materials.new("nebvol_m")
    m.use_nodes = True
    nt = m.node_tree
    for x in list(nt.nodes):
        nt.nodes.remove(x)
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    nt.links.new(b(nt), out.inputs["Volume"])
    ob.data.materials.append(m)
    return ob, m


def make_nursery():
    """Sparkle inside the nursery: dust glints and newborn stars (the gas itself is nursery_volume)."""
    rng = np.random.default_rng(5)
    centre = road(X_NEB, 0.0, 2.0)
    co, col, rad = [], [], []
    while len(co) < 26000:
        p = rng.normal(0, 0.45, 3)
        if np.linalg.norm(p) > 1:
            continue
        d = 0.5 + 0.5 * noise.fractal(Vector(p * 2.6), 0.7, 2.0, 4)
        if rng.random() > d ** 3:
            continue
        co.append(centre + Vector(p * np.array(NEB_SIZE[:])))
        col.append(tuple(np.array((1.0, 0.55, 0.65)) * rng.uniform(0.15, 0.6)))
        rad.append(0.025 + rng.random() ** 12 * 0.03)
    for _ in range(320):                            # newborn stars
        p = rng.normal(0, 1, 3) * np.array([15.0, 12.0, 9.0])
        co.append(centre + Vector(p))
        col.append((0.75, 0.88, 1.0) if rng.random() < 0.7 else (1.0, 0.9, 0.75))
        rad.append(rng.uniform(0.04, 0.07))
    return cloud("nursery", co, rad, [tuple(map(float, c)) for c in col], 2.0)


def make_local_stars():
    rng = np.random.default_rng(3)
    n = 60000
    r = 520 * np.sqrt(rng.random(n))
    a = rng.uniform(0, 2 * math.pi, n)
    co = np.stack([S0.x + r * np.cos(a), S0.y + r * np.sin(a), DISC_Z + 4 + rng.normal(0, 7, n)], 1)
    tint = rng.choice(4, n, p=[0.5, 0.3, 0.15, 0.05])
    cols = np.array([(0.75, 0.85, 1.0), (1.0, 1.0, 1.0), (1.0, 0.85, 0.65), (1.0, 0.35, 0.55)])[tint]
    cols *= rng.uniform(0.4, 1.0, n)[:, None]
    rad = 0.06 + rng.random(n) ** 14 * 0.16
    return cloud("localstars", co.tolist(), rad.tolist(), [tuple(c) for c in cols], 1.6)


# ------------------------------------------------------------------ cameras: (target, direction to eye, distance, up, lens)
def frame_dir(t_, n_, b_):
    return (T * t_ + N * n_ + B * b_).normalized()


def view_A(t, c):
    """Today, three-quarter view: the system in front of the wave, the galaxy's bulge on the horizon."""
    s = sun_at(c)
    az = 0.10 * t
    d = Quaternion(B, az) @ frame_dir(0.55, -0.78, 0.33)
    return s + N * 6.0 - T * 2.0, d, 46.0 - 1.2 * t, B, 50.0


def view_B(t, c):
    """Low along the wave: watch it ripple, rolling away towards Orion."""
    s = sun_at(c)
    u = smooth(4.0, 8.8, t)
    d = Quaternion(B, 0.35 * u) @ frame_dir(0.8, -0.42, 0.22 - 0.05 * u)
    tgt = s + N * (9.0 + 3.0 * u) - T * (6.0 + 6.0 * u)
    return tgt, d, 44.0 + 6.0 * u, B, 48.0


def view_C(t, c):
    """Rewind: close on the Sun, riding backwards with it."""
    s = sun_at(c)
    u = smooth(T_RW0, T_RW1, t)
    d = Quaternion(B, -0.6 * u) @ frame_dir(0.2, -0.85, 0.42)
    return s, d, 30.0 - 4.0 * u, B, 50.0


def view_D(t, c):
    """Inside the nursery: circling the Sun as the gas streams past."""
    s = sun_at(c)
    u = (t - T_RW1) / (T_OUT - T_RW1)
    d = Quaternion(B, -0.6 - 1.1 * u) @ frame_dir(0.2, -0.85, 0.42 - 0.12 * u)
    return s, d, 26.0 + 6.0 * smooth(15.0, T_OUT, t), B, 50.0


GAL_TGT = Vector((0.0, -170.0, DISC_Z))
FAR = 3500.0


def view_E(t, c):
    """Pull out to the whole galaxy; the wave becomes a small pink ripple near the Sun."""
    s = sun_at(c)
    u = smooth(T_OUT, T_OUT + 7.4, t)
    dist = math.exp(math.log(32.0) + (math.log(FAR) - math.log(32.0)) * u)
    w = smooth(0.25, 1.0, u)
    tgt = s.lerp(GAL_TGT, w)
    d0 = Quaternion(B, -1.7) @ frame_dir(0.2, -0.85, 0.30)
    d1 = Quaternion(B, 0.25) @ frame_dir(0.0, -0.62, 0.78)
    d = d0.lerp(d1, smooth(0.0, 0.8, u)).normalized()
    return tgt, d, dist, B, 50.0


T_DIVE = 29.0


def view_F(t, c):
    """Circle the galaxy a little, then dive back to the opening view (the Short loops)."""
    tgtE, dE, distE, _, _ = view_E(T_OUT + 7.4, c)
    v = smooth(T_OUT + 7.4, SECONDS, t)
    dE = (Quaternion(B, 0.22 * v) @ dE).normalized()
    w = smooth(T_DIVE, SECONDS, t)
    if w <= 0:
        return tgtE, dE, distE, B, 50.0
    tA, dA, distA, _, _ = view_A(0.0, c)
    k = w ** 1.4
    dist = math.exp(math.log(distE) + (math.log(distA) - math.log(distE)) * w)
    tgt = tgtE.lerp(tA, smooth(0.0, 0.85, k))
    return tgt, dE.lerp(dA, w).normalized(), dist, B, 50.0


SHOTS = [(0.0, view_A), (4.0, view_B), (T_RW0, view_C), (T_RW1, view_D), (T_OUT, view_E), (T_OUT + 7.4, view_F)]
BLENDS = {1: 1.6, 2: 0.7, 3: 0.5, 4: 0.5}


def mix(a, b, w):
    d = a[1].lerp(b[1], w).normalized()
    dist = math.exp(math.log(a[2]) + (math.log(b[2]) - math.log(a[2])) * w)
    return a[0].lerp(b[0], w), d, dist, a[3].lerp(b[3], w).normalized(), a[4] + (b[4] - a[4]) * w


def camera_at(t):
    c = clock(t)
    idx = max(i for i, (t0, _) in enumerate(SHOTS) if t0 <= t)
    cur = SHOTS[idx][1](t, c)
    nxt = idx + 1
    if nxt < len(SHOTS):
        t1, bl = SHOTS[nxt][0], BLENDS.get(nxt, 0.0)
        if bl and t >= t1 - bl:
            cur = mix(cur, SHOTS[nxt][1](t, c), smooth(t1 - bl, t1, t))
    tgt, d, dist, up, lens = cur
    return tgt + d * dist, tgt, up, lens


# ------------------------------------------------------------------ build and per-frame update
def build():
    reset()
    sc = bpy.context.scene
    sc.eevee.taa_render_samples = 32
    sc.view_settings.look = "Medium High Contrast"
    sc.world.node_tree.nodes["Background"].inputs[0].default_value = (0.0, 0.0, 0.0, 1)
    sparkle = stars(2200, 6000, (0.8, 0.88, 1.0), 2.4, 2, big=2.0)
    warm = stars(700, 6000, (1.0, 0.82, 0.62), 2.0, 6, big=1.5)
    dob, dm = disc()
    wave, wxs, wys, wdz, wrad = make_wave()
    nursery = make_nursery()
    nebvol, nebm = nursery_volume()
    sc.eevee.volumetric_tile_size = "4"
    sc.eevee.volumetric_samples = 96
    sc.eevee.volumetric_start, sc.eevee.volumetric_end = 0.5, 260.0
    local = make_local_stars()
    sun = sphere("sun", R_SUN, sun_mat(), seg=128)
    halo, halom = corona_card("halo", 3.0, False)
    flames, flamesm = corona_card("flames", 2.0, True)
    bodies = []
    for p in PLANETS:
        ob = sphere(p[0], p[4], planet_mat(p[0] + "_m", p[5], (0.8, 0.8, 0.8), None), seg=96)
        ob.rotation_mode = "XYZ"
        bodies.append((p, ob))
        if p[0] == "saturn":
            r = saturn_rings(p[4])
            r.parent = ob
            r.rotation_euler = (math.radians(-64), 0, 0)
    earth_ob = bodies[2][1]
    cl = sphere("clouds", PLANETS[2][4] * 1.012, clouds_mat(), seg=96)
    trails = [(p, neon(p[0] + "_trail", CREAM_CORE, CREAM_GLOW, 0.9)) for p in PLANETS]
    sun_trail = neon("sun_trail", (1.0, 0.9, 0.6), (1.0, 0.6, 0.15), 1.2)
    cam = link(bpy.data.objects.new("cam", bpy.data.cameras.new("cam")))
    cam.data.clip_start, cam.data.clip_end = 0.05, 30000
    sc.camera = cam
    wgain = bpy.data.materials["wave_m"].node_tree.nodes["gain"]
    lgain = bpy.data.materials["localstars_m"].node_tree.nodes["gain"]
    wco = np.zeros((len(wxs), 3))
    base_xyz = None

    def at(f):
        nonlocal base_xyz
        t = f / FPS
        c = clock(t)
        sc.frame_set(f + 1)
        eye, tgt, up, lens = camera_at(t)
        look_at(cam, eye, tgt, up)
        cam.data.angle = math.radians(lens)
        sparkle.location = warm.location = eye
        s = sun_at(c)
        far = (eye - s).length
        # the wave ripples; its points grow with distance so it stays visible from afar
        if base_xyz is None:
            base_xyz = np.array([road(x, y, 0.0)[:] for x, y in zip(wxs, wys)])
        amp = np.array([wave_amp(x) for x in wxs])
        z = amp * np.sin(2 * math.pi * wxs / 120.0 - WAVE_OMEGA * t + 0.6) + wdz
        wco[:] = base_xyz
        wco[:, 2] += z
        wave.data.vertices.foreach_set("co", wco.ravel())
        grow = max(1.0, far / 140.0)
        wave.data.attributes["rad"].data.foreach_set("value", (wrad * grow ** 0.55).tolist())
        wave.data.update()
        wgain.outputs[0].default_value = 2.4 / grow ** 1.3
        local.hide_render = far > 1400
        lgain.outputs[0].default_value = 1.6 * (1 - smooth(500, 1400, far))
        nursery.hide_render = nebvol.hide_render = far > 2500
        dm.node_tree.nodes["gain"].outputs[0].default_value = 0.55 + 0.45 * smooth(150, 1200, far)
        sun.location = s
        sun.rotation_euler[2] = t * 0.05
        to_cam = (eye - s).normalized()
        for card, m, gain in ((halo, halom, 0.32), (flames, flamesm, 2.0)):
            card.location = s - to_cam * 0.02
            card.rotation_quaternion = to_cam.to_track_quat("Z", "Y")
            m.node_tree.nodes["time"].outputs[0].default_value = t * 0.18
            m.node_tree.nodes["gain"].inputs[1].default_value = gain
        sun.data.materials[0].node_tree.nodes["time"].outputs[0].default_value = t * 0.08
        for p, ob in bodies:
            pos = planet_pos(p, c)
            ob.location = pos
            ob.rotation_euler = (math.radians(90 - 23), 0, c * 0.6)
            sd = ob.data.materials[0].node_tree.nodes["sundir"]
            for k, v in enumerate((s - pos).normalized()):
                sd.inputs[k].default_value = v
        cl.location = earth_ob.location
        cl.rotation_euler = (math.radians(90 - 23), 0, c * 0.75)
        csd = cl.data.materials[0].node_tree.nodes["sundir"]
        for k, v in enumerate((s - earth_ob.location).normalized()):
            csd.inputs[k].default_value = v
        # each planet's past path: a helix along our road (longer when seen from far away)
        L = 13.0 + 40.0 * smooth(T_OUT + 1.0, T_OUT + 6.0, t) * (1 - smooth(T_DIVE + 1.0, SECONDS - 0.5, t))
        for p, obs in trails:
            n = int(min(2600, 90 + 130 * L / p[3]))
            pts = [planet_pos(p, c - L + L * i / (n - 1)) for i in range(n)]
            ff_ = 1 - 0.85 * smooth(250, 1800, far)
            fades = [ff_ * (0.06 + 0.94 * (i / (n - 1)) ** 1.1) for i in range(n)]
            set_neon(obs, pts, eye, 2.2 if far < 200 else 1.6, fades)
        Ls = 18.0 + 120.0 * smooth(T_OUT + 1.0, T_OUT + 6.0, t) * (1 - smooth(T_DIVE + 1.0, SECONDS - 0.5, t))
        n = 200
        pts = [sun_at(c - Ls * (1 - i / (n - 1)) ** 1.5 / SPEED) for i in range(n)]
        sf_ = 1 - 0.6 * smooth(250, 1800, far)
        set_neon(sun_trail, pts, eye, 3.0, [sf_ * (0.2 + 0.8 * (i / (n - 1)) ** 2) for i in range(n)])
        # label anchors for the compositor
        lab = {}
        for name, co in (("sun", s), ("wave", road(55.0, wave_base(55.0), wave_z(55.0, t) + 6.0))):
            v = world_to_camera_view(sc, cam, co)
            lab[name] = [v.x, 1 - v.y, v.z]
        lab["myr"] = myr(t)
        lab["clock"] = c
        return lab

    return at


def render():
    at = build()
    sc = bpy.context.scene
    if os.environ.get("PREVIEW"):
        sc.render.resolution_percentage, sc.eevee.taa_render_samples = 40, 8
    OUT.mkdir(parents=True, exist_ok=True)
    print(f"clock: rewind x{RW:.1f}, fast-forward +{FF:.2f}, end clock {clock(SECONDS):.2f}", flush=True)
    for f in (ONLY or range(1, FRAMES + 1)):
        out = OUT / f"f{f:04d}.png"
        if (ONLY and not RANGE) or not out.exists():
            lab = at(f - 1)
            bpy.context.view_layer.update()
            sc.render.filepath = str(out)
            bpy.ops.render.render(write_still=True)
            (OUT / f"f{f:04d}.json").write_text(json.dumps(lab))
        print(f"rendered {f}/{FRAMES}", flush=True)


render()
