"""Test stage: all 19 spirits in a line-up under the daytime sky."""
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import bpy
from mathutils import Vector
import spirit_world as W
import spirits3d as S

argv = sys.argv[sys.argv.index("--") + 1:]
out = Path(argv[0])
t = float(argv[1]) if len(argv) > 1 else 0.3
only = argv[2].split(",") if len(argv) > 2 else None
out.mkdir(parents=True, exist_ok=True)
sc = W.setup(50, 32)
W.HAZE = False
W.sky_world(sc)
g = W.grid("ground", -60, 60, -40, 80, 60, 60, W.pbr("g", (0.12, 0.3, 0.05), 0.9))
for o in bpy.data.objects:
    if o.name == "ground":
        for v in o.data.vertices:
            v.co.z = 0
kinds = only or list(S.KINDS)
sc.render.resolution_x, sc.render.resolution_y, sc.render.resolution_percentage = 640, 480, 100
cam = W.cam_obj(Vector((0, -9, 3)), Vector((0, 0, 1.5)), lens=35)
for i, k in enumerate(kinds):
    for o in [o for o in bpy.data.objects if o.get("kind")]:
        bpy.data.objects.remove(o)
    ob = S.spirit(k, (0.45, 0.88, 1.0), t, name=f"sp{i}")
    fam = S.KINDS[k][0]
    ob.location = (0, 0, 1.6 if fam != "quad" else 0.0)
    ob.rotation_euler.z = math.radians(-115)
    sz = {"whale": 0.62, "dragon": 0.55, "dolphin": 0.9, "koi": 1.0}.get(k, 1.0)
    ob.scale = (sz, sz, sz)
    sc.render.filepath = str(out / "sp" / f"{i:02d}_{k}.png")
    bpy.ops.render.render(write_still=True)
