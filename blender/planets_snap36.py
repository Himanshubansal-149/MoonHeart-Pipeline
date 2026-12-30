"""Blender scene, 36 s (v3): "How planets actually move". Same as planets_snap30.py up to 12.4 s; then a
richer sky behind "in reality", and the galaxy pull-out carries on to 36 s with the camera circling.
Part 1, the picture most people have: a flat solar system seen from above, then a cinematic tour of it (the
Sun up close, a pass beside Earth, the golden rings). Part 2, in reality: the Sun starts to move and the rings
unwind into glowing spirals; side view, riding with Earth, the spiral tunnel, a close pass by the Sun, and a
pull-out to the Milky Way.

Run with Blender:  blender -b --factory-startup --python blender/planets_snap30.py -- <out_dir> [frames|a-b|all]
Textures: NASA (public domain) and Solar System Scope (CC BY 4.0), see textures/credits.json.
"""
import math
import os
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import bpy  # noqa: E402
from mathutils import Matrix, Quaternion, Vector  # noqa: E402

from blib import FPS, H, TEX, emission, link, look_at, material, planet_mat, points_object, reset, sphere  # noqa

ARGS = sys.argv[sys.argv.index("--") + 1:]
OUT = Path(ARGS[0])
SECONDS = 36.0
T_END1 = 30.0                                  # the first pull-out ends here (as in v2); then it carries on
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
# name, orbit radius, period in shot A (drawing the orbits), real period, size, texture
PLANETS = [
    ("mercury", 3.0, 1.25, 1.35, 0.22, "mercury.png"),
    ("venus", 4.1, 1.6, 2.1, 0.36, SSS + "2k_venus_atmosphere.jpg"),
    ("earth", 5.3, 1.95, 3.0, 0.4, SSS + "2k_earth_daymap.jpg"),
    ("mars", 6.6, 2.3, 4.3, 0.29, "mars.jpg"),
    ("jupiter", 9.0, 2.65, 9.7, 0.88, "jupiter.jpg"),
    ("saturn", 11.6, 2.95, 15.0, 0.74, SSS + "2k_saturn.jpg"),
    ("uranus", 14.2, 3.2, 22.0, 0.5, SSS + "2k_uranus.jpg"),
    ("neptune", 16.8, 3.35, 30.0, 0.48, SSS + "2k_neptune.jpg"),
]
T_A, T_DIVE, T_MOVE = 5.0, 5.0, 12.4          # end of shot A, start of the dive, the Sun starts to move
RAMP = 1.8                                    # seconds to reach full speed
RG, SPEED = 300.0, 2.6                        # the Sun's path curves round the galaxy
PLANE = math.radians(32)                      # the planets' plane leans from "square to the motion"
GOLD, BLUE_CORE, BLUE_GLOW = (1.0, 0.66, 0.22), (0.55, 0.78, 1.0), (0.08, 0.3, 1.0)


def smooth(a, b, t):
    u = max(0.0, min(1.0, (t - a) / (b - a)))
    return u * u * (3 - 2 * u)


# ------------------------------------------------------------------ motion
_STEP = 1 / 240
_DIST = [0.0]
for _i in range(int(40 / _STEP) + 2):         # distance the Sun has travelled, with a smooth start
    _t = _i * _STEP
    _DIST.append(_DIST[-1] + SPEED * smooth(T_MOVE, T_MOVE + RAMP, _t) * _STEP)


def travelled(t):
    if t <= 0:
        return 0.0
    x = t / _STEP
    i = min(int(x), len(_DIST) - 2)
    return _DIST[i] + (_DIST[i + 1] - _DIST[i]) * (x - i)


def sun_frame(t):
    f = travelled(t) / RG
    pos = Vector((RG * math.sin(f), RG * (1 - math.cos(f)), 0.0))
    T = Vector((math.cos(f), math.sin(f), 0.0))
    N = Vector((-math.sin(f), math.cos(f), 0.0))
    return pos, T, N, Vector((0, 0, 1))


def axes(t):
    """The planets' orbit plane (U, V) at time t: level before the Sun moves, leaning once it does."""
    s, T, N, B = sun_frame(t)
    return s, N, B * math.cos(PLANE) + T * math.sin(PLANE)


def angle(p, t):
    return 2 * math.pi * t / p[3] + sum(map(ord, p[0])) % 628 / 100


def planet_pos(p, t):
    s, U, V = axes(t)
    a = angle(p, t)
    return s + U * (p[1] * math.cos(a)) + V * (p[1] * math.sin(a))


def a_angle(p, t):                            # shot A: all start lined up, each drawing its orbit
    return math.pi / 2 + 2 * math.pi * t / p[2]


def a_pos(p, t):
    a = a_angle(p, t)
    return Vector((p[1] * math.cos(a), p[1] * math.sin(a), 0.0))


# ------------------------------------------------------------------ materials
def glow_mat(name, color, strength):
    """Additive glow scaled by the per-vertex 'fade': neon lines."""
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
    for part, col, st in (("glow", glow, 0.32 * sc), ("core", core, 1.5 * sc)):
        ob = link(bpy.data.objects.new(f"{name}_{part}", bpy.data.meshes.new(f"{name}_{part}")))
        ob.data.materials.append(glow_mat(f"{name}_{part}_m", col, st))
        obs.append(ob)
    return obs


def strip(ob, pts, eye, px, fades, world_w=None):
    n = len(pts)
    k = 2 * math.tan(bpy.context.scene.camera.data.angle / 2) / H
    verts, faces, fade = [], [], []
    for i, p in enumerate(pts):
        d = pts[min(i + 1, n - 1)] - pts[max(i - 1, 0)]
        to_cam = eye - p
        side = d.cross(to_cam)
        if side.length < 1e-12:
            side = Vector((0, 0, 1))
        half = k * to_cam.length * px / 2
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


def set_neon(obs, pts, eye, px, fades, world_w=None):
    strip(obs[0], pts, eye, px * 4.5, fades, world_w and [w * 2.2 for w in world_w])
    strip(obs[1], pts, eye, px, fades, world_w)


def hide_neon(obs, hide):
    for ob in obs:
        ob.hide_render = hide


def sun_mat():
    def b(nt):
        n = nt.nodes
        uv = n.new("ShaderNodeTexCoord")
        tm = n.new("ShaderNodeValue")
        tm.name = "time"
        boil = n.new("ShaderNodeTexNoise")              # the surface slowly boils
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
    """A camera-facing card round the Sun: soft glow, or flickering flames ('time', 'gain' nodes)."""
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
            noise = n.new("ShaderNodeTexNoise")
            noise.inputs["Scale"].default_value = 1.2
            noise.inputs["Detail"].default_value = 6.0
            noise.inputs["Roughness"].default_value = 0.62
            noise.inputs["Distortion"].default_value = 0.8
            nt.links.new(cmb.outputs[0], noise.inputs["Vector"])
            st = n.new("ShaderNodeMapRange")
            st.inputs["From Min"].default_value, st.inputs["From Max"].default_value = 0.47, 0.7
            nt.links.new(noise.outputs["Fac"], st.inputs["Value"])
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
    verts, faces, uvs = [], [], []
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


def world():
    """Real Milky Way sky; deep navy for shot A ('navy'); brighter galaxy and dust for the end ('gal')."""
    w = bpy.context.scene.world
    nt = w.node_tree
    n = nt.nodes
    for x in list(n):
        n.remove(x)
    out = n.new("ShaderNodeOutputWorld")
    tc = n.new("ShaderNodeTexCoord")
    mp = n.new("ShaderNodeMapping")
    mp.name = "map"
    nt.links.new(tc.outputs["Generated"], mp.inputs["Vector"])
    env = n.new("ShaderNodeTexEnvironment")
    env.image = bpy.data.images.load(str(TEX / SSS / "8k_stars_milky_way.jpg"))
    nt.links.new(mp.outputs[0], env.inputs["Vector"])
    gal = n.new("ShaderNodeValue")
    gal.name = "gal"
    navy = n.new("ShaderNodeValue")
    navy.name = "navy"
    gm = n.new("ShaderNodeMath")                           # sky brightness: x3, up to x9 for the galaxy shot
    gm.operation = "MULTIPLY_ADD"
    nt.links.new(gal.outputs[0], gm.inputs[0])
    gm.inputs[1].default_value = 11.0
    base = n.new("ShaderNodeValue")
    base.name = "base"
    base.outputs[0].default_value = 3.0
    nt.links.new(base.outputs[0], gm.inputs[2])
    gamma = n.new("ShaderNodeGamma")
    gamma.inputs[1].default_value = 1.25
    nt.links.new(env.outputs[0], gamma.inputs[0])
    sky = n.new("ShaderNodeMix")
    sky.data_type, sky.blend_type = "RGBA", "MULTIPLY"
    sky.inputs[0].default_value = 1.0
    nt.links.new(gamma.outputs[0], sky.inputs[6])
    gg = n.new("ShaderNodeCombineColor")
    for k in range(3):
        nt.links.new(gm.outputs[0], gg.inputs[k])
    nt.links.new(gg.outputs[0], sky.inputs[7])
    dust = n.new("ShaderNodeTexNoise")                    # orange dust, galaxy shot only
    dust.inputs["Scale"].default_value = 4.0
    dust.inputs["Detail"].default_value = 5.0
    dust.inputs["Roughness"].default_value = 0.66
    nt.links.new(mp.outputs[0], dust.inputs["Vector"])
    sep = n.new("ShaderNodeSeparateXYZ")
    nt.links.new(mp.outputs[0], sep.inputs[0])
    ab = n.new("ShaderNodeMath")
    ab.operation = "ABSOLUTE"
    nt.links.new(sep.outputs["Z"], ab.inputs[0])
    near = n.new("ShaderNodeMapRange")
    near.inputs["From Min"].default_value, near.inputs["From Max"].default_value = 0.04, 0.45
    near.inputs["To Min"].default_value, near.inputs["To Max"].default_value = 1.0, 0.0
    nt.links.new(ab.outputs[0], near.inputs["Value"])
    dr = n.new("ShaderNodeMapRange")
    dr.inputs["From Min"].default_value, dr.inputs["From Max"].default_value = 0.56, 0.8
    nt.links.new(dust.outputs["Fac"], dr.inputs["Value"])
    dm = n.new("ShaderNodeMath")
    dm.operation = "MULTIPLY"
    nt.links.new(dr.outputs["Result"], dm.inputs[0])
    nt.links.new(near.outputs["Result"], dm.inputs[1])
    dg = n.new("ShaderNodeMath")
    dg.operation = "MULTIPLY"
    nt.links.new(dm.outputs[0], dg.inputs[0])
    nt.links.new(gal.outputs[0], dg.inputs[1])
    dc = n.new("ShaderNodeMix")
    dc.data_type = "RGBA"
    nt.links.new(dg.outputs[0], dc.inputs[0])
    nt.links.new(sky.outputs[2], dc.inputs[6])
    dc.inputs[7].default_value = (0.3, 0.14, 0.035, 1)
    hz = n.new("ShaderNodeTexNoise")                      # shot A: navy haze
    hz.inputs["Scale"].default_value = 1.4
    nt.links.new(tc.outputs["Generated"], hz.inputs["Vector"])
    hc = n.new("ShaderNodeMix")
    hc.data_type = "RGBA"
    nt.links.new(hz.outputs["Fac"], hc.inputs[0])
    hc.inputs[6].default_value = (0.008, 0.013, 0.034, 1)
    hc.inputs[7].default_value = (0.022, 0.038, 0.09, 1)
    nv = n.new("ShaderNodeMix")
    nv.data_type = "RGBA"
    nt.links.new(navy.outputs[0], nv.inputs[0])
    nt.links.new(dc.outputs[2], nv.inputs[6])
    nt.links.new(hc.outputs[2], nv.inputs[7])
    bg = n.new("ShaderNodeBackground")
    nt.links.new(nv.outputs[2], bg.inputs[0])
    nt.links.new(bg.outputs[0], out.inputs[0])
    return navy, gal, mp, base


def stars(n, radius, color, strength, seed, big=3.0):
    rnd = random.Random(seed)
    pts = [Vector((rnd.gauss(0, 1), rnd.gauss(0, 1), rnd.gauss(0, 1))).normalized() * radius for _ in range(n)]
    rads = [radius * 0.0008 * (0.45 + rnd.random() ** 10 * big) for _ in range(n)]
    return points_object(f"stars{seed}", pts, rads, emission(f"star{seed}", color, strength))


# ------------------------------------------------------------------ cameras: (eye, target, up, lens deg, focus)
def view_A(t):
    d = 52.0 - 6.0 * smooth(0.0, T_A, t)
    rot = math.radians(-10 + 12 * t / T_A)
    return Vector((0, -1.5, d)), Vector((0, -1.5, 0)), Vector((-math.sin(rot), math.cos(rot), 0)), 42.0, None


def around_sun(t, az, el, dist, side=0.0, up_shift=0.0):
    s = sun_frame(t)[0]
    d = Vector((math.cos(az) * math.cos(el), math.sin(az) * math.cos(el), math.sin(el)))
    right = Vector((0, 0, 1)).cross(d).normalized()
    tgt = s - right * side + Vector((0, 0, up_shift))
    return s + d * dist, tgt


def view_B1(t):                                # the Sun up close, a planet crossing in front
    u = smooth(6.2, 8.4, t)
    eye, tgt = around_sun(t, -1.75 + 0.25 * u, 0.06, 8.0 - 1.2 * u, side=-1.1)
    return eye, tgt, Vector((0, 0, 1)), 50.0, (eye - sun_frame(t)[0]).length - 0.4


def earth_frame(t):
    e = planet_pos(PLANETS[2], t)
    s = sun_frame(t)[0]
    o = (e - s).normalized()
    fwd = (planet_pos(PLANETS[2], t + 0.01) - e).normalized()
    return e, o, fwd


def view_B2(t):                                # flying beside Earth, its day side towards us
    e, o, fwd = earth_frame(t)
    up = Vector((0, 0, 1))
    eye = e - o * 1.15 + fwd * 0.55 + up * 0.32
    tgt = e + o * 0.6 - fwd * 0.2
    return eye, tgt, up, 46.0, (eye - e).length


def view_B3(t):                                # wide: the whole flat picture with its golden rings
    u = smooth(10.6, T_MOVE + 1.5, t)
    eye, tgt = around_sun(t, -1.2 + 0.35 * u, 0.33 - 0.05 * u, 26.0 + 7.0 * u)
    return eye, tgt, Vector((0, 0, 1)), 50.0, None


def view_side(t, k):                            # in reality, from the side (k: 0 high, 1 level)
    s, T, N, B = sun_frame(t)
    side1 = (-N * 0.7 + B * 0.45 + T * 0.55).normalized()     # ahead and to the side: the spirals open into loops
    side2 = (-N * 0.85 + B * 0.22 + T * 0.48).normalized()
    d = (side1 * (1 - k) + side2 * k).normalized()
    dist = 34.0 - 2.0 * k
    tgt = s - T * (7.0 + 3.0 * k) - B * 3.5
    up = Quaternion(-d, 0.42) @ B
    return tgt + d * dist, tgt, up, 50.0, None


def view_C1(t):
    return view_side(t, smooth(15.0, 17.6, t))


def view_C2(t):                                # riding with Earth along its spiral, towards the Sun
    e, o, fwd = earth_frame(t)
    s, T, N, B = sun_frame(t)
    eye = e - o * 3.0 + fwd * 1.5 + B * 0.9             # on Earth's day side, looking back along its trail
    tgt = e - fwd * 0.7 + o * 0.15
    return eye, tgt, B, 55.0, (eye - e).length


def view_C3(t):                                # in front of the Sun: the spiral tunnel
    s, T, N, B = sun_frame(t)
    u = smooth(20.9, 23.4, t)
    d = (T * 1.0 + B * 0.25 + N * 0.18).normalized()
    dist = 25.0 - 8.0 * u
    tgt = s - T * (6.0 - 2.0 * u)
    return tgt + d * dist, tgt, Quaternion(-d, 0.25 * u) @ B, 50.0, None


def view_C4(t):                                # close past the Sun, its glowing wake
    s, T, N, B = sun_frame(t)
    u = smooth(23.7, 25.2, t)
    d = (T * 0.55 - N * 0.75 + B * 0.25).normalized()
    tgt = s - T * (1.4 + 0.4 * u)
    eye = tgt + d * (5.8 - 0.8 * u)
    return eye, tgt, B, 50.0, (eye - s).length


def view_D(t):                                 # out to the galaxy, then circling as we pull further back
    s, T, N, B = sun_frame(t)
    u = smooth(25.6, T_END1, t)
    v = smooth(T_END1 - 0.6, SECONDS, t)
    d = (-N * 0.55 + B * 0.78 - T * 0.3).normalized()
    d = (Quaternion(B, -0.5 * v) @ d).normalized()          # swing round to the side of the long trail
    dist = 46.0 + 70.0 * u + 18.0 * v
    tgt = s - T * (14.0 + 34.0 * u + 18.0 * v)
    up = Quaternion(-d, 0.55) @ (T * -0.6 + B * 0.4 - N * 0.2).normalized()
    return tgt + d * dist, tgt, up, 50.0, None


# (start, end, view); between shots: (start of blend, end of blend) — a blend is a smooth camera move
SHOTS = [(0.0, view_A), (T_DIVE, view_B1), (8.6, view_B2), (10.9, view_B3), (15.0, view_C1), (18.0, view_C2),
         (20.9, view_C3), (23.7, view_C4), (26.2, view_D)]
BLENDS = {2: 0.6, 3: 0.7, 4: 1.8, 5: 0.6, 6: 0.45, 7: 0.5, 8: 1.2}
DIVE = 1.2   # seconds of move before each shot
FREEZE_A = T_A                                  # the dive starts from the last view of shot A


def camera_at(t):
    idx = max(i for i, (t0, _) in enumerate(SHOTS) if t0 <= t)
    cur = SHOTS[idx][1](t)
    nxt = idx + 1
    if nxt < len(SHOTS):
        t1 = SHOTS[nxt][0]
        bl = BLENDS.get(nxt, 0.0)
        if bl and t >= t1 - bl:
            w = smooth(t1 - bl, t1, t)
            b = SHOTS[nxt][1](t)
            return blend(cur, b, w)
    if idx == 1 and t < T_DIVE + DIVE:     # the dive: from shot A's last view down to the Sun
        a = view_A(FREEZE_A)
        w = smooth(T_DIVE, T_DIVE + DIVE, t)
        return blend(a, cur, w)
    return cur


def blend(a, b, w):
    eye = a[0].lerp(b[0], w)
    tgt = a[1].lerp(b[1], w)
    up = a[2].lerp(b[2], w).normalized()
    lens = a[3] + (b[3] - a[3]) * w
    focus = b[4] if w > 0.5 else a[4]
    return eye, tgt, up, lens, focus


def build():
    reset()
    sc = bpy.context.scene
    sc.eevee.taa_render_samples = 32
    sc.view_settings.look = "Medium High Contrast"
    navy, gal, mp, base = world()
    sparkle = stars(900, 3000, (0.5, 0.86, 1.0), 3.0, 2, big=4.0)
    more = stars(2600, 3000, (0.85, 0.9, 1.0), 2.4, 5, big=3.0)        # extra stars for "in reality"
    more2 = stars(700, 3000, (1.0, 0.8, 0.6), 2.2, 6, big=3.5)
    sun = sphere("sun", R_SUN, sun_mat(), seg=128)
    halo, halom = corona_card("halo", 3.0, False)
    flames, flamesm = corona_card("flames", 2.0, True)
    bodies = []
    for p in PLANETS:
        ob = sphere(p[0], p[4], planet_mat(p[0] + "_m", p[5], (0.8, 0.8, 0.8), None), seg=128)
        ob.rotation_mode = "XYZ"
        bodies.append((p, ob))
        if p[0] == "saturn":
            r = saturn_rings(p[4])
            r.parent = ob
            r.rotation_euler = (math.radians(-64), 0, 0)
    earth_ob = bodies[2][1]
    cl = sphere("clouds", PLANETS[2][4] * 1.012, clouds_mat(), seg=128)
    a_lines = [(p, neon(p[0] + "_a", (1.0, 0.72, 0.42) if p[1] < 7 else (0.9, 0.9, 1.0),
                        (0.6, 0.35, 0.15) if p[1] < 7 else (0.4, 0.45, 0.7), 0.8)) for p in PLANETS]
    rings = [(p, neon(p[0] + "_ring", (1.0, 0.82, 0.45), GOLD, 0.9)) for p in PLANETS]
    trails = [(p, neon(p[0] + "_trail", BLUE_CORE, BLUE_GLOW)) for p in PLANETS]
    sun_trail = neon("sun_trail", (1.0, 0.92, 0.62), (1.0, 0.6, 0.15), 1.3)
    rnd = random.Random(7)
    NDUST = 900
    dust = [(rnd.random(), Vector((rnd.gauss(0, 1), rnd.gauss(0, 1), rnd.gauss(0, 1))).normalized(),
             rnd.uniform(0.008, 0.022)) for _ in range(NDUST)]
    dust_ob = points_object("dust", [(0, 0, 0)] * NDUST, [0.0] * NDUST, emission("dust_m", (1.0, 0.66, 0.22), 2.6))
    cam = link(bpy.data.objects.new("cam", bpy.data.cameras.new("cam")))
    cam.data.clip_start, cam.data.clip_end = 0.02, 20000
    cam.data.dof.aperture_fstop = 2.0
    sc.camera = cam

    def at(f):
        t = f / FPS
        sc.frame_set(f + 1)
        eye, tgt, up, lens, focus = camera_at(t)
        look_at(cam, eye, tgt, up)
        cam.data.angle = math.radians(lens)
        cam.data.dof.use_dof = focus is not None
        if focus:
            cam.data.dof.focus_distance = focus
        sparkle.location = more.location = more2.location = eye
        rich = smooth(T_MOVE, T_MOVE + 1.0, t)
        more.hide_render = more2.hide_render = rich <= 0
        base.outputs[0].default_value = 3.0 + 4.5 * rich
        shot_a = t < T_DIVE
        navy.outputs[0].default_value = 1.0 - smooth(T_DIVE, T_DIVE + 0.5, t)
        g = smooth(25.4, 26.6, t)
        gal.outputs[0].default_value = g
        if t >= 25.0:                               # the Milky Way band runs through the frame
            fwd = (tgt - eye).normalized()
            right = fwd.cross(up).normalized()
            cup = right.cross(fwd).normalized()
            rr = Quaternion(fwd, 0.35) @ right
            R = Matrix((fwd, Quaternion(fwd, 0.35) @ cup, rr))
            mp.inputs["Rotation"].default_value = R.to_euler()
        else:
            mp.inputs["Rotation"].default_value = (0.7, 0.3, 1.1)
        s = sun_frame(t)[0]
        sun.location = s
        sun.rotation_euler[2] = t * 0.05
        to_cam = (eye - s).normalized()
        for card, m, gain in ((halo, halom, 0.32), (flames, flamesm, 2.0)):
            card.location = s - to_cam * 0.02
            card.rotation_quaternion = to_cam.to_track_quat("Z", "Y")
            m.node_tree.nodes["time"].outputs[0].default_value = t * 0.18
            m.node_tree.nodes["gain"].inputs[1].default_value = gain * (0.65 if shot_a else 1.0)
        sun.data.materials[0].node_tree.nodes["time"].outputs[0].default_value = t * 0.08
        for p, ob in bodies:
            pos = a_pos(p, t) if shot_a else planet_pos(p, t)
            ob.location = pos
            ob.rotation_euler = (math.radians(90 - 23), 0, t * 0.6)
            sd = ob.data.materials[0].node_tree.nodes["sundir"]
            for k, v in enumerate((s - pos).normalized()):
                sd.inputs[k].default_value = v
        cl.location = earth_ob.location
        cl.rotation_euler = (math.radians(90 - 23), 0, t * 0.75)
        csd = cl.data.materials[0].node_tree.nodes["sundir"]
        for k, v in enumerate((s - earth_ob.location).normalized()):
            csd.inputs[k].default_value = v
        # shot A: each planet draws its orbit
        hand = smooth(T_DIVE, T_DIVE + 0.6, t)
        for p, obs in a_lines:
            hide_neon(obs, hand >= 1.0)
            if hand < 1.0:
                a1 = a_angle(p, min(t, T_A))
                span = min(a1 - math.pi / 2, 2 * math.pi * 0.995)
                n = max(2, int(260 * span / (2 * math.pi)) + 2)
                pts = [Vector((p[1] * math.cos(a1 - span * (1 - i / (n - 1))),
                               p[1] * math.sin(a1 - span * (1 - i / (n - 1))), 0)) for i in range(n)]
                fades = [(0.5 + 0.5 * (i / (n - 1)) ** 3) * (1 - hand) for i in range(n)]
                set_neon(obs, pts, eye, 2.0, fades)
        # the flat picture's golden rings, fading as the Sun sets off
        rf = hand * (1 - smooth(T_MOVE + 0.3, T_MOVE + 1.6, t))
        for p, obs in rings:
            hide_neon(obs, rf <= 0)
            if rf > 0:
                s0, U, V = axes(t)
                pts = [s0 + U * (p[1] * math.cos(2 * math.pi * i / 360)) + V * (p[1] * math.sin(2 * math.pi * i / 360))
                       for i in range(361)]
                set_neon(obs, pts, eye, 2.4, [rf] * 361)
        # in reality: each planet's past path (a circle while the Sun is still, a spiral once it moves)
        tf = smooth(T_MOVE + 0.1, T_MOVE + 1.2, t)
        L = 12.0 + 26.0 * smooth(25.6, T_END1, t) + 22.0 * smooth(T_END1 - 0.6, SECONDS, t)
        for p, obs in trails:
            hide_neon(obs, tf <= 0)
            if tf > 0:
                n = int(min(2400, 80 + 120 * L / p[3]))
                pts = [planet_pos(p, t - L + L * i / (n - 1)) for i in range(n)]
                fades = [tf * (0.08 + 0.92 * (i / (n - 1)) ** 1.1) for i in range(n)]
                set_neon(obs, pts, eye, 2.3 if t < 25.6 else 1.8, fades)
        sv = smooth(T_MOVE + 0.2, T_MOVE + 1.4, t)
        hide_neon(sun_trail, sv <= 0)
        if sv > 0:
            Ls = 16.0 + 140.0 * smooth(25.6, T_END1, t) + 110.0 * smooth(T_END1 - 0.6, SECONDS, t)
            n = 260
            back = [Ls * (1 - i / (n - 1)) ** 1.7 for i in range(n)]
            pts = [sun_frame(t - b)[0] for b in back]
            fades = [sv * (0.2 + 0.8 * (i / (n - 1)) ** 2) for i in range(n)]
            wake = smooth(23.4, 23.9, t) * (1 - smooth(25.2, 26.0, t))
            ww = [R_SUN * 0.75 * wake * max(0.0, 1 - b / 1.4) ** 2 for b in back]
            set_neon(sun_trail, pts, eye, 3.2, fades, ww)
        # gold dust shed by the Sun, close up
        show = 23.5 <= t < 25.6
        co, rad = [], []
        for u, off, size in dust:
            if show:
                sp, T_, N_, B_ = sun_frame(t - u * 2.4)
                co.append(sp + (Quaternion(T_, t * 0.7 + u * 9) @ off) * (R_SUN * (0.95 + 2.8 * u)))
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
