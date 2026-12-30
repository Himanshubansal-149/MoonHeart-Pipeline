"""Blender scene: a black hole flies past Earth. The black hole is our own light-bending render (bh_trace.py),
shown on a camera-facing card; Earth, the Moon, debris and the camera are 3D. One continuous move, 24 s.

Run with Blender:  blender -b --factory-startup --python blender/gargantua.py -- <out_dir> [frames|all]
Needs the black hole images in D:/ytp-media/work/bh3d/sprites/bh%04d.png (bh_trace.py --sprites).
"""
import math
import os
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import bpy  # noqa: E402
from mathutils import Matrix, Quaternion, Vector  # noqa: E402

from blib import FPS, TEX, glass, link, look_at, material, planet_mat, points_object, reset, sphere, starfield, \
    ribbon, set_ribbon  # noqa: E402

ARGS = sys.argv[sys.argv.index("--") + 1:]
OUT = Path(ARGS[0])
if len(ARGS) < 2 or ARGS[1] == "all":
    ONLY = None
elif "-" in ARGS[1]:                                   # a range, e.g. 166-720: renders only missing frames
    _a, _b = map(int, ARGS[1].split("-"))
    ONLY = list(range(_a, _b + 1))
else:
    ONLY = [int(x) for x in ARGS[1].split(",")]
RANGE = len(ARGS) > 1 and "-" in ARGS[1]
SPRITES = Path("D:/ytp-media/work/bh3d/sprites2")
SECONDS = 24.0
FRAMES = int(FPS * SECONDS)
HALF = 27.0                                   # the black hole card covers +-HALF units (as traced)
EARTH_R, MOON_R, MOON_ORBIT = 6.0, 1.5, 12.0
EARTH_Y, EARTH_Z = -6.0, -24.0                # Earth passes below the black hole, a little in front
EARTH_X = [(0.0, 75.0), (5.0, 48.0), (8.0, 22.0), (11.0, 7.0), (14.0, 0.0), (17.0, -4.0), (20.0, -10.0),
           (24.0, -18.0)]
GRAB, GONE = 10.5, 14.6                       # the Moon is torn away, then falls in
MELT0, MELT1 = 13.6, 21.0                     # lava spreads over Earth
DEBRIS0, DEBRIS1 = 13.8, 21.0
# camera: time, eye x y z, look-at x y z, roll (degrees)
KEYS = [(0.0, 0.0, -44.0, 5.0, 0.0, 0.0, 0.0, -52.0), (3.0, 0.0, -46.0, 4.0, 0.0, 0.0, 0.0, -38.0),
        (5.5, 2.0, -50.0, -2.0, 0.0, 0.0, -4.0, -15.0), (8.0, 10.0, -54.0, -12.0, 5.0, -3.0, -12.0, 0.0),
        (11.0, 4.0, -50.0, -11.0, 1.0, -3.0, -11.0, 0.0), (14.0, 0.0, -48.0, -10.0, 0.0, -3.0, -11.0, 0.0),
        (17.0, -2.0, -42.0, -13.0, -1.0, -4.0, -15.0, 3.0), (20.0, -6.0, -42.0, -12.0, -5.0, -4.0, -13.0, 0.0),
        (24.0, -10.0, -54.0, -8.0, -9.0, -3.0, -10.0, -8.0)]


def smooth(a, b, t):
    u = max(0.0, min(1.0, (t - a) / (b - a)))
    return u * u * (3 - 2 * u)


def catmull(keys, t, col):
    if t <= keys[0][0]:
        return keys[0][col]
    if t >= keys[-1][0]:
        return keys[-1][col]
    i = max(j for j in range(len(keys) - 1) if keys[j][0] <= t)
    t0, t1 = keys[i][0], keys[i + 1][0]
    u = (t - t0) / (t1 - t0)

    def tan(j):
        if j <= 0 or j >= len(keys) - 1:
            return 0.0
        return (keys[j + 1][col] - keys[j - 1][col]) / (keys[j + 1][0] - keys[j - 1][0]) * (t1 - t0)
    p0, p1, m0, m1 = keys[i][col], keys[i + 1][col], tan(i), tan(i + 1)
    return ((2 * u ** 3 - 3 * u ** 2 + 1) * p0 + (u ** 3 - 2 * u ** 2 + u) * m0 + (-2 * u ** 3 + 3 * u ** 2) * p1
            + (u ** 3 - u ** 2) * m1)


def earth_at(t):
    return Vector((catmull(EARTH_X, t, 1), EARTH_Y, EARTH_Z))


def tide(t):
    """How hard Earth is pulled into an egg: grows as it nears the black hole, partly stays."""
    d = earth_at(t).length
    base = min(1.0, (25.0 / d) ** 6)
    return max(base, 0.35 * smooth(13.0, 16.0, t))


def moon_orbit(t):
    a = 2 * math.pi * t / 7.5 + 0.6
    return earth_at(t) + Vector((math.cos(a) * MOON_ORBIT, -math.sin(a) * 2.5, math.sin(a) * MOON_ORBIT * 0.45))


def moon_at(t):
    if t < GRAB:
        return moon_orbit(t)
    u = smooth(GRAB, GONE, t)
    ang = 2 * math.pi * (t - GRAB) * (0.3 + 1.4 * u)
    r = 22.0 * (1 - u) + 4.0 * u
    spiral = Vector((math.cos(ang) * r, -2.0, math.sin(ang) * r * 0.3 - 4.0 * (1 - u)))
    return moon_orbit(t).lerp(spiral, smooth(GRAB, GRAB + 1.5, t))


def shake(t):
    a = 0.22 * smooth(10.5, 12.5, t) * (1 - smooth(18.5, 21.0, t))
    return Vector((math.sin(t * 23.0) + 0.6 * math.sin(t * 37.0), 0.0,
                   math.sin(t * 29.0 + 1.0) + 0.5 * math.sin(t * 41.0))) * a


def light_nodes(nt, base):
    """Shade a colour by the direction to the black hole (node 'holedir'), warm light, dark night side."""
    n = nt.nodes
    geo = n.new("ShaderNodeNewGeometry")
    hd = n.new("ShaderNodeCombineXYZ")
    hd.name = "holedir"
    dot = n.new("ShaderNodeVectorMath")
    dot.operation = "DOT_PRODUCT"
    nt.links.new(geo.outputs["Normal"], dot.inputs[0])
    nt.links.new(hd.outputs[0], dot.inputs[1])
    lit = n.new("ShaderNodeMapRange")
    lit.inputs["From Min"].default_value, lit.inputs["From Max"].default_value = -0.25, 1.0
    lit.inputs["To Min"].default_value, lit.inputs["To Max"].default_value = 0.16, 1.45
    nt.links.new(dot.outputs["Value"], lit.inputs["Value"])
    warm = n.new("ShaderNodeCombineColor")
    m1 = n.new("ShaderNodeMath")
    m1.operation = "MULTIPLY"
    nt.links.new(lit.outputs["Result"], m1.inputs[0])
    m1.inputs[1].default_value = 1.0
    m2 = n.new("ShaderNodeMath")
    m2.operation = "MULTIPLY"
    nt.links.new(lit.outputs["Result"], m2.inputs[0])
    m2.inputs[1].default_value = 0.93
    m3 = n.new("ShaderNodeMath")
    m3.operation = "MULTIPLY"
    nt.links.new(lit.outputs["Result"], m3.inputs[0])
    m3.inputs[1].default_value = 0.88
    for k, m in enumerate((m1, m2, m3)):
        nt.links.new(m.outputs[0], warm.inputs[k])
    mul = n.new("ShaderNodeMix")
    mul.data_type, mul.blend_type = "RGBA", "MULTIPLY"
    mul.inputs[0].default_value = 1.0
    nt.links.new(base, mul.inputs[6])
    nt.links.new(warm.outputs[0], mul.inputs[7])
    return mul.outputs[2], dot.outputs["Value"], geo


def earth_mat():
    def b(nt):
        n = nt.nodes
        tex = n.new("ShaderNodeTexImage")
        tex.image = bpy.data.images.load(str(TEX / "earth.jpg"))
        tc = n.new("ShaderNodeTexCoord")
        # clouds: soft white noise over the surface
        cn = n.new("ShaderNodeTexNoise")
        cn.inputs["Scale"].default_value = 0.55
        cn.inputs["Detail"].default_value = 10.0
        cn.inputs["Roughness"].default_value = 0.62
        nt.links.new(tc.outputs["Object"], cn.inputs["Vector"])
        cr = n.new("ShaderNodeMapRange")
        cr.inputs["From Min"].default_value, cr.inputs["From Max"].default_value = 0.52, 0.72
        cr.inputs["To Max"].default_value = 0.85
        nt.links.new(cn.outputs["Fac"], cr.inputs["Value"])
        cl = n.new("ShaderNodeMix")
        cl.data_type = "RGBA"
        nt.links.new(cr.outputs["Result"], cl.inputs[0])
        hs = n.new("ShaderNodeHueSaturation")
        hs.inputs["Saturation"].default_value = 1.45
        hs.inputs["Value"].default_value = 1.25
        nt.links.new(tex.outputs[0], hs.inputs["Color"])
        nt.links.new(hs.outputs[0], cl.inputs[6])
        cl.inputs[7].default_value = (0.95, 0.95, 0.97, 1)
        shaded, face, geo = light_nodes(nt, cl.outputs[2])
        # molten crust: noise patches that spread from the side facing the black hole
        heat = n.new("ShaderNodeValue")
        heat.name = "heat"
        front = n.new("ShaderNodeMath")
        front.operation = "MULTIPLY_ADD"
        nt.links.new(heat.outputs[0], front.inputs[0])
        front.inputs[1].default_value = 1.0
        nt.links.new(face, front.inputs[2])
        pn = n.new("ShaderNodeTexNoise")
        pn.inputs["Scale"].default_value = 1.3
        pn.inputs["Detail"].default_value = 12.0
        pn.inputs["Roughness"].default_value = 0.7
        nt.links.new(tc.outputs["Object"], pn.inputs["Vector"])
        mix_in = n.new("ShaderNodeMath")
        mix_in.operation = "MULTIPLY_ADD"
        nt.links.new(pn.outputs["Fac"], mix_in.inputs[0])
        mix_in.inputs[1].default_value = 0.9
        nt.links.new(front.outputs[0], mix_in.inputs[2])
        melt = n.new("ShaderNodeMapRange")
        melt.inputs["From Min"].default_value, melt.inputs["From Max"].default_value = 1.2, 1.26
        nt.links.new(mix_in.outputs[0], melt.inputs["Value"])
        grain = n.new("ShaderNodeTexNoise")              # glowing granular lava, like the reference
        grain.inputs["Scale"].default_value = 0.85
        grain.inputs["Detail"].default_value = 6.0
        grain.inputs["Roughness"].default_value = 0.65
        nt.links.new(tc.outputs["Object"], grain.inputs["Vector"])
        fine = n.new("ShaderNodeTexNoise")               # small bright lumps on the clumps
        fine.inputs["Scale"].default_value = 4.5
        fine.inputs["Detail"].default_value = 3.0
        nt.links.new(tc.outputs["Object"], fine.inputs["Vector"])
        hot = n.new("ShaderNodeMath")
        hot.operation = "MULTIPLY_ADD"
        hot.use_clamp = True
        nt.links.new(fine.outputs["Fac"], hot.inputs[0])
        hot.inputs[1].default_value = 0.5
        nt.links.new(grain.outputs["Fac"], hot.inputs[2])
        hot2 = n.new("ShaderNodeMath")
        hot2.operation = "SUBTRACT"
        hot2.use_clamp = True
        nt.links.new(hot.outputs[0], hot2.inputs[0])
        hot2.inputs[1].default_value = 0.56
        hot3 = n.new("ShaderNodeMath")
        hot3.operation = "MULTIPLY"
        hot3.use_clamp = True
        nt.links.new(hot2.outputs[0], hot3.inputs[0])
        hot3.inputs[1].default_value = 3.0
        hot = hot3
        ramp = n.new("ShaderNodeValToRGB")
        els = ramp.color_ramp.elements
        els[0].position, els[0].color = 0.0, (0.05, 0.002, 0.0, 1)
        els[1].position, els[1].color = 1.0, (1.0, 0.55, 0.12, 1)
        mid = els.new(0.4)
        mid.color = (0.32, 0.02, 0.005, 1)
        mid2 = els.new(0.75)
        mid2.color = (0.85, 0.14, 0.02, 1)
        nt.links.new(hot.outputs[0], ramp.inputs[0])
        glow = n.new("ShaderNodeMix")
        glow.data_type, glow.blend_type = "RGBA", "MULTIPLY"
        glow.inputs[0].default_value = 1.0
        nt.links.new(ramp.outputs[0], glow.inputs[6])
        glow.inputs[7].default_value = (1.0, 1.0, 1.0, 1)
        out = n.new("ShaderNodeMix")
        out.data_type = "RGBA"
        nt.links.new(melt.outputs["Result"], out.inputs[0])
        nt.links.new(shaded, out.inputs[6])
        nt.links.new(glow.outputs[2], out.inputs[7])
        e = n.new("ShaderNodeEmission")
        nt.links.new(out.outputs[2], e.inputs[0])
        return e.outputs[0]
    return material("earth_m", b)


def moon_mat():
    def b(nt):
        tex = nt.nodes.new("ShaderNodeTexImage")
        tex.image = bpy.data.images.load(str(TEX / "moon.jpg"))
        shaded, _, _ = light_nodes(nt, tex.outputs[0])
        e = nt.nodes.new("ShaderNodeEmission")
        nt.links.new(shaded, e.inputs[0])
        return e.outputs[0]
    return material("moon_m", b)


def hole_card():
    """The black hole picture on a square card; it always faces the camera."""
    img = bpy.data.images.load(str(SPRITES / "bh0001.png"))
    if not os.environ.get("STILL_BH"):                   # STILL_BH=1: one still picture, for quick previews
        img.source = "SEQUENCE"

    def b(nt):
        n = nt.nodes
        tex = n.new("ShaderNodeTexImage")
        tex.name = "seq"
        tex.image = img
        tex.interpolation = "Cubic"
        tex.image_user.frame_duration = FRAMES
        tex.image_user.frame_start = 1
        tex.image_user.use_auto_refresh = True
        e = n.new("ShaderNodeEmission")
        e.inputs[1].default_value = 1.05
        nt.links.new(tex.outputs["Color"], e.inputs[0])
        tr = n.new("ShaderNodeBsdfTransparent")
        mix = n.new("ShaderNodeMixShader")
        nt.links.new(tex.outputs["Alpha"], mix.inputs[0])
        nt.links.new(tr.outputs[0], mix.inputs[1])
        nt.links.new(e.outputs[0], mix.inputs[2])
        return mix.outputs[0]
    m = material("hole_m", b)
    m.surface_render_method = "BLENDED"
    me = bpy.data.meshes.new("card")
    me.from_pydata([(-HALF, -HALF, 0), (HALF, -HALF, 0), (HALF, HALF, 0), (-HALF, HALF, 0)], [], [(0, 1, 2, 3)])
    uv = me.uv_layers.new(name="UVMap")
    for loop, co in zip(uv.data, [(0, 0), (1, 0), (1, 1), (0, 1)]):
        loop.uv = co
    ob = link(bpy.data.objects.new("hole", me))
    ob.data.materials.append(m)
    ob.rotation_mode = "QUATERNION"
    return ob


def build():
    reset()
    sc = bpy.context.scene
    sc.eevee.taa_render_samples = 24
    stars = starfield(900, 9000, 1.8)
    card = hole_card()
    earth = sphere("earth", EARTH_R, earth_mat(), seg=192)
    earth.rotation_mode = "QUATERNION"
    atmo = sphere("atmo", EARTH_R * 1.025, glass("atmo_m", (0.55, 0.7, 1.0), 1.1, power=4.0, edge=True), seg=96)
    atmo.data.materials[0].surface_render_method = "BLENDED"
    moon = sphere("moon", MOON_R, moon_mat(), seg=96)
    moon_trail = ribbon("moon_trail", (1.0, 0.5, 0.2), 2.5)
    rnd = random.Random(4)
    NDEB = 900
    deb = [(rnd.uniform(DEBRIS0, DEBRIS1), rnd.gauss(0, 0.45), rnd.gauss(0, 0.45), rnd.uniform(1.8, 3.0),
            rnd.uniform(0.1, 0.32), rnd.uniform(0, 6.28)) for _ in range(NDEB)]
    dmat = material("deb_m", lambda nt: _emit(nt, (1.0, 0.22, 0.03), 5.0))
    debris = points_object("debris", [(0, 0, 0)] * NDEB, [0.0] * NDEB, dmat)
    cam = link(bpy.data.objects.new("cam", bpy.data.cameras.new("cam")))
    cam.data.angle = math.radians(50)
    cam.data.clip_start, cam.data.clip_end = 0.05, 6000
    sc.camera = cam
    nodes = {k: earth.data.materials[0].node_tree.nodes[k] for k in ("holedir", "heat")}
    moon_hd = moon.data.materials[0].node_tree.nodes["holedir"]

    def at(f):
        t = f / FPS
        sc.frame_set(f + 1)                                   # picks the matching black hole picture
        v = [catmull(KEYS, t, c) for c in range(1, 8)]
        eye = Vector(v[:3]) + shake(t)
        tgt = Vector(v[3:6]) + shake(t) * 0.5
        roll = math.radians(v[6])
        fwd = (tgt - eye).normalized()
        up = Vector((0, 0, 1))
        up = (up - fwd * up.dot(fwd)).normalized()
        up = Quaternion(fwd, -roll) @ up
        look_at(cam, eye, tgt, up)
        stars.location = eye
        # the black hole card faces the camera; its disk tilts with the roll
        to_cam = (eye - card.location).normalized()
        card.rotation_quaternion = to_cam.to_track_quat("Z", "Y")   # disk level in space; the camera rolls
        # Earth: moves past, stretched towards the black hole, melting
        e = earth_at(t)
        hd = (-e).normalized()
        s = tide(t)
        tq = hd.to_track_quat("Z", "Y")
        earth.location = atmo.location = e
        sx, sz = 1 - 0.14 * s, 1 + 0.42 * s
        spin = Quaternion((0, 0, 1), math.radians(160) + t * 0.03) @ Quaternion((1, 0, 0), math.radians(-20))
        earth.rotation_quaternion = spin
        # stretch along the pull: scale in the tide frame
        S = tq.to_matrix().to_4x4() @ Matrix.Diagonal((sx, sx, sz, 1)) @ tq.to_matrix().to_4x4().inverted()
        for ob in (earth, atmo):
            ob.matrix_world = Matrix.Translation(e) @ S @ spin.to_matrix().to_4x4()
        for k, val in enumerate(hd):
            nodes["holedir"].inputs[k].default_value = val
            moon_hd.inputs[k].default_value = val
        nodes["heat"].outputs[0].default_value = -0.9 + 1.5 * smooth(MELT0, MELT1, t)
        # the Moon
        m = moon_at(t)
        moon.location = m
        mh = (-m).normalized()
        for k, val in enumerate(mh):
            moon_hd.inputs[k].default_value = val
        squash = smooth(GRAB + 1.0, GONE, t)
        moon.scale = (1 - 0.5 * squash, 1 - 0.5 * squash, 1 - 0.5 * squash)
        moon.hide_render = t >= GONE
        hist = [moon_at(max(0.0, t - k / FPS)) for k in range(18, -1, -1)] if GRAB + 0.4 < t < GONE + 0.7 else []
        moon_trail.hide_render = len(hist) < 3
        if hist:
            fade = 1.0 if t < GONE else max(0.0, 1 - (t - GONE) / 0.7)
            set_ribbon(moon_trail, hist, eye, 4.0, 1.6, fade)
        # debris torn off Earth's top, falling into the black hole
        co, rad = [], []
        for te, jx, jz, dur, size, sw in deb:
            age = t - te
            if 0 <= age <= dur:
                u = age / dur
                start = e + (hd + Vector((jx, 0.0, jz)) * 0.6).normalized() * EARTH_R * 1.02
                end = Vector((jx * 3, -1.0, jz * 2))
                p = start.lerp(end, u ** 1.7)
                p += Vector((math.sin(sw + u * 4) * 2.5 * u * (1 - u), 0, math.cos(sw + u * 3) * 1.5 * u * (1 - u)))
                co.append(p)
                rad.append(size * (1 - 0.6 * u))
            else:
                co.append(eye + Vector((0, -50, 0)))
                rad.append(0.0)
        debris.data.vertices.foreach_set("co", [c for p in co for c in p])
        debris.data.attributes["rad"].data.foreach_set("value", rad)
        debris.data.update()

    return at


def _emit(nt, color, strength):
    e = nt.nodes.new("ShaderNodeEmission")
    e.inputs[0].default_value = (*color, 1)
    e.inputs[1].default_value = strength
    return e.outputs[0]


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
