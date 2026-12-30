"""Blender scene: the opening of the Gargantua Short, seen from the ground. A quiet car park at night; the
camera tilts up and the black hole fills the sky; then the sky burns red and the ground breaks up and flies
upward. 5.5 s, rendered to replace the first frames of gargantua.py.

Run with Blender:  blender -b --factory-startup --python blender/gargantua_pov.py -- <out_dir> [frames|all]
"""
import math
import os
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import bmesh  # noqa: E402
import bpy  # noqa: E402
from mathutils import Euler, Quaternion, Vector  # noqa: E402

from blib import FPS, link, look_at, material, points_object, reset  # noqa: E402

ARGS = sys.argv[sys.argv.index("--") + 1:]
OUT = Path(ARGS[0])
ONLY = None if len(ARGS) < 2 or ARGS[1] == "all" else [int(x) for x in ARGS[1].split(",")]
SPRITES = Path("D:/ytp-media/work/bh3d/sprites2")
SECONDS = 5.5
FRAMES = int(FPS * SECONDS)
HALF = 27.0
HOLE_DIR = Vector((0.1, 1.0, 0.66)).normalized()      # where the black hole hangs in the sky
HOLE_DIST, HOLE_SCALE = 900.0, 36.0
RED0, RED1 = 3.3, 4.3                                    # the sky turns red
LIFT0 = 3.6                                              # the ground starts to fly up
EYE = Vector((0.0, 0.0, 59.2))


def ground_h(x, y):
    hill = 60.0 * (1 - smooth(-12, 95, y))                  # our cliff top, falling to the valley
    far = 95.0 * smooth(720, 1050, y) * (0.55 + 0.3 * math.sin(x / 110) + 0.2 * math.sin(x / 41 + 1))
    bumps = 0.8 * math.sin(x * 0.13 + y * 0.07) + 0.6 * math.sin(x * 0.05 - y * 0.11)
    return hill + far + bumps


def grass():
    def b(nt):
        n = nt.nodes
        tc = n.new("ShaderNodeTexCoord")
        no = n.new("ShaderNodeTexNoise")
        no.inputs["Scale"].default_value = 0.02
        no.inputs["Detail"].default_value = 12.0
        nt.links.new(tc.outputs["Object"], no.inputs["Vector"])
        ramp = n.new("ShaderNodeValToRGB")
        ramp.color_ramp.elements[0].color = (0.012, 0.014, 0.01, 1)
        ramp.color_ramp.elements[1].color = (0.05, 0.045, 0.03, 1)
        nt.links.new(no.outputs["Fac"], ramp.inputs[0])
        p = n.new("ShaderNodeBsdfPrincipled")
        nt.links.new(ramp.outputs[0], p.inputs["Base Color"])
        p.inputs["Roughness"].default_value = 0.92
        return p.outputs[0]
    return material("grass", b)


def city_emit(nt):
    at = nt.nodes.new("ShaderNodeAttribute")
    at.attribute_name = "col"
    e = nt.nodes.new("ShaderNodeEmission")
    e.inputs[1].default_value = 7.0
    nt.links.new(at.outputs["Color"], e.inputs[0])
    return e.outputs[0]


def smooth(a, b, t):
    u = max(0.0, min(1.0, (t - a) / (b - a)))
    return u * u * (3 - 2 * u)


def principled(name, color, rough=0.6, emit=None, strength=0.0):
    def b(nt):
        p = nt.nodes.new("ShaderNodeBsdfPrincipled")
        p.inputs["Base Color"].default_value = (*color, 1)
        p.inputs["Roughness"].default_value = rough
        if emit:
            p.inputs["Emission Color"].default_value = (*emit, 1)
            p.inputs["Emission Strength"].default_value = strength
        return p.outputs[0]
    return material(name, b)


def asphalt():
    def b(nt):
        n = nt.nodes
        tc = n.new("ShaderNodeTexCoord")
        no = n.new("ShaderNodeTexNoise")
        no.inputs["Scale"].default_value = 0.35
        no.inputs["Detail"].default_value = 12.0
        nt.links.new(tc.outputs["Object"], no.inputs["Vector"])
        ramp = n.new("ShaderNodeValToRGB")
        ramp.color_ramp.elements[0].color = (0.018, 0.018, 0.02, 1)
        ramp.color_ramp.elements[1].color = (0.07, 0.07, 0.075, 1)
        nt.links.new(no.outputs["Fac"], ramp.inputs[0])
        pud = n.new("ShaderNodeTexNoise")                  # puddles and holes: dark and shiny
        pud.inputs["Scale"].default_value = 0.09
        pud.inputs["Detail"].default_value = 6.0
        nt.links.new(tc.outputs["Object"], pud.inputs["Vector"])
        pr = n.new("ShaderNodeMapRange")
        pr.inputs["From Min"].default_value, pr.inputs["From Max"].default_value = 0.6, 0.64
        pr.inputs["To Min"].default_value, pr.inputs["To Max"].default_value = 0.75, 0.08
        nt.links.new(pud.outputs["Fac"], pr.inputs["Value"])
        bump = n.new("ShaderNodeBump")
        bump.inputs["Strength"].default_value = 0.35
        fine = n.new("ShaderNodeTexNoise")
        fine.inputs["Scale"].default_value = 9.0
        nt.links.new(tc.outputs["Object"], fine.inputs["Vector"])
        nt.links.new(fine.outputs["Fac"], bump.inputs["Height"])
        p = n.new("ShaderNodeBsdfPrincipled")
        nt.links.new(ramp.outputs[0], p.inputs["Base Color"])
        nt.links.new(pr.outputs["Result"], p.inputs["Roughness"])
        nt.links.new(bump.outputs[0], p.inputs["Normal"])
        return p.outputs[0]
    return material("asphalt", b)


def sky():
    """World: dark night sky, purple glow low down, drifting pink clouds; 'red' turns it to fire."""
    w = bpy.context.scene.world
    nt = w.node_tree
    n = nt.nodes
    for x in list(n):
        n.remove(x)
    out = n.new("ShaderNodeOutputWorld")
    tc = n.new("ShaderNodeTexCoord")
    sep = n.new("ShaderNodeSeparateXYZ")
    nt.links.new(tc.outputs["Generated"], sep.inputs[0])
    hz = n.new("ShaderNodeMapRange")
    hz.inputs["From Min"].default_value, hz.inputs["From Max"].default_value = 0.0, 0.55
    nt.links.new(sep.outputs["Z"], hz.inputs["Value"])
    grad = n.new("ShaderNodeValToRGB")
    e = grad.color_ramp.elements
    e[0].color = (0.16, 0.05, 0.13, 1)
    e[1].color = (0.004, 0.004, 0.012, 1)
    nt.links.new(hz.outputs["Result"], grad.inputs[0])
    red = n.new("ShaderNodeValue")
    red.name = "red"
    fire = n.new("ShaderNodeValToRGB")
    f = fire.color_ramp.elements
    f[0].color = (0.9, 0.12, 0.03, 1)
    f[1].color = (0.05, 0.01, 0.06, 1)
    nt.links.new(hz.outputs["Result"], fire.inputs[0])
    mix = n.new("ShaderNodeMix")
    mix.data_type = "RGBA"
    nt.links.new(red.outputs[0], mix.inputs[0])
    nt.links.new(grad.outputs[0], mix.inputs[6])
    nt.links.new(fire.outputs[0], mix.inputs[7])
    cl = n.new("ShaderNodeTexNoise")                       # clouds
    cl.noise_dimensions = "4D"
    cl.name = "clouds"
    cl.inputs["Scale"].default_value = 2.2
    cl.inputs["Detail"].default_value = 10.0
    cl.inputs["Roughness"].default_value = 0.6
    nt.links.new(tc.outputs["Generated"], cl.inputs["Vector"])
    cr = n.new("ShaderNodeMapRange")
    cr.inputs["From Min"].default_value, cr.inputs["From Max"].default_value = 0.5, 0.75
    nt.links.new(cl.outputs["Fac"], cr.inputs["Value"])
    band = n.new("ShaderNodeMapRange")                     # clouds only in the lower sky
    band.inputs["From Min"].default_value, band.inputs["From Max"].default_value = 0.5, 0.05
    nt.links.new(sep.outputs["Z"], band.inputs["Value"])
    cm = n.new("ShaderNodeMath")
    cm.operation = "MULTIPLY"
    nt.links.new(cr.outputs["Result"], cm.inputs[0])
    nt.links.new(band.outputs["Result"], cm.inputs[1])
    cc = n.new("ShaderNodeMix")
    cc.data_type = "RGBA"
    nt.links.new(red.outputs[0], cc.inputs[0])
    cc.inputs[6].default_value = (0.55, 0.22, 0.42, 1)
    cc.inputs[7].default_value = (1.0, 0.35, 0.08, 1)
    add = n.new("ShaderNodeMix")
    add.data_type = "RGBA"
    nt.links.new(cm.outputs[0], add.inputs[0])
    nt.links.new(mix.outputs[2], add.inputs[6])
    nt.links.new(cc.outputs[2], add.inputs[7])
    bg = n.new("ShaderNodeBackground")
    bg.inputs[1].default_value = 1.0
    nt.links.new(add.outputs[2], bg.inputs[0])
    nt.links.new(bg.outputs[0], out.inputs[0])
    return red, cl


def hole_card():
    img = bpy.data.images.load(str(SPRITES / "bh0001.png"))
    if not os.environ.get("STILL_BH"):
        img.source = "SEQUENCE"

    def b(nt):
        n = nt.nodes
        tex = n.new("ShaderNodeTexImage")
        tex.image = img
        tex.interpolation = "Cubic"
        tex.image_user.frame_duration = FRAMES
        tex.image_user.frame_start = 1
        tex.image_user.use_auto_refresh = True
        em = n.new("ShaderNodeEmission")
        em.name = "glow"
        em.inputs[1].default_value = 1.0
        nt.links.new(tex.outputs["Color"], em.inputs[0])
        tr = n.new("ShaderNodeBsdfTransparent")
        mix = n.new("ShaderNodeMixShader")
        nt.links.new(tex.outputs["Alpha"], mix.inputs[0])
        nt.links.new(tr.outputs[0], mix.inputs[1])
        nt.links.new(em.outputs[0], mix.inputs[2])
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
    pos = EYE + HOLE_DIR * HOLE_DIST
    ob.location = pos
    ob.scale = (HOLE_SCALE,) * 3
    face = (EYE - pos).normalized()
    ob.rotation_mode = "QUATERNION"
    ob.rotation_quaternion = Quaternion(face, math.radians(-28)) @ face.to_track_quat("Z", "Y")
    return ob, m.node_tree.nodes["glow"]


def box(name, size, loc, mat):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    ob = link(bpy.data.objects.new(name, me))
    ob.scale, ob.location = size, loc
    ob.data.materials.append(mat)
    return ob


def rock_mesh(seed):
    rnd = random.Random(seed)
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=2, radius=1.0)
    for v in bm.verts:
        v.co *= 0.65 + 0.5 * rnd.random()
    me = bpy.data.meshes.new(f"rock{seed}")
    bm.to_mesh(me)
    bm.free()
    for p in me.polygons:
        p.use_smooth = False
    return me


def build():
    reset()
    sc = bpy.context.scene
    sc.eevee.taa_render_samples = 24
    sc.view_settings.view_transform = "AgX"
    sc.view_settings.look = "AgX - Punchy"
    red, clouds = sky()
    # stars
    rnd = random.Random(3)
    sm = principled("star", (0, 0, 0), emit=(1, 1, 1), strength=6.0)
    bm = bmesh.new()
    for _ in range(1500):
        d = Vector((rnd.gauss(0, 1), rnd.gauss(0, 1), abs(rnd.gauss(0, 1)) + 0.05)).normalized()
        bmesh.ops.create_icosphere(bm, subdivisions=1, radius=1.1 + 2.5 * rnd.random() ** 6,
                                   matrix=__import__("mathutils").Matrix.Translation(EYE + d * 2500))
    me = bpy.data.meshes.new("stars")
    bm.to_mesh(me)
    bm.free()
    st = link(bpy.data.objects.new("stars", me))
    st.data.materials.append(sm)
    card, glow = hole_card()
    # we stand on a dark hilltop above a valley full of city lights, mountains behind
    nx, ny = 220, 280
    verts, faces = [], []
    for j in range(ny):
        y = -80 + 1180 * (j / (ny - 1)) ** 1.7
        for i in range(nx):
            x = -1100 + 2200 * i / (nx - 1)
            verts.append((x, y, ground_h(x, y)))
    for j in range(ny - 1):
        for i in range(nx - 1):
            k = j * nx + i
            faces.append((k, k + 1, k + nx + 1, k + nx))
    gm = bpy.data.meshes.new("ground")
    gm.from_pydata(verts, [], faces)
    for poly in gm.polygons:
        poly.use_smooth = True
    ground = link(bpy.data.objects.new("ground", gm))
    ground.data.materials.append(grass())
    pts, cols, rads = [], [], []
    roads = [(rnd.uniform(-500, 500), rnd.uniform(40, 620), rnd.uniform(0, math.pi)) for _ in range(80)]
    for _ in range(18000):
        if rnd.random() < 0.7:                             # along streets
            cx, cy, ang = rnd.choice(roads)
            s = rnd.uniform(-260, 260)
            x, y = cx + math.cos(ang) * s + rnd.gauss(0, 1.5), cy + math.sin(ang) * s * 0.5 + rnd.gauss(0, 1.5)
        else:
            x, y = rnd.gauss(0, 330), 30 + 610 * rnd.random() ** 1.6
        if not (45 < y < 650) or abs(x) > 120 + y * 0.9 or (y < 100 and rnd.random() < 0.45):
            continue
        pts.append((x, y, ground_h(x, y) + 0.4))
        warm = rnd.random()
        cols.append((1.0, 0.55 + 0.35 * warm, 0.2 + 0.6 * warm ** 3))
        dist = (Vector(pts[-1]) - EYE).length
        rads.append(dist * 0.0011 * rnd.uniform(0.5, 1.2) * (1 + 2.0 * rnd.random() ** 12))
    cm = material("city_m", city_emit)
    points_object("city", pts, rads, cm, cols)
    md = bpy.data.lights.new("moonlight", "SUN")              # faint cool light so the hills are not pure black
    md.color, md.energy = (0.55, 0.62, 1.0), 0.08
    mo = link(bpy.data.objects.new("moonlight", md))
    mo.rotation_euler = (math.radians(55), 0, math.radians(200))
    # light from the black hole
    sd = bpy.data.lights.new("hole_light", "SUN")
    sd.color = (0.75, 0.5, 0.9)
    sd.angle = math.radians(8)
    sun = link(bpy.data.objects.new("hole_light", sd))
    sun.rotation_mode = "QUATERNION"
    sun.rotation_quaternion = (-HOLE_DIR).to_track_quat("-Z", "Y")
    # rocks and chunks of ground that fly up toward the black hole
    rock = principled("rock", (0.08, 0.05, 0.04), 0.85)
    rocks = []
    for i in range(140):
        ob = link(bpy.data.objects.new(f"rock{i}", rock_mesh(i)))
        ob.data.materials.append(rock)
        sx, sy = rnd.uniform(-110, 110), rnd.uniform(60, 260)
        start = Vector((sx, sy, ground_h(sx, sy)))
        s = rnd.uniform(0.6, 3.0) * (1 + sy / 80)
        rocks.append((ob, start, s, rnd.uniform(LIFT0, LIFT0 + 1.6), rnd.uniform(0.6, 1.4),
                      Euler((rnd.random() * 6, rnd.random() * 6, rnd.random() * 6))))
    cam = link(bpy.data.objects.new("cam", bpy.data.cameras.new("cam")))
    cam.data.angle = math.radians(62)
    cam.data.clip_start, cam.data.clip_end = 0.05, 8000
    sc.camera = cam

    def at(f):
        t = f / FPS
        sc.frame_set(f + 1)
        # camera: looks at the ground, then tilts up to the sky; shakes as the ground breaks
        pitch = math.radians(-25 + 43 * smooth(0.7, 2.6, t) + 4 * smooth(3.6, 5.5, t))
        yaw = math.radians(-6 + 10 * smooth(0.0, 5.5, t))
        a = 0.004 + 0.03 * smooth(3.4, 4.6, t)
        sh = Vector((math.sin(t * 27) + 0.6 * math.sin(t * 43), 0, math.sin(t * 31 + 1) + 0.5 * math.sin(t * 47)))
        fwd = Vector((math.sin(yaw) * math.cos(pitch), math.cos(yaw) * math.cos(pitch), math.sin(pitch)))
        eye = EYE + Vector((0, 1.2 * t, 0)) + sh * a * 3
        look_at(cam, eye, eye + fwd * 10 + sh * a, Vector((0, 0, 1)))
        cam.data.angle = math.radians(62 - 6 * smooth(2.4, 5.5, t))
        r = smooth(RED0, RED1, t)
        red.outputs[0].default_value = r
        clouds.inputs["W"].default_value = t * 0.08
        glow.inputs[1].default_value = 1.0 + 0.6 * r
        sd.energy = 0.25 + 2.5 * r
        sd.color = (0.75 + 0.25 * r, 0.5 - 0.15 * r, 0.9 - 0.75 * r)
        for ob, start, s, t0, sp, rot in rocks:
            age = t - t0
            if age < 0:
                ob.location, ob.scale = start - Vector((0, 0, 3)), (s,) * 3
                continue
            up = HOLE_DIR * (sp * (12 * age + 50 * age * age))
            ob.location = start + up + Vector((0, 0, 0.3))
            ob.scale = (s,) * 3
            ob.rotation_euler = Euler((rot.x + age * 2 * sp, rot.y + age * 1.5, rot.z + age * sp))

    return at


def render():
    at = build()
    sc = bpy.context.scene
    if os.environ.get("PREVIEW"):
        sc.render.resolution_percentage, sc.eevee.taa_render_samples = 35, 8
    OUT.mkdir(parents=True, exist_ok=True)
    for f in (ONLY or range(1, FRAMES + 1)):
        out = OUT / f"f{f:04d}.png"
        if ONLY or not out.exists():
            at(f - 1)
            bpy.context.view_layer.update()
            sc.render.filepath = str(out)
            bpy.ops.render.render(write_still=True)
        print(f"rendered {f}/{FRAMES}", flush=True)


render()
