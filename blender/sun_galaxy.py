"""Blender scene for the "Sun drags the planets through the Milky Way" Short: the concept of ebd0XMp5vR0, our own animation.

ONE continuous camera flight, 25 s, that ends where it starts (the Short loops), like the reference:
   0-5 s   the whole galaxy from the side: the Sun's bright arc on the left, black hole and bubbles on the right;
           the camera dives towards the Sun
   5-10 s  beside the Sun: the planets' corkscrew trails stretch out sideways behind it
  10-16 s  the camera turns until the corkscrew stands upright, the planets labelled round the Sun
  16-19 s  it swings back to the side view
  19-25 s  a fast pull-out through the red bubble, settling on the opening view
Frame-by-frame notes of the reference: D:/ytp-media/references/ebd0XMp5vR0/

Run with Blender:  blender -b --factory-startup --python blender/sun_galaxy.py -- <out_dir> [frames]
Writes <out_dir>/f0001.png ... and <out_dir>/labels.json (label positions and camera distance for compose.py).
"""
import json
import math
import random
import sys
from pathlib import Path

import bmesh
import bpy
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Matrix, Vector

ARGS = sys.argv[sys.argv.index("--") + 1:]
OUT = Path(ARGS[0])
ONLY = None if len(ARGS) < 2 or ARGS[1] == "all" else [int(x) for x in ARGS[1].split(",")]
TEX = Path("D:/ytp-media/tools/textures")
FPS, W, H = 30, 1080, 1920
SECONDS = 25.0
FRAMES = int(SECONDS * FPS)
random.seed(7)

# camera keys: time, how far the aim moves from the Sun towards the centre (0-1), distance from the aim,
# azimuth round the Sun (180 = behind it, 90 = beside it, 0 = ahead), elevation, roll (1 = the trail runs up the screen)
KEYS = [  # azimuth 270 = beside the Sun on the galaxy-centre side, looking out (dark sky behind it)
    (0.0, 0.52, 84.0, 180, 13, 0.0),
    (2.0, 0.45, 62.0, 183, 13, 0.0),
    (4.0, 0.04, 16.0, 200, 26, 0.0),      # above the disc: dust arms and the Sun's bright arc
    (6.5, 0.02, 5.0, 235, 18, 0.0),
    (9.5, 0.0, 2.4, 265, 9, 0.0),         # beside the Sun: the corkscrew lies sideways
    (12.0, 0.0, 1.4, 295, 5, 0.6),
    (13.8, 0.0, 0.95, 318, 2, 1.0),       # the corkscrew stands upright
    (16.0, 0.0, 1.05, 315, 2, 1.0),
    (18.0, 0.0, 2.6, 275, 8, 0.0),
    (19.0, 0.0, 5.0, 270, 10, 0.0),
    (19.7, 0.0, 24.5, 270, 17, 0.0),      # fast pull-out into the bubble ...
    (20.4, 0.02, 28.0, 270, 20, 0.0),     # ... still inside it, looking back at the Sun
    (21.4, 0.35, 47.0, 215, 13, 0.0),
    (22.8, 0.5, 80.0, 184, 13, 0.0),
    (25.0, 0.52, 84.0, 180, 13, 0.0),
]


def camera_params(t):
    """Smooth (cubic) path through the keys; distance moves in log steps so zooms feel even."""
    ks = [(k[0], k[1], math.log(k[2]), k[3], k[4], k[5]) for k in KEYS]
    i = max(j for j in range(len(ks) - 1) if ks[j][0] <= t) if t < ks[-1][0] else len(ks) - 2
    t0, t1 = ks[i][0], ks[i + 1][0]
    u = (t - t0) / (t1 - t0)

    def tangent(j, c):
        if j == 0 or j == len(ks) - 1:
            return 0.0
        return (ks[j + 1][c] - ks[j - 1][c]) / (ks[j + 1][0] - ks[j - 1][0])
    out = []
    for c in range(1, 6):
        p0, p1 = ks[i][c], ks[i + 1][c]
        m0, m1 = tangent(i, c) * (t1 - t0), tangent(i + 1, c) * (t1 - t0)
        h00, h10, h01, h11 = 2*u**3 - 3*u**2 + 1, u**3 - 2*u**2 + u, -2*u**3 + 3*u**2, u**3 - u**2
        out.append(h00 * p0 + h10 * m0 + h01 * p1 + h11 * m1)
    w, logd, az, el, roll = out
    return min(1, max(0, w)), math.exp(logd), math.radians(az), math.radians(el), min(1, max(0, roll))


# ------------------------------------------------------------------ helpers
def reset():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    sc.render.engine = "BLENDER_EEVEE"
    sc.render.resolution_x, sc.render.resolution_y, sc.render.resolution_percentage = W, H, 100
    sc.render.fps = FPS
    sc.render.image_settings.file_format = "PNG"
    sc.eevee.taa_render_samples = 32
    sc.view_settings.view_transform = "Standard"
    sc.view_settings.look = "Medium High Contrast"
    world = bpy.data.worlds.new("space")
    world.use_nodes = True
    world.node_tree.nodes["Background"].inputs[0].default_value = (0, 0, 0, 1)
    sc.world = world


def material(name, build):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    for n in list(nt.nodes):
        nt.nodes.remove(n)
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    nt.links.new(build(nt), out.inputs[0])
    return m


def emission(name, color, strength):
    def b(nt):
        e = nt.nodes.new("ShaderNodeEmission")
        e.inputs[0].default_value = (*color, 1)
        e.inputs[1].default_value = strength
        return e.outputs[0]
    return material(name, b)


def glass(name, color, strength, power=2.0, edge=True, base=0.0):
    """See-through glow. edge=True: brightest at the outline (a bubble seen side on); False: brightest face-on."""
    def b(nt):
        lw = nt.nodes.new("ShaderNodeLayerWeight")
        lw.inputs["Blend"].default_value = 0.3
        inv = nt.nodes.new("ShaderNodeMath")
        inv.operation = "ADD" if edge else "SUBTRACT"
        inv.inputs[0].default_value = 0.0 if edge else 1.0
        nt.links.new(lw.outputs["Facing"], inv.inputs[1])
        pw = nt.nodes.new("ShaderNodeMath")
        pw.operation = "POWER"
        pw.inputs[1].default_value = power
        nt.links.new(inv.outputs[0], pw.inputs[0])
        add = nt.nodes.new("ShaderNodeMath")
        add.operation = "ADD"
        add.use_clamp = True
        add.inputs[1].default_value = base
        nt.links.new(pw.outputs[0], add.inputs[0])
        e = nt.nodes.new("ShaderNodeEmission")
        e.inputs[0].default_value = (*color, 1)
        e.inputs[1].default_value = strength
        tr = nt.nodes.new("ShaderNodeBsdfTransparent")
        mix = nt.nodes.new("ShaderNodeMixShader")
        nt.links.new(add.outputs[0], mix.inputs[0])
        nt.links.new(tr.outputs[0], mix.inputs[1])
        nt.links.new(e.outputs[0], mix.inputs[2])
        return mix.outputs[0]
    return material(name, b)


def faded(name, color, strength, see_through=False):
    """Emission scaled by the per-vertex attribute 'fade' (trails, the black hole's ring)."""
    def b(nt):
        a = nt.nodes.new("ShaderNodeAttribute")
        a.attribute_name = "fade"
        m = nt.nodes.new("ShaderNodeMath")
        m.operation = "MULTIPLY"
        m.inputs[1].default_value = strength
        nt.links.new(a.outputs["Fac"], m.inputs[0])
        e = nt.nodes.new("ShaderNodeEmission")
        e.inputs[0].default_value = (*color, 1)
        nt.links.new(m.outputs[0], e.inputs[1])
        if not see_through:
            return e.outputs[0]
        tr = nt.nodes.new("ShaderNodeBsdfTransparent")
        mix = nt.nodes.new("ShaderNodeMixShader")
        nt.links.new(a.outputs["Fac"], mix.inputs[0])
        nt.links.new(tr.outputs[0], mix.inputs[1])
        nt.links.new(e.outputs[0], mix.inputs[2])
        return mix.outputs[0]
    return material(name, b)


def near_fade(name, color, strength, near, far):
    """Plain glow that fades out close to the camera (bubble grid lines when flying through)."""
    def b(nt):
        cd = nt.nodes.new("ShaderNodeCameraData")
        mr = nt.nodes.new("ShaderNodeMapRange")
        mr.inputs["From Min"].default_value, mr.inputs["From Max"].default_value = near, far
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


def link(ob):
    bpy.context.collection.objects.link(ob)
    return ob


def sphere(name, radius, mat, seg=64):
    mesh = bpy.data.meshes.new(name)
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=seg, v_segments=seg // 2, radius=radius, calc_uvs=True)
    bm.to_mesh(mesh)
    bm.free()
    for p in mesh.polygons:
        p.use_smooth = True
    ob = link(bpy.data.objects.new(name, mesh))
    ob.data.materials.append(mat)
    return ob


def points_object(name, coords, radii, mat, colors=None):
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata([tuple(c) for c in coords], [], [])
    mesh.attributes.new("rad", "FLOAT", "POINT").data.foreach_set("value", radii)
    if colors:
        mesh.attributes.new("col", "FLOAT_COLOR", "POINT").data.foreach_set(
            "color", [c for rgb in colors for c in (*rgb, 1.0)])
    ob = link(bpy.data.objects.new(name, mesh))
    ng = bpy.data.node_groups.new(name + "_pts", "GeometryNodeTree")
    ng.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    ng.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    gi, go = ng.nodes.new("NodeGroupInput"), ng.nodes.new("NodeGroupOutput")
    m2p = ng.nodes.new("GeometryNodeMeshToPoints")
    attr = ng.nodes.new("GeometryNodeInputNamedAttribute")
    attr.data_type = "FLOAT"
    attr.inputs["Name"].default_value = "rad"
    setm = ng.nodes.new("GeometryNodeSetMaterial")
    setm.inputs["Material"].default_value = mat
    ng.links.new(gi.outputs[0], m2p.inputs["Mesh"])
    ng.links.new(attr.outputs[0], m2p.inputs["Radius"])
    ng.links.new(m2p.outputs[0], setm.inputs["Geometry"])
    ng.links.new(setm.outputs[0], go.inputs[0])
    ob.modifiers.new("pts", "NODES").node_group = ng
    return ob


def colour_points_mat(name, strength, near=3.0, far=15.0):
    """Coloured points that fade out close to the camera, so flying through the disc stays clean."""
    def b(nt):
        a = nt.nodes.new("ShaderNodeAttribute")
        a.attribute_name = "col"
        cd = nt.nodes.new("ShaderNodeCameraData")
        mr = nt.nodes.new("ShaderNodeMapRange")
        mr.inputs["From Min"].default_value, mr.inputs["From Max"].default_value = near, far
        nt.links.new(cd.outputs["View Distance"], mr.inputs["Value"])
        m = nt.nodes.new("ShaderNodeMath")
        m.operation = "MULTIPLY"
        m.inputs[1].default_value = strength
        nt.links.new(mr.outputs["Result"], m.inputs[0])
        e = nt.nodes.new("ShaderNodeEmission")
        nt.links.new(m.outputs[0], e.inputs[1])
        nt.links.new(a.outputs["Color"], e.inputs[0])
        tr = nt.nodes.new("ShaderNodeBsdfTransparent")
        mix = nt.nodes.new("ShaderNodeMixShader")
        nt.links.new(mr.outputs["Result"], mix.inputs[0])
        nt.links.new(tr.outputs[0], mix.inputs[1])
        nt.links.new(e.outputs[0], mix.inputs[2])
        return mix.outputs[0]
    return material(name, b)


def look_at(cam, eye, target, up):
    f = (target - eye).normalized()
    r = f.cross(up)
    if r.length < 1e-6:
        r = f.cross(Vector((0, 0, 1)))
    r.normalize()
    u = r.cross(f)
    cam.matrix_world = Matrix(((r.x, u.x, -f.x, eye.x), (r.y, u.y, -f.y, eye.y),
                               (r.z, u.z, -f.z, eye.z), (0, 0, 0, 1)))


def ribbon(name, color, strength):
    ob = link(bpy.data.objects.new(name, bpy.data.meshes.new(name)))
    ob.data.materials.append(faded(name + "_m", color, strength))
    return ob


def set_ribbon(ob, pts, eye, px, fade_pow=1.3, fade_max=1.0):
    """A camera-facing strip whose width follows the distance, so it keeps ~px pixels on screen."""
    n = len(pts)
    k = px * 2 * math.tan(bpy.context.scene.camera.data.angle / 2) / H
    verts, faces, fade = [], [], []
    for i, p in enumerate(pts):
        d = pts[min(i + 1, n - 1)] - pts[max(i - 1, 0)]
        to_cam = eye - p
        side = d.cross(to_cam)
        if side.length < 1e-12:
            side = Vector((0, 0, 1))
        side = side.normalized() * (k * to_cam.length / 2)
        f = fade_max * (i / (n - 1)) ** fade_pow
        verts += [p - side, p + side]
        fade += [f, f]
        if i:
            j = 2 * i
            faces.append((j - 2, j - 1, j + 1, j))
    me = ob.data
    me.clear_geometry()
    me.from_pydata(verts, [], faces)
    me.attributes.new("fade", "FLOAT", "POINT").data.foreach_set("value", fade)


# ------------------------------------------------------------------ the Sun's path and the planets
SUN_R = 27.0                  # the Sun's distance from the centre of the galaxy
SUN_SPEED = 0.026             # along its orbit, units per second
A0 = math.radians(200)        # where the Sun is at the start
PLANETS = [  # name, orbit radius, period s, size, map, base colour, gas bands (dark, light, band scale)
    ("mercury", 0.013, 0.55, 0.0028, "mercury.png", None, None),
    ("venus", 0.019, 0.9, 0.0042, None, (0.93, 0.8, 0.55), ((0.9, 0.76, 0.5), (0.98, 0.9, 0.72), 4)),
    ("earth", 0.025, 1.25, 0.0046, "earth.jpg", None, None),
    ("mars", 0.031, 1.9, 0.0036, "mars.jpg", None, None),
    ("jupiter", 0.07, 12.0, 0.013, "jupiter.jpg", None, None),
    ("saturn", 0.095, 20.0, 0.011, None, None, ((0.78, 0.66, 0.45), (0.95, 0.88, 0.68), 9)),
    ("uranus", 0.12, 40.0, 0.008, None, None, ((0.55, 0.82, 0.86), (0.68, 0.9, 0.92), 3)),
    ("neptune", 0.145, 60.0, 0.008, None, None, ((0.18, 0.33, 0.85), (0.3, 0.48, 0.95), 4)),
]
TINT = {"mercury": (0.8, 0.78, 0.75), "venus": (1.0, 0.88, 0.65), "earth": (0.6, 0.8, 1.0),
        "mars": (1.0, 0.6, 0.45), "jupiter": (1.0, 0.85, 0.65), "saturn": (1.0, 0.92, 0.7),
        "uranus": (0.65, 0.95, 1.0), "neptune": (0.55, 0.65, 1.0)}
TRAIL_S = 45.0                # how much of each planet's past path is drawn
PLANE = math.radians(28)      # the planets' plane leans from "square to the motion"
VOYAGERS = [("voyager1", (0.55, 0.15, 0.82)), ("voyager2", (0.35, -0.25, -0.9))]  # along T, N, B
VOYAGER_D = 4.5               # not to scale, as in the reference: so they show at every zoom


def sun_frame(t):
    a = A0 - SUN_SPEED * t / SUN_R
    pos = Vector((SUN_R * math.cos(a), SUN_R * math.sin(a), 0.15))
    T = Vector((math.sin(a), -math.cos(a), 0))       # direction of travel
    N = Vector((-math.cos(a), -math.sin(a), 0))      # towards the centre
    return pos, T, N, Vector((0, 0, 1))


def planet_pos(p, t):
    s, T, N, B = sun_frame(t)
    a = 2 * math.pi * t / p[2] + sum(map(ord, p[0])) % 628 / 100
    U, V = N, B * math.cos(PLANE) + T * math.sin(PLANE)
    return s + U * (p[1] * math.cos(a)) + V * (p[1] * math.sin(a))


def voyager_pos(d, t):
    s, T, N, B = sun_frame(t)
    return s + (T * d[0] + N * d[1] + B * d[2]).normalized() * VOYAGER_D


def planet_mat(name, image, color, bands):
    """Planet surface lit by the Sun: a day side and a night side, from a Sun direction set every frame
    (node 'sundir'). Real lights do not work at this tiny scale, so the shading is done in the material."""
    def b(nt):
        if image and (TEX / image).exists():
            tex = nt.nodes.new("ShaderNodeTexImage")
            tex.image = bpy.data.images.load(str(TEX / image))
            hs = nt.nodes.new("ShaderNodeHueSaturation")      # the Cassini Jupiter map is very pale
            hs.inputs["Saturation"].default_value = 2.2 if "jupiter" in name else 1.15
            nt.links.new(tex.outputs[0], hs.inputs["Color"])
            base = hs.outputs[0]
        elif bands:
            tc = nt.nodes.new("ShaderNodeTexCoord")
            wave = nt.nodes.new("ShaderNodeTexWave")
            wave.wave_type, wave.bands_direction = "BANDS", "Z"
            wave.inputs["Scale"].default_value = bands[2]
            wave.inputs["Distortion"].default_value = 2.0
            wave.inputs["Detail"].default_value = 3.0
            nt.links.new(tc.outputs["Object"], wave.inputs["Vector"])
            ramp = nt.nodes.new("ShaderNodeValToRGB")
            ramp.color_ramp.elements[0].color = (*bands[0], 1)
            ramp.color_ramp.elements[1].color = (*bands[1], 1)
            nt.links.new(wave.outputs["Fac"], ramp.inputs[0])
            base = ramp.outputs[0]
        else:
            rgb = nt.nodes.new("ShaderNodeRGB")
            rgb.outputs[0].default_value = (*color, 1)
            base = rgb.outputs[0]
        geo = nt.nodes.new("ShaderNodeNewGeometry")
        sd = nt.nodes.new("ShaderNodeCombineXYZ")
        sd.name = "sundir"
        dot = nt.nodes.new("ShaderNodeVectorMath")
        dot.operation = "DOT_PRODUCT"
        nt.links.new(geo.outputs["Normal"], dot.inputs[0])
        nt.links.new(sd.outputs[0], dot.inputs[1])
        light = nt.nodes.new("ShaderNodeMapRange")          # -0.15..1 -> 0.04..1.4: a soft terminator
        light.inputs["From Min"].default_value, light.inputs["From Max"].default_value = -0.15, 1.0
        light.inputs["To Min"].default_value, light.inputs["To Max"].default_value = 0.04, 1.4
        nt.links.new(dot.outputs["Value"], light.inputs["Value"])
        mul = nt.nodes.new("ShaderNodeMix")
        mul.data_type, mul.blend_type = "RGBA", "MULTIPLY"
        mul.inputs["Factor"].default_value = 1.0
        nt.links.new(base, mul.inputs["A"])
        comb = nt.nodes.new("ShaderNodeCombineColor")
        for k in range(3):
            nt.links.new(light.outputs["Result"], comb.inputs[k])
        nt.links.new(comb.outputs[0], mul.inputs["B"])
        e = nt.nodes.new("ShaderNodeEmission")
        nt.links.new(mul.outputs["Result"], e.inputs[0])
        return e.outputs[0]
    return material(name, b)


def sun_surface(nt):
    tc = nt.nodes.new("ShaderNodeTexCoord")
    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 6.0
    noise.inputs["Detail"].default_value = 8.0
    nt.links.new(tc.outputs["Object"], noise.inputs["Vector"])
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].color = (1.0, 0.45, 0.08, 1)
    ramp.color_ramp.elements[1].color = (1.0, 0.9, 0.55, 1)
    nt.links.new(noise.outputs["Fac"], ramp.inputs[0])
    e = nt.nodes.new("ShaderNodeEmission")
    e.inputs[1].default_value = 5.0
    nt.links.new(ramp.outputs[0], e.inputs[0])
    return e.outputs[0]


def saturn_ring(size):
    inner, outer, seg = size * 1.35, size * 2.3, 128
    verts, faces = [], []
    for i in range(seg):
        a = 2 * math.pi * i / seg
        verts += [(inner * math.cos(a), inner * math.sin(a), 0), (outer * math.cos(a), outer * math.sin(a), 0)]
        j, k = 2 * i, 2 * ((i + 1) % seg)
        faces.append((j, j + 1, k + 1, k))
    me = bpy.data.meshes.new("ring")
    me.from_pydata(verts, [], faces)
    ob = link(bpy.data.objects.new("ring", me))

    def b(nt):
        tc = nt.nodes.new("ShaderNodeTexCoord")
        wave = nt.nodes.new("ShaderNodeTexWave")
        wave.wave_type, wave.rings_direction = "RINGS", "SPHERICAL"
        wave.inputs["Scale"].default_value = 9.0
        nt.links.new(tc.outputs["Object"], wave.inputs["Vector"])
        bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
        bsdf.inputs["Base Color"].default_value = (0.9, 0.8, 0.6, 1)
        bsdf.inputs["Roughness"].default_value = 0.9
        nt.links.new(wave.outputs["Fac"], bsdf.inputs["Alpha"])
        return bsdf.outputs[0]
    ob.data.materials.append(material("ring_m", b))
    return ob


# ------------------------------------------------------------------ the galaxy
GAL_R = 50.0


def galaxy_points():
    """Gold star clouds on near-circular arms, a bright core, faint dust between; thinned round the Sun's path."""
    pts, cols, rads = [], [], []
    pal = [(1.0, 0.66, 0.24)] * 5 + [(1.0, 0.84, 0.55)] * 4 + [(0.85, 0.88, 1.0)]
    sun0 = sun_frame(0)[0]

    def add(x, y, z, col, r):
        if x * x + y * y < 9.0:                     # clear round the black hole
            return
        d = (Vector((x, y, z)) - sun0).length
        if d < 1.2:                                 # nothing right next to the Sun: the camera flies here
            return
        pts.append(Vector((x, y, z)))
        cols.append(col)
        rads.append(r * min(1.0, max(0.12, d / 7.0)))
    pitch = math.radians(9)
    for _ in range(2800):
        arm = random.randrange(2) * math.pi
        r = random.uniform(5, GAL_R)
        a = arm + math.log(r / 4) / math.tan(pitch) + random.gauss(0, 0.08)
        cx, cy, w = r * math.cos(a), r * math.sin(a), random.uniform(0.3, 1.0)
        for _ in range(random.randint(25, 70)):
            add(cx + random.gauss(0, w), cy + random.gauss(0, w), random.gauss(0, 0.25),
                random.choice(pal), 0.026 + 0.04 * random.random() ** 6)
    for _ in range(45000):
        r = random.uniform(3, GAL_R)
        a = random.random() * 2 * math.pi
        add(r * math.cos(a), r * math.sin(a), random.gauss(0, 0.4), random.choice(pal), 0.022)
    for _ in range(40000):
        r = abs(random.gauss(0, 5.0)) + 3.2
        a = random.random() * 2 * math.pi
        add(r * math.cos(a) * 1.3, r * math.sin(a), random.gauss(0, 1.1) * math.exp(-r / 7),
            (1.0, 0.78, 0.45), 0.034)
    return pts, cols, rads


def lobe(name, height, radius, color, wire, skin, flip, neck):
    """A teardrop bubble rising from the centre: faint latitude/longitude lines over a glowing see-through skin."""
    rings, mer = 14, 24
    bm = bmesh.new()
    rows = []
    for i in range(1, rings):
        z = height * i / rings
        r = max(neck, radius * math.sin(math.pi * i / rings) ** 0.7 * (0.35 + 0.65 * (i / rings) ** 0.35))
        rows.append([bm.verts.new((r * math.cos(2 * math.pi * j / mer), r * math.sin(2 * math.pi * j / mer), z))
                     for j in range(mer)])
    top = bm.verts.new((0, 0, height))
    for j in range(mer):
        k = (j + 1) % mer
        bm.faces.new((top, rows[-1][j], rows[-1][k]))
        for a, b in zip(rows, rows[1:]):
            bm.faces.new((a[j], a[k], b[k], b[j]))
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    for p in me.polygons:
        p.use_smooth = True
    s = link(bpy.data.objects.new(name + "_skin", me))
    s.data.materials.append(glass(name + "_skin_m", color, skin, power=1.6, edge=True, base=0.1))
    g = link(bpy.data.objects.new(name + "_grid", me.copy()))
    g.data.materials.clear()
    g.data.materials.append(near_fade(name + "_grid_m", color, wire, 6.0, 20.0))
    wf = g.modifiers.new("wire", "WIREFRAME")
    wf.thickness, wf.use_boundary, wf.use_replace = height * 0.0022, True, True
    for ob in (s, g):
        ob.location.z = -1.3 if flip else 1.3
        if flip:
            ob.scale = (1, 1, -1)


def glow_ring(name, inner, outer, color, strength):
    """A flat ring, brightest at its inner edge and fading outwards: the light round the black hole."""
    seg, steps = 128, 12
    verts, faces, fade = [], [], []
    for s in range(steps + 1):
        r = inner + (outer - inner) * (s / steps) ** 1.6
        for i in range(seg):
            a = 2 * math.pi * i / seg
            verts.append((r * math.cos(a), r * math.sin(a), 0))
            fade.append((1 - s / steps) ** 2.2)
    for s in range(steps):
        for i in range(seg):
            j, k = s * seg + i, s * seg + (i + 1) % seg
            faces.append((j, k, k + seg, j + seg))
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [], faces)
    me.attributes.new("fade", "FLOAT", "POINT").data.foreach_set("value", fade)
    ob = link(bpy.data.objects.new(name, me))
    ob.data.materials.append(faded(name + "_m", color, strength, see_through=True))
    return ob


def starfield(radius, n, strength):
    pts = [Vector((random.gauss(0, 1), random.gauss(0, 1), random.gauss(0, 1))).normalized() * radius
           for _ in range(n)]
    rads = [radius * 0.0007 * (0.5 + random.random() ** 8 * 2.5) for _ in range(n)]
    return points_object("stars", pts, rads, emission("star", (0.92, 0.94, 1.0), strength))


# ------------------------------------------------------------------ build and fly
def build():
    reset()
    # galaxy, black hole, bubbles
    pts, cols, rads = galaxy_points()
    points_object("galaxy", pts, rads, colour_points_mat("galaxy_m", 0.75, near=9.0, far=40.0), cols)
    hole = sphere("hole", 1.35, emission("hole_m", (0, 0, 0), 0.0))
    ring = glow_ring("hole_ring", 1.32, 2.3, (1.0, 0.95, 0.85), 6.0)
    for color, h, r, wire, skin in [((0.9, 0.3, 0.06), 27.0, 7.6, 0.45, 0.8), ((0.95, 0.18, 0.28), 15.5, 5.8, 0.55, 1.0)]:
        for flip in (False, True):
            lobe(f"lobe{h}{flip}", h, r, color, wire, skin, flip, neck=0.9)
    # the Sun and planets
    sun = sphere("sun", 0.0032, material("sun_m", sun_surface))
    halo = sphere("sun_halo", 0.010, glass("sun_halo_m", (1.0, 0.6, 0.22), 2.0, power=2.5, edge=False), seg=32)
    for ob in (sun, halo):
        ob.visible_shadow = False
    light = link(bpy.data.objects.new("light", bpy.data.lights.new("light", "POINT")))
    light.data.energy, light.data.shadow_soft_size = 25.0, 0.002
    light.data.use_shadow = False     # at this tiny scale the shadow maps black everything out
    bodies, trails = [], []
    for p in PLANETS:
        ob = sphere(p[0], p[3], planet_mat(p[0] + "_m", p[4], p[5] or (0.8, 0.8, 0.8), p[6]), seg=48)
        ob.rotation_euler = (math.radians(70), 0, 0)
        if p[0] == "saturn":
            saturn_ring(p[3]).parent = ob
        bodies.append((p, ob))
        trails.append((p, ribbon(p[0] + "_trail", TINT[p[0]], 0.9 if p[1] < 0.04 else 0.7)))
    vgr = [(d, ribbon(n + "_line", (0.85, 0.9, 1.0), 0.9)) for n, d in VOYAGERS]
    arc = ribbon("sun_arc", (1.0, 0.92, 0.75), 2.6)
    stars = starfield(6000, 7000, 1.6)
    cam = link(bpy.data.objects.new("cam", bpy.data.cameras.new("cam")))
    cam.data.angle = math.radians(50)
    cam.data.clip_start, cam.data.clip_end = 0.002, 100000
    bpy.context.scene.camera = cam

    def at(t):
        s, T, N, B = sun_frame(t)
        sun.location = halo.location = light.location = s
        sun.rotation_euler[2] = t * 0.2
        w, dist, az, el, roll = camera_params(t)
        halo.scale = [max(1.0, dist / 1.1)] * 3          # the Sun's glow keeps a visible size from far away
        target = s.lerp(Vector((0, 0, 0)), w)
        direction = (T * math.cos(az) - N * math.sin(az)) * math.cos(el) + B * math.sin(el)
        eye = target + direction * dist
        up = (B * (1 - roll) - T * roll).normalized()
        look_at(cam, eye, target, up)
        stars.location = eye
        to_cam = (eye - hole.location).normalized()
        ring.rotation_euler = to_cam.to_track_quat("Z", "Y").to_euler()
        ring.location = hole.location - to_cam * 0.2
        near = dist < 3.0
        for p, ob in bodies:
            ob.location = planet_pos(p, t)
            ob.rotation_euler[2] = t * 1.5
            sd = ob.data.materials[0].node_tree.nodes["sundir"]
            for k, v in enumerate((s - ob.location).normalized()):
                sd.inputs[k].default_value = v
        for p, tr in trails:
            n = int(min(9000, max(400, 26 * TRAIL_S / p[2])))
            set_ribbon(tr, [planet_pos(p, t - TRAIL_S + TRAIL_S * i / (n - 1)) for i in range(n)], eye,
                       1.6 if near else 1.2, 0.9)
        for d, tr in vgr:
            set_ribbon(tr, [s.lerp(voyager_pos(d, t), i / 30) for i in range(31)], eye, 1.4, 0.0)
        # the Sun's bright arc: its path round the galaxy (thin up close, bold from far away)
        arc_px = 1.0 + 8.0 * min(1.0, max(0.0, (dist - 2.0) / 30.0))
        arc_pts = []
        for i in range(140):
            back = 1.3 * (1 - i / 139) ** 1.0
            a = A0 - SUN_SPEED * t / SUN_R + back
            arc_pts.append(Vector((SUN_R * math.cos(a), SUN_R * math.sin(a), 0.15)))
        set_ribbon(arc, arc_pts, eye, arc_px, 0.8, 0.12 + 0.88 * min(1.0, dist / 20.0))
        return eye, dist

    def labels(t):
        s, T, _, _ = sun_frame(t)
        out = [("sun", s)] + [(p[0], planet_pos(p, t)) for p in PLANETS[::-1]]   # big planets first
        out.append(("motion", s + T * 0.12))
        out += [(n, voyager_pos(d, t)) for n, d in VOYAGERS]
        out += [("g_motion", s + T * 3.5), ("g_hole", Vector((0, 0, -1.6))), ("g_bubble", Vector((4.6, 0, 9.0)))]
        return out
    return at, labels


def render():
    at, labels_of = build()
    sc = bpy.context.scene
    OUT.mkdir(parents=True, exist_ok=True)
    lpath = OUT / "labels.json"
    data = json.loads(lpath.read_text()) if lpath.exists() else {}
    for f in (ONLY or range(1, FRAMES + 1)):
        t = (f - 1) / FPS
        eye, dist = at(t)
        bpy.context.view_layer.update()
        here = []
        for key, pos in labels_of(t):
            x, y, z = world_to_camera_view(sc, sc.camera, pos)
            if z > 0 and -0.1 < x < 1.1 and -0.1 < y < 1.1:
                here.append([key, round(x * W, 1), round((1 - y) * H, 1)])
        data[str(f)] = {"dist": round(dist, 4), "eye": [round(v, 4) for v in eye], "labels": here}
        out = OUT / f"f{f:04d}.png"
        if ONLY or not out.exists():
            sc.render.filepath = str(out)
            bpy.ops.render.render(write_still=True)
        print(f"rendered {f}/{FRAMES}", flush=True)
    lpath.write_text(json.dumps(data))


render()
