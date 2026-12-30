"""Line-up frame: the spirits and fairies of the AI agents team, in the sky-garden light.

blender -b --factory-startup --python spirit_cast.py -- <out_dir> [t] [--pct N] [--samples N]
Writes cast.png plus cast.json (screen position of every spirit for the name labels).
"""
import json
import math
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import bmesh
import bpy
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector, noise

import spirit_world as W
import detail3d as D
import elements3d as E

argv = sys.argv[sys.argv.index("--") + 1:]
opts = {}
for key in ("--pct", "--samples"):
    if key in argv:
        i = argv.index(key)
        opts[key] = int(argv[i + 1])
        argv = argv[:i] + argv[i + 2:]
out = Path(argv[0])
t = float(argv[1]) if len(argv) > 1 else 0.6
out.mkdir(parents=True, exist_ok=True)

# same golden-hour light as the approved sky garden
W.SUN_EL, W.SUN_ROT = math.radians(11), math.radians(205)   # sun behind the camera: warm light on the faces
W.SUN_DISC = True
W.SKY_STR = 0.34
W.CLOUD_COL = (1.7, 1.15, 0.85)
W.HAZE_COL = (1.0, 0.78, 0.55)
W.HAZE_DENS = 0.0011
sc = W.setup(opts.get("--pct", 50), opts.get("--samples", 32))
W.sky_world(sc)
haze = bpy.data.objects["haze"]
haze.scale = (5000, 5000, 600)
haze.location = (0, 1500, 250)
sun = bpy.data.objects["sun"]
sun.data.energy = 3.2
sc.view_settings.exposure = -1.1
sun.data.color = (1.0, 0.7, 0.42)
rr = random.Random(5)

# cloud sea far below
verts, faces = [], []
n = 160
for j in range(n + 1):
    for i in range(n + 1):
        x = -2500 + 5000 * i / n
        y = -300 + 3500 * j / n
        h = sum(a * max(0.0, noise.noise(Vector((x / o, y / o, 1.3))) + 0.25) for o, a in ((180, 28), (70, 12), (25, 4)))
        verts.append((x, y, -60 + h))
for j in range(n):
    for i in range(n):
        a = j * (n + 1) + i
        faces.append((a, a + 1, a + n + 2, a + n + 1))
cm = W.pbr("cloudsea", (1.0, 0.93, 0.88), 1.0, emit=(1.0, 0.72, 0.5), emit_str=0.35)
W.mesh_obj("cloudsea", verts, faces, cm)

# grassy round stage with a white rim, trees and floating islands behind (soft in the background)
gm = D.ground_mat()
bm = bmesh.new()
bmesh.ops.create_circle(bm, cap_ends=True, segments=96, radius=14)
W.bm_obj("stage", bm, gm)
rim = W.pbr("rim", (0.92, 0.9, 0.87), 0.22, coat=0.6)
bm = bmesh.new()
bmesh.ops.create_cone(bm, cap_ends=False, segments=96, radius1=14.2, radius2=14.2, depth=0.5)
W.bm_obj("rim", bm, rim).location.z = -0.2
GT = D.grass_tuft_coll()
gp, gi, gs, gr = [], [], [], []
for k in range(40000):
    a = rr.uniform(0, 6.283)
    d = 14 * math.sqrt(rr.random())
    gp.append((math.cos(a) * d, math.sin(a) * d, 0))
    gi.append(rr.randrange(3))
    gs.append(rr.uniform(0.8, 1.4))
    gr.append(rr.uniform(0, 6.3))
W.instancer("grass", gp, GT, gi, gs, gr)
trees, _ = D.hd_trees()
tp = [(-10, 9, 0), (-6, 12, 0), (7, 11, 0), (11, 8, 0), (1, 13.5, 0), (-12.5, 5, 0), (12.5, 4, 0)]
W.instancer("trees", tp, trees, [0, 1, 2, 0, 4, 5, 5], [0.7, 0.8, 0.75, 0.7, 0.6, 1.2, 1.2], [rr.uniform(0, 6) for _ in tp])
rock = D.rock_mat()
for k, (x, y, z, r) in enumerate([(-60, 140, 30, 22), (70, 170, 50, 28), (5, 260, 15, 40)]):
    bm = bmesh.new()
    import mathutils
    bmesh.ops.create_cone(bm, cap_ends=True, segments=48, radius1=r, radius2=r * 0.05, depth=r * 1.4,
                          matrix=mathutils.Matrix.Translation((0, 0, -r * 0.7)) @ mathutils.Matrix.Rotation(math.pi, 4, "X"))
    o = W.bm_obj(f"isle{k}", bm, rock)
    o.location = (x, y, z)
    bm = bmesh.new()
    bmesh.ops.create_circle(bm, cap_ends=True, segments=48, radius=r)
    o = W.bm_obj(f"isletop{k}", bm, gm)
    o.location = (x, y, z + 0.1)
    W.instancer(f"isletrees{k}", [(x + rr.uniform(-r, r) * 0.7, y + rr.uniform(-r, r) * 0.7, z) for _ in range(25)], trees,
                [rr.choice([0, 1, 2, 5]) for _ in range(25)], [rr.uniform(0.6, 1.0) for _ in range(25)], [rr.uniform(0, 6) for _ in range(25)])

# soft fill so faces read well against the sunset
for nm_, pos, en, col in (("key", (-4, -9, 6), 120, (1.0, 0.85, 0.7)), ("fill", (6, -8, 3), 60, (0.7, 0.85, 1.0))):
    ld = bpy.data.lights.new(nm_, "AREA")
    ld.energy, ld.size, ld.color = en, 6.0, col
    lo = W.link(bpy.data.objects.new(nm_, ld))
    lo.location = pos
    lo.rotation_euler = (Vector((0, 0, 1.2)) - Vector(pos)).to_track_quat("-Z", "Y").to_euler()

# the cast: two rows of eight, back row floating a little higher
cam = W.cam_obj(Vector((0, -13.4, 2.1)), Vector((0, 0, 1.6)), lens=45)
cam.data.dof.use_dof = True
cam.data.dof.focus_distance = 13.4
cam.data.dof.aperture_fstop = 4.0
labels = []
for i, (agent, kind, element) in enumerate(E.AGENT_SPIRITS):
    row, col = divmod(i, 8)
    x = (col - 3.5) * 1.16
    y = 0.6 if row == 0 else -0.9
    z = 2.05 if row == 0 else 0.05
    if row == 1:
        x += 0.0
    root = E.elem(kind, t + i * 0.37, name=f"sp_{kind}")
    root.location = (x, y, z)
    root.rotation_euler.z = math.atan2(cam.location.x - x, -(cam.location.y - y)) * 0.6
    s = 1.05 if kind not in ("team",) else 1.0
    root.scale = (s, s, s)
    bpy.context.view_layer.update()
    foot = world_to_camera_view(sc, cam, Vector((x, y, z - 0.02)))
    labels.append(dict(agent=agent, element=element, x=foot.x, y=1 - foot.y))

sc.render.filepath = str(out / "cast.png")
bpy.ops.render.render(write_still=True)
(out / "cast.json").write_text(json.dumps(labels, indent=1))
