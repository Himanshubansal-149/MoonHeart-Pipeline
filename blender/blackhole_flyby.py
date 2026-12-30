"""Blender scene: "What if a black hole flew past Earth?" One continuous camera move, 24 s.

Mixes the references in D:/ytp-media/references/: the glowing lensed black hole of black-hole-vs, Earth stretched
into an egg and cracking with lava from what-happens-when, the close Earth-and-Moon look of three-insane-upcoming,
and our own approved style (one-shot camera, labels, counter; voice and flute tune added after).

Run with Blender:  blender -b --factory-startup --python blender/blackhole_flyby.py -- <out_dir> [frames|all]
Writes <out_dir>/f0001.png ... and <out_dir>/labels.json for blender/compose_flyby.py.
"""
import json
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import bmesh  # noqa: E402
import bpy  # noqa: E402
from bpy_extras.object_utils import world_to_camera_view  # noqa: E402
from mathutils import Quaternion, Vector  # noqa: E402

from blib import (FPS, H, TEX, W, emission, glass, glow_ring, link, look_at, material, planet_mat,  # noqa: E402
                  reset, ribbon, set_ribbon, sphere, starfield)

ARGS = sys.argv[sys.argv.index("--") + 1:]
OUT = Path(ARGS[0])
ONLY = None if len(ARGS) < 2 or ARGS[1] == "all" else [int(x) for x in ARGS[1].split(",")]
SECONDS = 24.0
FRAMES = int(FPS * SECONDS)

SUN_DIR = Vector((-1.0, -0.55, 0.3)).normalized()    # sunlight comes from here
CLOSEST_T = 13.5                                     # when the black hole is nearest
CLOSEST = Vector((1.0, 3.0, 5.2))                    # nearest point: above and behind Earth
TRACK = Vector((0.02, -1.0, -0.12)).normalized()     # comes straight at us from deep behind Earth...
TRACK_OUT = Vector((-0.3, 0.8, 0.5)).normalized()    # ...then slingshots back and up, away into the sky
# along-track position (units) by time: far, rushing in, slowest near Earth, rushing out
TRACK_KEYS = [(0.0, 95.0), (4.0, 62.0), (8.0, 30.0), (11.0, 11.0), (13.5, 0.0), (16.0, -10.0), (19.0, -20.0),
              (22.0, -30.0), (24.0, -38.0)]
MOON_R, MOON_ORBIT, MOON_PERIOD = 0.27, 3.2, 9.0
GRAB, GONE = 11.6, 16.0                              # the Moon is pulled away, then falls in
# camera: time, eye x, y, z, look-at x, y, z. Earth low in the frame, the black hole above it;
# from 16 s the camera circles round Earth to watch the black hole leave.
KEYS = [(0.0, 0.8, -3.9, 0.9, 0.0, 0.0, 0.9), (4.0, 1.2, -6.0, 0.4, 0.0, 0.0, 1.8),
        (8.0, 1.4, -8.5, -0.6, 0.0, 0.5, 2.9), (11.0, 1.6, -9.5, -0.6, 0.3, 1.0, 3.0),
        (13.5, 1.8, -10.0, -0.4, 0.5, 1.5, 3.0), (16.0, 0.8, -6.0, 0.2, 0.0, 0.0, 1.2),
        (19.0, 0.6, -5.0, 0.0, 0.0, 0.0, 0.8), (21.5, 1.6, -9.0, -1.0, -0.6, 4.0, 3.6),
        (24.0, 2.0, -12.0, -1.0, -1.6, 6.0, 4.2)]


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


def hole_at(t):
    p = -catmull(TRACK_KEYS, t, 1)                   # distance travelled past the closest point
    if p <= 0:
        return CLOSEST + TRACK * p
    w = smooth(0.0, 9.0, p)                          # bend from the incoming to the outgoing direction
    return CLOSEST + (TRACK * (1 - w) + TRACK_OUT * w) * p


def moon_orbit(t):
    a = 2 * math.pi * t / MOON_PERIOD + 2.2
    return Vector((math.cos(a) * MOON_ORBIT, math.sin(a) * MOON_ORBIT, math.sin(a) * 0.5))


def moon_at(t):
    """Orbits Earth, then is grabbed and spirals into the black hole's disk."""
    if t < GRAB:
        return moon_orbit(t)
    h = hole_at(t)
    u = smooth(GRAB, GONE, t)
    ang = 2 * math.pi * (t - GRAB) * (0.4 + 1.6 * u) + 1.0
    r = 4.0 * (1 - u) + 1.05 * u
    spiral = h + Vector((math.cos(ang) * r, math.sin(ang) * r * 0.35, math.sin(ang) * r * 0.25))
    w = smooth(GRAB, GRAB + 1.6, t)
    return moon_orbit(t).lerp(spiral, w)


def stretch_at(t):
    """How hard the tides pull Earth into an egg (lags a little, and never fully goes back)."""
    acc, peak = 0.0, 0.0
    for k in range(0, int(t * 10) + 1):                 # a simple lagged follow of (closest/d)^3
        tt = k / 10
        d = (hole_at(tt)).length
        target = min(1.0, (CLOSEST.length / d) ** 3)
        acc += (target - acc) * 0.18
        peak = max(peak, acc)
    return max(acc, 0.22 * peak)


def earth_mat():
    def b(nt):
        n = nt.nodes
        tex = n.new("ShaderNodeTexImage")
        tex.image = bpy.data.images.load(str(TEX / "earth.jpg"))
        geo = n.new("ShaderNodeNewGeometry")
        sd = n.new("ShaderNodeCombineXYZ")
        sd.name = "sundir"
        dot = n.new("ShaderNodeVectorMath")
        dot.operation = "DOT_PRODUCT"
        nt.links.new(geo.outputs["Normal"], dot.inputs[0])
        nt.links.new(sd.outputs[0], dot.inputs[1])
        light = n.new("ShaderNodeMapRange")
        light.inputs["From Min"].default_value, light.inputs["From Max"].default_value = -0.12, 0.9
        light.inputs["To Min"].default_value, light.inputs["To Max"].default_value = 0.05, 1.35
        nt.links.new(dot.outputs["Value"], light.inputs["Value"])
        lit = n.new("ShaderNodeMix")
        lit.data_type, lit.blend_type = "RGBA", "MULTIPLY"
        lit.inputs["Factor"].default_value = 1.0
        nt.links.new(tex.outputs[0], lit.inputs[6])
        comb = n.new("ShaderNodeCombineColor")
        for k in range(3):
            nt.links.new(light.outputs["Result"], comb.inputs[k])
        nt.links.new(comb.outputs[0], lit.inputs[7])
        # lava cracks: Voronoi cell edges, widened by the value node 'crack'
        tc = n.new("ShaderNodeTexCoord")
        noise = n.new("ShaderNodeTexNoise")
        noise.inputs["Scale"].default_value = 3.0
        nt.links.new(tc.outputs["Object"], noise.inputs["Vector"])
        warp = n.new("ShaderNodeVectorMath")
        warp.operation = "MULTIPLY_ADD"
        warp.inputs[1].default_value = (0.25, 0.25, 0.25)
        nt.links.new(noise.outputs["Color"], warp.inputs[0])
        nt.links.new(tc.outputs["Object"], warp.inputs[2])
        vor = n.new("ShaderNodeTexVoronoi")
        vor.feature = "DISTANCE_TO_EDGE"
        vor.inputs["Scale"].default_value = 4.5
        nt.links.new(warp.outputs[0], vor.inputs["Vector"])
        crack = n.new("ShaderNodeValue")
        crack.name = "crack"
        crack.outputs[0].default_value = 0.0
        div = n.new("ShaderNodeMath")
        div.operation = "DIVIDE"
        nt.links.new(vor.outputs["Distance"], div.inputs[0])
        nt.links.new(crack.outputs[0], div.inputs[1])
        mask = n.new("ShaderNodeMapRange")                 # 1 inside a crack, 0 outside
        mask.inputs["From Min"].default_value, mask.inputs["From Max"].default_value = 1.0, 0.3
        nt.links.new(div.outputs[0], mask.inputs["Value"])
        heat = n.new("ShaderNodeValue")                    # how far round the globe the cracks have spread
        heat.name = "heat"
        hd = n.new("ShaderNodeCombineXYZ")                 # direction to the black hole (set every frame)
        hd.name = "holedir"
        face = n.new("ShaderNodeVectorMath")
        face.operation = "DOT_PRODUCT"
        nt.links.new(geo.outputs["Normal"], face.inputs[0])
        nt.links.new(hd.outputs[0], face.inputs[1])
        front = n.new("ShaderNodeMath")                    # 1 on the facing side first, then further round
        front.operation = "MULTIPLY_ADD"
        nt.links.new(heat.outputs[0], front.inputs[0])
        front.inputs[1].default_value = 2.4
        nt.links.new(face.outputs["Value"], front.inputs[2])
        spread = n.new("ShaderNodeMapRange")
        spread.inputs["From Min"].default_value, spread.inputs["From Max"].default_value = 0.6, 1.1
        nt.links.new(front.outputs[0], spread.inputs["Value"])
        gate = n.new("ShaderNodeMath")
        gate.operation = "MULTIPLY"
        nt.links.new(mask.outputs["Result"], gate.inputs[0])
        nt.links.new(spread.outputs["Result"], gate.inputs[1])
        mask = gate
        lava = n.new("ShaderNodeValToRGB")
        lava.color_ramp.elements[0].color = (0.5, 0.02, 0.0, 1)
        lava.color_ramp.elements[1].color = (1.0, 0.45, 0.06, 1)
        nt.links.new(mask.outputs[0], lava.inputs[0])
        mixc = n.new("ShaderNodeMix")
        mixc.data_type = "RGBA"
        nt.links.new(mask.outputs[0], mixc.inputs[0])
        nt.links.new(lit.outputs[2], mixc.inputs[6])
        glow = n.new("ShaderNodeMix")
        glow.data_type, glow.blend_type = "RGBA", "MULTIPLY"
        glow.inputs["Factor"].default_value = 1.0
        glow.inputs[7].default_value = (2.8, 2.8, 2.8, 1)
        nt.links.new(lava.outputs[0], glow.inputs[6])
        nt.links.new(glow.outputs[2], mixc.inputs[7])
        e = n.new("ShaderNodeEmission")
        nt.links.new(mixc.outputs[2], e.inputs[0])
        return e.outputs[0]
    return material("earth_m", b)


def disk_mat():
    """The accretion disk: white-hot inside, orange, then fading red, with swirling streaks."""
    def b(nt):
        n = nt.nodes
        tc = n.new("ShaderNodeTexCoord")
        ln = n.new("ShaderNodeVectorMath")
        ln.operation = "LENGTH"
        nt.links.new(tc.outputs["Object"], ln.inputs[0])
        rr = n.new("ShaderNodeMapRange")
        rr.inputs["From Min"].default_value, rr.inputs["From Max"].default_value = 1.5, 6.0
        nt.links.new(ln.outputs["Value"], rr.inputs["Value"])
        ramp = n.new("ShaderNodeValToRGB")
        els = ramp.color_ramp.elements
        els[0].position, els[0].color = 0.0, (1.0, 0.96, 0.88, 1)
        els[1].position, els[1].color = 1.0, (0.5, 0.06, 0.0, 1)
        mid = els.new(0.3)
        mid.color = (1.0, 0.55, 0.15, 1)
        nt.links.new(rr.outputs["Result"], ramp.inputs[0])
        wave = n.new("ShaderNodeTexWave")
        wave.wave_type, wave.rings_direction = "RINGS", "SPHERICAL"
        wave.inputs["Scale"].default_value = 2.2
        wave.inputs["Distortion"].default_value = 9.0
        wave.inputs["Detail"].default_value = 6.0
        nt.links.new(tc.outputs["Object"], wave.inputs["Vector"])
        streak = n.new("ShaderNodeMapRange")
        streak.inputs["To Min"].default_value, streak.inputs["To Max"].default_value = 0.45, 1.5
        nt.links.new(wave.outputs["Fac"], streak.inputs["Value"])
        col = n.new("ShaderNodeMix")
        col.data_type, col.blend_type = "RGBA", "MULTIPLY"
        col.inputs["Factor"].default_value = 1.0
        nt.links.new(ramp.outputs[0], col.inputs[6])
        sc = n.new("ShaderNodeCombineColor")
        for k in range(3):
            nt.links.new(streak.outputs["Result"], sc.inputs[k])
        nt.links.new(sc.outputs[0], col.inputs[7])
        e = n.new("ShaderNodeEmission")
        e.inputs[1].default_value = 5.0
        nt.links.new(col.outputs[2], e.inputs[0])
        alpha = n.new("ShaderNodeMath")                  # fades out towards the outer edge
        alpha.operation = "POWER"
        inv = n.new("ShaderNodeMath")
        inv.operation = "SUBTRACT"
        inv.inputs[0].default_value = 1.0
        nt.links.new(rr.outputs["Result"], inv.inputs[1])
        nt.links.new(inv.outputs[0], alpha.inputs[0])
        alpha.inputs[1].default_value = 1.3
        tr = n.new("ShaderNodeBsdfTransparent")
        mix = n.new("ShaderNodeMixShader")
        nt.links.new(alpha.outputs[0], mix.inputs[0])
        nt.links.new(tr.outputs[0], mix.inputs[1])
        nt.links.new(e.outputs[0], mix.inputs[2])
        return mix.outputs[0]
    return material("disk_m", b)


def annulus(name, inner, outer, mat, seg=160, rings=10):
    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    vs = [[bm.verts.new(((inner + (outer - inner) * s / rings) * math.cos(2 * math.pi * i / seg),
                         (inner + (outer - inner) * s / rings) * math.sin(2 * math.pi * i / seg), 0))
           for i in range(seg)] for s in range(rings + 1)]
    for s in range(rings):
        for i in range(seg):
            bm.faces.new((vs[s][i], vs[s][(i + 1) % seg], vs[s + 1][(i + 1) % seg], vs[s + 1][i]))
    bm.to_mesh(me)
    bm.free()
    ob = link(bpy.data.objects.new(name, me))
    ob.data.materials.append(mat)
    return ob


def camera_at(t):
    v = [catmull(KEYS, t, c) for c in range(1, 7)]
    return Vector(v[:3]), Vector(v[3:])


def build():
    reset()
    stars = starfield(800, 6000, 1.6)
    tide = link(bpy.data.objects.new("tide", None))   # carries the stretch, so Earth itself stays upright
    tide.rotation_mode = "QUATERNION"
    earth = sphere("earth", 1.0, earth_mat(), seg=160)
    earth.rotation_mode = "QUATERNION"
    earth.parent = tide
    atmo = sphere("atmo", 1.03, glass("atmo_m", (0.35, 0.6, 1.0), 1.2, power=4.0, edge=True), seg=96)
    atmo.parent = earth
    moon = sphere("moon", MOON_R, planet_mat("moon_m", "moon.jpg", (0.7, 0.7, 0.7), None), seg=64)
    moon_trail = ribbon("moon_trail", (1.0, 0.6, 0.3), 3.0)
    shadow = sphere("hole", 1.0, emission("hole_m", (0, 0, 0), 0.0), seg=64)
    disk = annulus("disk", 1.5, 6.0, disk_mat())
    disk.rotation_mode = "QUATERNION"
    photon = glow_ring("photon", 0.98, 1.3, (1.0, 0.9, 0.75), 14.0)
    lensed = glow_ring("lensed", 1.15, 3.4, (1.0, 0.55, 0.2), 4.5)
    for ob in (photon, lensed):
        ob.rotation_mode = "QUATERNION"
    for m in bpy.data.materials:                      # smooth see-through glows instead of grainy dithering
        if m.name in ("atmo_m", "disk_m", "photon_m", "lensed_m", "moon_trail_m"):
            m.surface_render_method = "BLENDED"
    cam = link(bpy.data.objects.new("cam", bpy.data.cameras.new("cam")))
    cam.data.angle = math.radians(50)
    cam.data.clip_start, cam.data.clip_end = 0.02, 5000
    bpy.context.scene.camera = cam
    sd_earth = earth.data.materials[0].node_tree.nodes["sundir"]
    sd_moon = moon.data.materials[0].node_tree.nodes["sundir"]
    crack = earth.data.materials[0].node_tree.nodes["crack"]
    heat = earth.data.materials[0].node_tree.nodes["heat"]
    holedir = earth.data.materials[0].node_tree.nodes["holedir"]
    for k, v in enumerate(SUN_DIR):
        sd_earth.inputs[k].default_value = v
        sd_moon.inputs[k].default_value = v
    stretch = [stretch_at(f / FPS) for f in range(FRAMES)]

    def at(f):
        t = f / FPS
        eye, tgt = camera_at(t)
        look_at(cam, eye, tgt, Vector((0, 0, 1)))
        stars.location = eye
        h = hole_at(t)
        shadow.location = disk.location = h
        to_cam = (eye - h).normalized()
        # the disk is always seen a little from above, like the famous movie image
        n0 = Vector((0, 0, 1))
        n = (n0 - to_cam * n0.dot(to_cam)).normalized() * math.cos(math.radians(11)) + to_cam * math.sin(
            math.radians(11))
        disk.rotation_quaternion = n.to_track_quat("Z", "Y") @ Quaternion((0, 0, 1), t * 0.8)   # slow swirl
        for ob, back in ((photon, 0.05), (lensed, 0.1)):  # camera-facing rings behind the shadow
            ob.rotation_quaternion = to_cam.to_track_quat("Z", "Y")
            ob.location = h - to_cam * back
        # Earth: stretched towards the black hole, then cracked
        s = stretch[min(f, FRAMES - 1)]
        axis = h.normalized()
        tq = axis.to_track_quat("Z", "Y")
        tide.rotation_quaternion = tq
        tide.scale = (1 - 0.16 * s, 1 - 0.16 * s, 1 + 0.55 * s)
        upright = Quaternion((1, 0, 0), math.radians(18)) @ Quaternion((0, 0, 1), math.radians(-95) + t * 0.012)
        earth.rotation_quaternion = tq.inverted() @ upright            # Africa and Europe face the camera
        crack.outputs[0].default_value = 0.0001 + 0.055 * smooth(13.6, 18.0, t)
        heat.outputs[0].default_value = -1.0 + 1.5 * smooth(13.6, 19.5, t)     # -1: none, 0.5: all round
        for k, v in enumerate(axis):
            holedir.inputs[k].default_value = v
        # the Moon
        m = moon_at(t)
        gone = t >= GONE
        moon.hide_render = gone
        moon.location = m
        moon.rotation_euler = (0.3, 0, t * 0.4)
        hist = [moon_at(max(0.0, t - k / FPS)) for k in range(36, -1, -1)] if GRAB < t < GONE + 0.6 else []
        moon_trail.hide_render = len(hist) < 3
        if hist:
            fade = 1.0 if t < GONE else max(0.0, 1 - (t - GONE) / 0.6)
            set_ribbon(moon_trail, hist, eye, 5.0, 1.2, fade)
        labels = [("earth", Vector((0, 0, 0))), ("hole", h + Vector((0, 0, 1.2)))]
        if not gone:
            labels.append(("moon", m))
        dist_km = (h.length - 1.0) * 6371 * 6                    # stylised: 1 unit ~ 6 Earth radii on screen
        return labels, {"hole_dist": round(h.length, 2), "km": int(dist_km), "moon": not gone,
                        "crack": round(smooth(13.6, 19.0, t), 3), "stretch": round(s, 3)}

    return at


def render():
    at = build()
    sc = bpy.context.scene
    import os
    if os.environ.get("PREVIEW"):                        # quick low-resolution check of the framing
        sc.render.resolution_percentage, sc.eevee.taa_render_samples = 30, 8
    OUT.mkdir(parents=True, exist_ok=True)
    lpath = OUT / "labels.json"
    data = json.loads(lpath.read_text()) if lpath.exists() else {}
    for f in (ONLY or range(1, FRAMES + 1)):
        labels, info = at(f - 1)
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
