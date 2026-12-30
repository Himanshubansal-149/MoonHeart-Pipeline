"""Close portraits of every element spirit (design check). Writes tiles/<nn>_<kind>.png
blender -b --factory-startup --python spirit_tiles.py -- <out_dir> [kinds,comma] [--size N]
"""
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import bmesh
import bpy
from mathutils import Vector

import spirit_world as W
import detail3d as D
import elements3d as E

argv = sys.argv[sys.argv.index("--") + 1:]
size = 520
if "--size" in argv:
    i = argv.index("--size")
    size = int(argv[i + 1])
    argv = argv[:i] + argv[i + 2:]
out = Path(argv[0]) / "tiles"
only = argv[1].split(",") if len(argv) > 1 else None
out.mkdir(parents=True, exist_ok=True)
W.SUN_EL, W.SUN_ROT = math.radians(14), math.radians(205)
W.SUN_DISC = False
W.SKY_STR = 0.34
W.CLOUD_COL = (1.7, 1.15, 0.85)
W.HAZE = False
sc = W.setup(100, 48)
sc.render.resolution_x = sc.render.resolution_y = size
W.sky_world(sc)
sc.view_settings.exposure = -0.6
sun = bpy.data.objects["sun"]
sun.data.energy = 3.0
sun.data.color = (1.0, 0.8, 0.6)
bm = bmesh.new()
bmesh.ops.create_circle(bm, cap_ends=True, segments=64, radius=8)
W.bm_obj("ground", bm, D.ground_mat())
for nm_, pos, en, col in (("key", (-2, -3, 3), 60, (1.0, 0.88, 0.75)), ("fill", (2.5, -2, 1.5), 30, (0.7, 0.85, 1.0))):
    ld = bpy.data.lights.new(nm_, "AREA")
    ld.energy, ld.size, ld.color = en, 3.0, col
    lo = W.link(bpy.data.objects.new(nm_, ld))
    lo.location = pos
    lo.rotation_euler = (Vector((0, 0, 0.6)) - Vector(pos)).to_track_quat("-Z", "Y").to_euler()
cam = W.cam_obj(Vector((0.0, -3.1, 0.85)), Vector((0, 0, 0.6)), lens=50)
for i, (agent, kind, element) in enumerate(E.AGENT_SPIRITS):
    if only and kind not in only:
        continue
    for o in [o for o in bpy.data.objects if o.get("kind")]:
        bpy.data.objects.remove(o)
    r = E.elem(kind, 0.6, name=f"t_{kind}")
    r.location = (0, 0, 0.05)
    r.rotation_euler.z = math.radians(-12)
    sc.render.filepath = str(out / f"{i:02d}_{kind}.png")
    bpy.ops.render.render(write_still=True)
