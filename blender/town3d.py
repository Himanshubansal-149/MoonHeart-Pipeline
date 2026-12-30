"""Scene 7 of the long video: "The town wakes up" (MoonSpirit Garden, same golden look as sky_garden.py).

A floating town island above the cloud sea: a paved main street with shops (flower shop, café, post office,
market stalls), a square with a fountain and a clock tower, a library, a park with trimmed hedges, a garden,
woods with lanterns and a campfire, a windmill hill, a farm with a stream and a half-built stone bridge, a
lagoon dock with boats, and a crystal city behind. All 16 AI agents team bots live here, each doing its thing.

blender -b --factory-startup --python town3d.py -- <out_dir> --shot NAME [--pct N] [--samples N] [--t T]
Writes <out_dir>/raw_7_<shot>.png and <out_dir>/raw_7_<shot>.json (name labels: pixel position of each bot).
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
from mathutils import Matrix, Vector, noise

import spirit_world as W
import spirits3d as S
import bots3d as B
import detail3d as D
import anim_core as AC

AC.install(B)

argv = sys.argv[sys.argv.index("--") + 1:]
opts = {"--shot": "wide", "--pct": "50", "--samples": "32", "--t": "1.0", "--frames": "0", "--push": "0.06", "--drift": "0.5", "--lift": "0.0", "--look": "golden", "--f0": "0", "--f1": "0"}
for k in list(opts):
    if k in argv:
        i = argv.index(k)
        opts[k] = argv[i + 1]
        argv = argv[:i] + argv[i + 2:]
out = Path(argv[0])
out.mkdir(parents=True, exist_ok=True)
SHOT = opts["--shot"]
T = float(opts["--t"])
rr = random.Random(31)

W.SUN_EL, W.SUN_ROT = math.radians(3.5 if SHOT == "sunrise" else 7.5), math.radians(-38)
W.SUN_DISC = True
W.SKY_STR = 0.34
W.CLOUD_COL = (1.7, 1.15, 0.85)
W.HAZE_COL = (1.0, 0.78, 0.55)
W.HAZE_DENS = 0.00045 if opts["--shot"] in ("wide", "a23", "a24", "a31") else 0.0011
LOOK = opts["--look"]
if LOOK == "vivid":                      # clearer, richer golden morning
    W.SUN_EL = math.radians(5.0 if SHOT == "sunrise" else 10.0)
    W.SKY_STR = 0.5
    W.CLOUD_COL = (1.55, 1.3, 1.1)
    W.HAZE_COL = (0.95, 0.85, 0.75)
    W.HAZE_DENS *= 0.5
sc = W.setup(int(opts["--pct"]), int(opts["--samples"]))
sc.eevee.use_bokeh_jittered = False
W.sky_world(sc)
haze = bpy.data.objects["haze"]
haze.scale = (5000, 5000, 600)
haze.location = (0, 1500, 250)
sun = bpy.data.objects["sun"]
sun.data.energy = 5.0
sun.data.color = (1.0, 0.7, 0.42)
if LOOK == "vivid":
    sun.data.energy = 4.6
    sun.data.color = (1.0, 0.84, 0.64)

W.tree_sources()                         # leaf materials used by the flower kit
tree_coll, _hd_leaves = D.hd_trees()

# ------------------------------------------------------------------ materials
def M(name, col, rough=0.5, coat=0.3, metal=0.0, emit=None, es=0.0):
    return W.pbr(name, col, rough, metal=metal, coat=coat, emit=emit, emit_str=es)


WALLS = [M("w_cream", (0.95, 0.88, 0.74), 0.6), M("w_peach", (0.98, 0.7, 0.56), 0.6), M("w_mint", (0.64, 0.87, 0.74), 0.6),
         M("w_sky", (0.62, 0.78, 0.95), 0.6), M("w_lav", (0.78, 0.69, 0.93), 0.6), M("w_butter", (0.98, 0.88, 0.58), 0.6)]
def tile_mat(name, col):
    m, nt, o = W.new_mat(name)
    p = nt.nodes.new("ShaderNodeBsdfPrincipled")
    p.inputs["Roughness"].default_value = 0.45
    p.inputs["Coat Weight"].default_value = 0.4
    geo = nt.nodes.new("ShaderNodeNewGeometry")
    br = nt.nodes.new("ShaderNodeTexBrick")
    br.inputs["Color1"].default_value = (*col, 1)
    br.inputs["Color2"].default_value = (*(c * 0.8 for c in col), 1)
    br.inputs["Mortar"].default_value = (*(c * 0.45 for c in col), 1)
    br.inputs["Scale"].default_value = 3.0
    br.inputs["Mortar Size"].default_value = 0.02
    br.inputs["Row Height"].default_value = 0.18
    br.inputs["Brick Width"].default_value = 0.3
    nt.links.new(geo.outputs["Position"], br.inputs["Vector"])
    nt.links.new(br.outputs["Color"], p.inputs["Base Color"])
    bp = nt.nodes.new("ShaderNodeBump")
    bp.inputs["Strength"].default_value = 0.4
    nt.links.new(br.outputs["Fac"], bp.inputs["Height"])
    nt.links.new(bp.outputs[0], p.inputs["Normal"])
    nt.links.new(p.outputs[0], o.inputs[0])
    return m


def plaster_mat(name, col):
    m, nt, o = W.new_mat(name)
    p = nt.nodes.new("ShaderNodeBsdfPrincipled")
    p.inputs["Roughness"].default_value = 0.7
    p.inputs["Subsurface Weight"].default_value = 0.05
    geo = nt.nodes.new("ShaderNodeNewGeometry")
    nz = nt.nodes.new("ShaderNodeTexNoise")
    nz.inputs["Scale"].default_value = 3.0
    nz.inputs["Detail"].default_value = 8
    nt.links.new(geo.outputs["Position"], nz.inputs["Vector"])
    mx = nt.nodes.new("ShaderNodeMix")
    mx.data_type = "RGBA"
    mx.inputs["A"].default_value = (*col, 1)
    mx.inputs["B"].default_value = (*(c * 0.86 for c in col), 1)
    nt.links.new(nz.outputs["Fac"], mx.inputs["Factor"])
    nt.links.new(mx.outputs["Result"], p.inputs["Base Color"])
    bp = nt.nodes.new("ShaderNodeBump")
    bp.inputs["Strength"].default_value = 0.08
    nt.links.new(nz.outputs["Fac"], bp.inputs["Height"])
    nt.links.new(bp.outputs[0], p.inputs["Normal"])
    nt.links.new(p.outputs[0], o.inputs[0])
    return m


WALLS = [plaster_mat(m.name + "_p", tuple(m.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value[:3])) for m in WALLS]
ROOFS = [tile_mat("r_terra", (0.7, 0.24, 0.13)), tile_mat("r_teal", (0.1, 0.42, 0.48)),
         tile_mat("r_plum", (0.42, 0.18, 0.38)), tile_mat("r_slate", (0.24, 0.3, 0.52))]
wood = M("wood", (0.36, 0.21, 0.1), 0.7, 0.1)
white = M("trim", (0.95, 0.94, 0.92), 0.35, 0.4)
dark = M("ironwork", (0.08, 0.08, 0.1), 0.35, 0.2, metal=0.8)
gold = M("gold", (1.0, 0.72, 0.25), 0.2, 0.6, metal=1.0)
win = M("window", (0.3, 0.2, 0.1), 0.15, 0.6, emit=(1.0, 0.72, 0.38), es=3.2)
win_dim = M("window_dim", (0.25, 0.35, 0.45), 0.08, 0.8, emit=(0.5, 0.65, 0.8), es=0.25)
lampglow = W.emit_mat("lampglow", (1.0, 0.8, 0.5), 14.0)
stone = D.rock_mat("stone_light", base=(0.74, 0.68, 0.6))
rock = D.rock_mat()
grass = D.ground_mat()
chrome = W.pbr("chrome", (0.86, 0.9, 0.95), 0.07, metal=1.0)
glassm = W.crystal_mat()
kraft = M("kraft", (0.72, 0.52, 0.32), 0.8, 0.0)
ribbon = M("ribbon", (0.95, 0.15, 0.3), 0.3, 0.4)
fruit = [M("apple", (0.85, 0.06, 0.06), 0.3, 0.6), M("orange", (1.0, 0.45, 0.02), 0.4, 0.4), M("pear", (0.55, 0.8, 0.12), 0.4, 0.4),
         M("grape", (0.4, 0.1, 0.5), 0.3, 0.5)]
cloth = M("cloth", (0.95, 0.93, 0.88), 0.8, 0.0)
leafm = bpy.data.materials["leaf1"]


def new_mat(name):
    return W.new_mat(name)


def paving_mat():
    m, nt, o = W.new_mat("paving")
    p = nt.nodes.new("ShaderNodeBsdfPrincipled")
    p.inputs["Roughness"].default_value = 0.75
    geo = nt.nodes.new("ShaderNodeNewGeometry")
    br = nt.nodes.new("ShaderNodeTexBrick")
    br.inputs["Color1"].default_value = (0.8, 0.71, 0.6, 1)
    br.inputs["Color2"].default_value = (0.68, 0.58, 0.5, 1)
    br.inputs["Mortar"].default_value = (0.5, 0.45, 0.4, 1)
    br.inputs["Scale"].default_value = 1.6
    br.inputs["Mortar Size"].default_value = 0.012
    nt.links.new(geo.outputs["Position"], br.inputs["Vector"])
    nt.links.new(br.outputs["Color"], p.inputs["Base Color"])
    bp = nt.nodes.new("ShaderNodeBump")
    bp.inputs["Strength"].default_value = 0.25
    nt.links.new(br.outputs["Fac"], bp.inputs["Height"])
    nt.links.new(bp.outputs[0], p.inputs["Normal"])
    nt.links.new(p.outputs[0], o.inputs[0])
    return m


def stripe_mat(name, col):
    m, nt, o = W.new_mat(name)
    p = nt.nodes.new("ShaderNodeBsdfPrincipled")
    p.inputs["Roughness"].default_value = 0.6
    p.inputs["Sheen Weight"].default_value = 0.5
    tc = nt.nodes.new("ShaderNodeTexCoord")
    wv = nt.nodes.new("ShaderNodeTexWave")
    wv.wave_type = "BANDS"
    wv.bands_direction = "X"
    wv.inputs["Scale"].default_value = 2.2
    nt.links.new(tc.outputs["Object"], wv.inputs["Vector"])
    mx = nt.nodes.new("ShaderNodeMix")
    mx.data_type = "RGBA"
    mx.inputs["A"].default_value = (*col, 1)
    mx.inputs["B"].default_value = (0.97, 0.95, 0.9, 1)
    st = W.math_n(nt, "GREATER_THAN", wv.outputs["Fac"], 0.5)
    nt.links.new(st, mx.inputs["Factor"])
    nt.links.new(mx.outputs["Result"], p.inputs["Base Color"])
    nt.links.new(p.outputs[0], o.inputs[0])
    return m


paving = paving_mat()
AWN = {k: stripe_mat("awn_" + k, c) for k, c in
       (("pink", (0.95, 0.35, 0.6)), ("purple", (0.5, 0.3, 0.85)), ("teal", (0.1, 0.6, 0.55)), ("blue", (0.25, 0.4, 0.9)), ("red", (0.9, 0.2, 0.2)))}


def water_mat():
    m, nt, o = W.new_mat("lagoon")
    p = nt.nodes.new("ShaderNodeBsdfPrincipled")
    p.inputs["Base Color"].default_value = (0.0, 0.42, 0.5, 1)
    p.inputs["Roughness"].default_value = 0.03
    p.inputs["Emission Color"].default_value = (0.0, 0.55, 0.6, 1)
    p.inputs["Emission Strength"].default_value = 0.25
    geo = nt.nodes.new("ShaderNodeNewGeometry")
    nz = nt.nodes.new("ShaderNodeTexNoise")
    nz.inputs["Scale"].default_value = 0.6
    nz.inputs["Detail"].default_value = 5
    nt.links.new(geo.outputs["Position"], nz.inputs["Vector"])
    b = nt.nodes.new("ShaderNodeBump")
    b.inputs["Strength"].default_value = 0.05
    nt.links.new(nz.outputs["Fac"], b.inputs["Height"])
    nt.links.new(b.outputs[0], p.inputs["Normal"])
    nt.links.new(p.outputs[0], o.inputs[0])
    return m


water = water_mat()


def cloud_mat():
    m, nt, o = W.new_mat("cloudsea")
    p = nt.nodes.new("ShaderNodeBsdfPrincipled")
    p.inputs["Base Color"].default_value = (1.0, 0.93, 0.88, 1)
    p.inputs["Roughness"].default_value = 1.0
    p.inputs["Specular IOR Level"].default_value = 0.0
    p.inputs["Sheen Weight"].default_value = 1.0
    p.inputs["Emission Color"].default_value = (1.0, 0.72, 0.5, 1)
    p.inputs["Emission Strength"].default_value = 0.35
    nt.links.new(p.outputs[0], o.inputs[0])
    return m


def img_mat(key, path, strength=1.0, alpha=False, lit=False):
    m = bpy.data.materials.new("img_" + key)
    m.use_nodes = True
    nt = m.node_tree
    for nd in list(nt.nodes):
        nt.nodes.remove(nd)
    o = nt.nodes.new("ShaderNodeOutputMaterial")
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = bpy.data.images.load(path)
    if lit:                                     # painted sign: lit by the sun, slight glow
        sh = nt.nodes.new("ShaderNodeBsdfPrincipled")
        sh.inputs["Roughness"].default_value = 0.6
        nt.links.new(tex.outputs["Color"], sh.inputs["Base Color"])
        nt.links.new(tex.outputs["Color"], sh.inputs["Emission Color"])
        sh.inputs["Emission Strength"].default_value = strength
    else:
        sh = nt.nodes.new("ShaderNodeEmission")
        sh.inputs["Strength"].default_value = strength
        nt.links.new(tex.outputs["Color"], sh.inputs["Color"])
    if alpha:
        m.surface_render_method = "BLENDED"
        tr = nt.nodes.new("ShaderNodeBsdfTransparent")
        mx = nt.nodes.new("ShaderNodeMixShader")
        nt.links.new(tex.outputs["Alpha"], mx.inputs["Fac"])
        nt.links.new(tr.outputs[0], mx.inputs[1])
        nt.links.new(sh.outputs[0], mx.inputs[2])
        nt.links.new(mx.outputs[0], o.inputs[0])
    else:
        nt.links.new(sh.outputs[0], o.inputs[0])
    return m, tex.image


ASSET = "D:/ytp-media/work/longvid/scene_assets/"


def plane_img(name, path, Mw, w, h, strength=0.4, alpha=False, lit=True):
    """Image plane facing local -Y, placed by the world matrix Mw."""
    m, im = img_mat(name, ASSET + path, strength, alpha, lit)
    me = bpy.data.meshes.new(name)
    me.from_pydata([(-w / 2, 0, -h / 2), (w / 2, 0, -h / 2), (w / 2, 0, h / 2), (-w / 2, 0, h / 2)], [], [(0, 1, 2, 3)])
    uv = me.uv_layers.new()
    for li, c in zip(me.loops, [(0, 0), (1, 0), (1, 1), (0, 1)]):
        uv.data[li.index].uv = c
    me.materials.append(m)
    o = W.link(bpy.data.objects.new(name, me))
    o.matrix_world = Mw
    return o


# ------------------------------------------------------------------ kit: static geometry merged per material
KIT = {}
I4 = Matrix.Identity(4)


def Tm(v):
    return Matrix.Translation(Vector(v))


def Rz(a):
    return Matrix.Rotation(a, 4, "Z")


def Rx(a):
    return Matrix.Rotation(a, 4, "X")


def Sd(s):
    return Matrix.Diagonal((s[0], s[1], s[2], 1.0))


def kit(mat, smooth=False):
    k = (mat.name, smooth)
    if k not in KIT:
        KIT[k] = (mat, smooth, bmesh.new())
    return KIT[k][2]


def cube(mat, c, s, Mw=I4, rz=0.0, smooth=False):
    bmesh.ops.create_cube(kit(mat, smooth), size=1.0, matrix=Mw @ Tm(c) @ Rz(rz) @ Sd(s))


def cyl(mat, c, r1, r2, h, Mw=I4, seg=24, smooth=True, caps=True):
    bmesh.ops.create_cone(kit(mat, smooth), cap_ends=caps, segments=seg, radius1=r1, radius2=r2, depth=h,
                          matrix=Mw @ Tm((c[0], c[1], c[2] + h / 2)))


def sph(mat, c, r, s=(1, 1, 1), Mw=I4, seg=16):
    bmesh.ops.create_uvsphere(kit(mat, True), u_segments=seg, v_segments=max(6, seg // 2), radius=r,
                              matrix=Mw @ Tm(c) @ Sd(s))


def quad_faces(mat, Mw, pts_faces, smooth=False):
    bm = kit(mat, smooth)
    for face in pts_faces:
        vs = [bm.verts.new(Mw @ Vector(p)) for p in face]
        bm.faces.new(vs)


def flush_kit():
    for (nm, sm), (mat, smooth, bm) in KIT.items():
        o = W.bm_obj("kit_" + nm + ("_s" if sm else ""), bm, mat, smooth=smooth)
    KIT.clear()


# ------------------------------------------------------------------ ground
def hgt(x, y):
    d = math.hypot(x, y)
    h = 0.0
    h += 11.0 * math.exp(-((x + 80) ** 2 + (y - 78) ** 2) / (2 * 20 ** 2))                 # windmill hill
    h += 2.4 * (noise.fractal(Vector((x / 60, y / 60, 0.4)), 1.0, 2.0, 3)) * W.ss(60, 110, d)
    h -= 2.2 * math.exp(-((x - 82) ** 2 + (y - 30) ** 2) / (2 * 15 ** 2))                  # lagoon basin
    if 0 < y < 90:
        sx = -40 + 3 * math.sin(y / 12)
        h -= 1.1 * math.exp(-((x - sx) ** 2) / (2 * 2.2 ** 2)) * W.ss(0, 8, y) * W.ss(90, 80, y)  # stream bed
    return h


ISLE_C, ISLE_R = Vector((0.0, 30.0)), 185.0


def ground():
    verts, faces, idx = [], [], {}
    step = 1.6
    n0, n1 = -120, 125
    for j in range(n0, n1 + 1):
        for i in range(n0, n1 + 1):
            x, y = i * step, ISLE_C.y + j * step
            r = math.hypot(x, y - ISLE_C.y)
            if r > ISLE_R + 4:
                continue
            idx[(i, j)] = len(verts)
            z = hgt(x, y) - 3.0 * W.ss(ISLE_R - 10, ISLE_R + 4, r)
            verts.append((x, y, z))
    for (i, j), a in idx.items():
        b, c, d = idx.get((i + 1, j)), idx.get((i + 1, j + 1)), idx.get((i, j + 1))
        if b is not None and c is not None and d is not None:
            faces.append((a, b, c, d))
    W.mesh_obj("ground", verts, faces, grass)
    # rocky underside so the island floats
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=96, radius1=ISLE_R + 2, radius2=8, depth=120,
                          matrix=Tm((ISLE_C.x, ISLE_C.y, -63)) @ Matrix.Rotation(math.pi, 4, "X"))
    bmesh.ops.subdivide_edges(bm, edges=bm.edges[:], cuts=4, use_grid_fill=True)
    for v in bm.verts:
        if v.co.z < -4:
            k = 1 + 0.25 * noise.noise(v.co / 40) + 0.08 * noise.noise(v.co / 9)
            v.co.x = ISLE_C.x + (v.co.x - ISLE_C.x) * k
            v.co.y = ISLE_C.y + (v.co.y - ISLE_C.y) * k
    W.bm_obj("isle_rock", bm, rock)
    # cloud sea far below
    verts, faces = [], []
    n = 200
    for j in range(n + 1):
        for i in range(n + 1):
            x = -3000 + 6000 * i / n
            y = -900 + 4500 * j / n
            h = 0.0
            for oc, amp in ((180, 28), (70, 12), (25, 4)):
                h += amp * max(0.0, noise.noise(Vector((x / oc, y / oc, 1.3))) + 0.25)
            verts.append((x, y, -95 + h))
    for j in range(n):
        for i in range(n):
            a = j * (n + 1) + i
            faces.append((a, a + 1, a + n + 2, a + n + 1))
    W.mesh_obj("cloudsea", verts, faces, cloud_mat())


def pave_rect(x0, x1, y0, y1, z=0.03):
    W.mesh_obj(f"pave_{x0:.0f}_{y0:.0f}", [(x0, y0, z), (x1, y0, z), (x1, y1, z), (x0, y1, z)], [(0, 1, 2, 3)], paving, smooth=False)


def pave_disc(c, r, z=0.035, seg=64):
    vs = [(c[0], c[1], z)] + [(c[0] + math.cos(a) * r, c[1] + math.sin(a) * r, z) for a in [k / seg * 2 * math.pi for k in range(seg)]]
    fs = [(0, 1 + k, 1 + (k + 1) % seg) for k in range(seg)]
    W.mesh_obj(f"paved_{c[0]:.0f}_{c[1]:.0f}", vs, fs, paving, smooth=False)


# ------------------------------------------------------------------ buildings
def face_yaw(frm, to):
    d = Vector((to[0] - frm[0], to[1] - frm[1]))
    return math.atan2(d.y, d.x) + math.pi / 2


def house(c, yaw, w=5.0, d=4.6, h=3.6, wall=None, roof=None, flat=False, shop=None, sign=None, awning=None, lit=True, chimney=True):
    """Cute cottage; front faces local -Y. Returns its world matrix."""
    wall = wall or rr.choice(WALLS)
    roof = roof or rr.choice(ROOFS)
    z0 = hgt(c[0], c[1])
    Mw = Tm((c[0], c[1], z0)) @ Rz(yaw)
    cube(stone, (0, 0, 0.18), (w + 0.25, d + 0.25, 0.36), Mw)
    cube(wall, (0, 0, h / 2 + 0.2), (w, d, h), Mw)
    top = h + 0.2
    if flat:
        cube(white, (0, 0, top + 0.1), (w + 0.3, d + 0.3, 0.2), Mw)
        for (x, y, sx, sy) in ((0, -d / 2, w + 0.3, 0.15), (0, d / 2, w + 0.3, 0.15), (-w / 2, 0, 0.15, d + 0.3), (w / 2, 0, 0.15, d + 0.3)):
            cube(white, (x, y, top + 0.55), (sx, sy, 0.7), Mw)
    else:
        rh = 0.55 * d
        o = 0.35
        X, Y = w / 2 + o, d / 2 + o
        quad_faces(roof, Mw, [[(-X, -Y, top - 0.1), (X, -Y, top - 0.1), (X, 0, top + rh), (-X, 0, top + rh)],
                              [(-X, 0, top + rh), (X, 0, top + rh), (X, Y, top - 0.1), (-X, Y, top - 0.1)],
                              [(-X, -Y, top - 0.1), (-X, 0, top + rh), (-X, -Y, top - 0.22)],
                              [(X, -Y, top - 0.1), (X, -Y, top - 0.22), (X, 0, top + rh)]])
        quad_faces(roof, Mw, [[(-X, -Y, top - 0.22), (X, -Y, top - 0.22), (X, -Y, top - 0.1), (-X, -Y, top - 0.1)]])
        for sx in (-1, 1):
            quad_faces(wall, Mw, [[(sx * w / 2, -d / 2, top), (sx * w / 2, d / 2, top), (sx * w / 2, 0, top + rh - 0.05)]])
        if chimney:
            cube(stone, (w * 0.28, d * 0.18, top + rh * 0.75), (0.55, 0.55, rh * 1.1), Mw)
    wm = win if lit else win_dim
    door_x = -w * 0.22 if shop else 0.0
    cube(wood, (door_x, -d / 2 - 0.03, 0.2 + 1.05), (1.0, 0.1, 2.1), Mw)
    cube(white, (door_x, -d / 2 - 0.02, 0.2 + 2.18), (1.25, 0.12, 0.16), Mw)
    sph(gold, (door_x + 0.35, -d / 2 - 0.1, 1.25), 0.05, Mw=Mw, seg=8)
    if shop:                                     # big shop window
        cube(wm, (w * 0.18, -d / 2 - 0.02, 1.4), (w * 0.42, 0.08, 1.5), Mw)
        cube(white, (w * 0.18, -d / 2 - 0.05, 0.6), (w * 0.48, 0.2, 0.12), Mw)
    else:
        for x in (-w * 0.3, w * 0.3):
            cube(wm, (x, -d / 2 - 0.02, 1.55), (0.8, 0.08, 0.95), Mw)
            cube(white, (x, -d / 2 - 0.07, 1.02), (0.95, 0.18, 0.08), Mw)
            cube(white, (x, -d / 2 - 0.05, 1.55), (0.06, 0.06, 0.95), Mw)
            if rr.random() < 0.6:                # window flower box
                cube(wood, (x, -d / 2 - 0.2, 0.92), (0.9, 0.25, 0.18), Mw)
                for k in range(5):
                    sph(rr.choice(fruit[:2] + [ribbon]), (x - 0.36 + k * 0.18, -d / 2 - 0.2, 1.06), 0.07, Mw=Mw, seg=8)
    if h > 4.5:                                   # upper floor windows
        for x in (-w * 0.3, 0.0, w * 0.3):
            cube(wm, (x, -d / 2 - 0.02, h - 0.9), (0.7, 0.08, 0.8), Mw)
    for sx in (-1, 1):                            # side windows
        cube(wm, (sx * (w / 2 + 0.02), 0, 1.6), (0.08, 0.8, 0.9), Mw)
    if awning:
        bm = kit(AWN[awning])
        bmesh.ops.create_cube(bm, size=1.0, matrix=Mw @ Tm((w * 0.05, -d / 2 - 0.62, 2.75)) @ Rx(0.38) @ Sd((w * 0.9, 1.35, 0.06)))
    if sign:
        plane_img("sign_" + sign, f"sign_{sign}.png", Mw @ Tm((0, -d / 2 - 0.08, top - 0.45 if flat else 3.25)), min(3.0, w * 0.6), min(3.0, w * 0.6) * 260 / 900)
    return Mw


def lamp(x, y, light=True):
    z = hgt(x, y)
    cyl(dark, (x, y, z), 0.09, 0.06, 3.0, seg=12)
    cyl(dark, (x, y, z), 0.2, 0.16, 0.3, seg=12)
    sph(lampglow, (x, y, z + 3.2), 0.2, s=(1, 1, 1.25), seg=16)
    cyl(dark, (x, y, z + 3.42), 0.27, 0.05, 0.25, seg=12)
    if light:
        ld = bpy.data.lights.new(f"lamp_{x:.0f}_{y:.0f}", "POINT")
        ld.energy, ld.color, ld.shadow_soft_size = 25, (1.0, 0.75, 0.45), 0.2
        W.link(bpy.data.objects.new(ld.name, ld)).location = (x, y, z + 3.1)


def clock_tower(c):
    x, y = c
    z = 0.0
    cube(stone, (x, y, 7.0), (4.6, 4.6, 14.0))
    cube(white, (x, y, 14.1), (5.0, 5.0, 0.3))
    for sx in (-1, 1):
        for sy in (-1, 1):
            cube(stone, (x + sx * 2.0, y + sy * 2.0, 15.6), (0.6, 0.6, 2.9))
    cube(white, (x, y, 17.15), (5.0, 5.0, 0.3))
    bm = kit(ROOFS[1])
    bmesh.ops.create_cone(bm, cap_ends=True, segments=4, radius1=3.6, radius2=0.0, depth=4.2,
                          matrix=Tm((x, y, 17.3 + 2.1)) @ Rz(math.pi / 4))
    cyl(gold, (x, y, 21.4), 0.08, 0.02, 1.6, seg=8)
    sph(gold, (x, y, 21.5), 0.22)
    for k in range(4):                           # clock faces
        a = k * math.pi / 2
        Mw = Tm((x, y, 11.3)) @ Rz(a) @ Tm((0, -2.33, 0))
        plane_img(f"clock{k}", "clock.png", Mw, 2.6, 2.6, strength=0.25)
        cube(gold, (0, 0.02, 0), (2.9, 0.05, 2.9), Mw)
    for zz in (4.0, 8.0):                         # small tower windows
        for k in range(4):
            Mw = Tm((x, y, zz)) @ Rz(k * math.pi / 2)
            cube(win, (0, -2.31, 0), (0.6, 0.06, 1.0), Mw)
    # the bell (separate object so it can swing)
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=False, segments=32, radius1=0.95, radius2=0.45, depth=1.3, matrix=Tm((0, 0, -0.65)))
    bmesh.ops.create_uvsphere(bm, u_segments=16, v_segments=8, radius=0.47, matrix=Tm((0, 0, 0.0)))
    bmesh.ops.create_uvsphere(bm, u_segments=10, v_segments=6, radius=0.16, matrix=Tm((0, 0, -1.25)))
    bell = W.bm_obj("bell", bm, gold)
    bell.location = (x, y, 16.85)
    return bell


def fountain(c):
    x, y = c
    cyl(stone, (x, y, 0), 3.0, 3.0, 0.6, seg=48)
    cyl(water, (x, y, 0), 2.75, 2.75, 0.62, seg=48)
    cyl(stone, (x, y, 0), 0.4, 0.3, 2.0, seg=24)
    cyl(stone, (x, y, 2.0), 1.2, 1.4, 0.3, seg=32)
    cyl(water, (x, y, 2.05), 1.1, 1.1, 0.27, seg=32)
    sph(stone, (x, y, 2.6), 0.3)


def stall(c, yaw, awn="red"):
    Mw = Tm((c[0], c[1], hgt(*c))) @ Rz(yaw)
    cube(wood, (0, 0, 0.85), (2.4, 1.1, 0.1), Mw)
    cube(wood, (0, 0, 0.42), (2.3, 1.0, 0.8), Mw)
    for sx in (-1, 1):
        for sy in (-1, 1):
            cube(wood, (sx * 1.1, sy * 0.48, 1.3), (0.08, 0.08, 2.6), Mw)
    bm = kit(AWN[awn])
    bmesh.ops.create_cube(bm, size=1.0, matrix=Mw @ Tm((0, -0.1, 2.65)) @ Rx(0.25) @ Sd((2.7, 1.6, 0.06)))
    for k in range(3):                            # crates of fruit
        cx = -0.75 + k * 0.75
        cube(kraft, (cx, -0.2, 1.0), (0.66, 0.5, 0.22), Mw)
        fm = fruit[(k + int(c[1])) % 4]
        for q in range(14):
            sph(fm, (cx - 0.24 + (q % 5) * 0.12, -0.36 + (q // 5) * 0.14, 1.15 + 0.03 * (q % 2)), 0.065, Mw=Mw, seg=10)
    return Mw


def cafe_table(c, umbrella="purple"):
    x, y = c
    cyl(white, (x, y, 0), 0.06, 0.06, 0.75, seg=12)
    cyl(white, (x, y, 0.75), 0.48, 0.48, 0.04, seg=32)
    for a in (0.6, 0.6 + math.pi):
        cube(white, (x + math.cos(a) * 0.8, y + math.sin(a) * 0.8, 0.45), (0.42, 0.42, 0.06))
        cube(white, (x + math.cos(a) * 1.0, y + math.sin(a) * 1.0, 0.75), (0.08, 0.42, 0.6), rz=a)
    cyl(dark, (x, y, 0.8), 0.03, 0.03, 1.6, seg=8)
    bm = kit(AWN[umbrella])
    bmesh.ops.create_cone(bm, cap_ends=False, segments=16, radius1=1.4, radius2=0.05, depth=0.5, matrix=Tm((x, y, 2.45)))


def library(c, yaw):
    Mw = Tm((c[0], c[1], 0)) @ Rz(yaw)
    w, d, h = 11.0, 8.0, 6.2
    for k in range(4):                            # steps
        cube(stone, (0, -d / 2 - 1.9 + k * 0.45, 0.12 + k * 0.22), (7.0, 0.5 + 0.0, 0.24 + k * 0.44), Mw)
    cube(WALLS[0], (0, 0, h / 2 + 0.6), (w, d, h), Mw)
    cube(stone, (0, 0, 0.3), (w + 0.4, d + 0.4, 0.6), Mw)
    for k in range(6):
        cyl(white, (-3.75 + k * 1.5, -d / 2 - 0.6, 0.6), 0.28, 0.24, h, Mw=Mw, seg=20)
    cube(white, (0, -d / 2 - 0.3, h + 0.85), (w + 0.4, 1.6, 0.5), Mw)
    quad_faces(white, Mw, [[(-w / 2 - 0.2, -d / 2 - 1.1, h + 1.1), (w / 2 + 0.2, -d / 2 - 1.1, h + 1.1), (0, -d / 2 - 1.1, h + 3.0)]])
    bm = kit(ROOFS[3])
    bmesh.ops.create_cone(bm, cap_ends=True, segments=4, radius1=w * 0.72, radius2=1.0, depth=2.2, matrix=Mw @ Tm((0, 0.4, h + 2.2)) @ Rz(math.pi / 4) @ Sd((1, d / w, 1)))
    cube(wood, (0, -d / 2 - 0.03, 2.0), (1.8, 0.1, 2.8), Mw)
    for x in (-3.0, 3.0):
        cube(win, (x, -d / 2 - 0.02, 3.0), (1.4, 0.08, 2.2), Mw)
    plane_img("sign_library", "sign_library.png", Mw @ Tm((0, -d / 2 - 1.12, h + 1.65)), 3.6, 3.6 * 260 / 900)
    return Mw


def windmill(c):
    x, y = c
    z = hgt(x, y)
    cyl(WALLS[0], (x, y, z - 0.5), 2.6, 1.6, 10.5, seg=32)
    cyl(ROOFS[0], (x, y, z + 10.0), 1.9, 0.1, 2.6, seg=32)
    cube(wood, (x, y - 2.3, z + 1.1), (1.0, 0.4, 2.0))
    for zz in (4.0, 7.0):
        cube(win, (x, y - 2.0 + (zz - 4) * 0.12, z + zz), (0.7, 0.4, 0.9))
    hub = bpy.data.objects.new("mill_hub", None)
    W.link(hub)
    hub.location = (x, y - 2.0, z + 9.0)
    bm = bmesh.new()
    for k in range(4):
        a = k * math.pi / 2
        R = Matrix.Rotation(a, 4, "Y")
        bmesh.ops.create_cube(bm, size=1.0, matrix=R @ Tm((0, 0, 3.6)) @ Sd((0.18, 0.12, 7.0)))
        bmesh.ops.create_cube(bm, size=1.0, matrix=R @ Tm((0.55, 0.04, 4.2)) @ Sd((1.0, 0.04, 5.0)))
    sails = W.bm_obj("mill_sails", bm, cloth, smooth=False)
    sails.parent = hub
    return hub


def stone_blob(bm, c, r, seed):
    W.blob(bm, Vector(c), r, seed, sub=2, rough=0.18)


def bridge_build(c):
    """Half-built stone arch over the stream: stones laid from the left bank to just past the middle."""
    x, y = c
    bm = bmesh.new()
    for i in range(14):
        u = i / 17
        bx = x - 3.2 + 6.4 * u
        bz = hgt(x - 3.2, y) + 0.2 + 1.3 * math.sin(math.pi * u)
        for row in (-0.55, 0.0, 0.55):
            stone_blob(bm, (bx, y + row, bz), 0.32, i * 7 + int(row * 10))
    for k in range(9):                            # a pile of stones on the bank
        stone_blob(bm, (x - 4.6 + rr.uniform(-0.6, 0.6), y - 1.6 + rr.uniform(-0.6, 0.6), hgt(x - 4.6, y - 1.6) + 0.25 + 0.3 * (k // 4)), 0.3, 200 + k)
    W.bm_obj("bridge_stones", bm, stone)


def stream():
    verts, faces = [], []
    n = 90
    for j in range(n + 1):
        y = 4 + 82 * j / n
        sx = -40 + 3 * math.sin(y / 12)
        for o in (-2.3, 2.3):
            verts.append((sx + o, y, hgt(sx, y) + 0.55))
        if j:
            k = 2 * (j - 1)
            faces.append((k, k + 1, k + 3, k + 2))
    W.mesh_obj("stream", verts, faces, water, smooth=False)


def boat(c, yaw, col):
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=24, v_segments=12, radius=1.0)
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if v.co.z > 0.05], context="VERTS")
    for v in bm.verts:
        v.co = Vector((v.co.x * 0.8, v.co.y * 2.0, v.co.z * 0.55))
    o = W.bm_obj(f"boat_{c[0]:.0f}", bm, M("hull_%d" % int(c[1]), col, 0.3, 0.6))
    o.location = (c[0], c[1], -0.15)
    o.rotation_euler.z = yaw
    cube(wood, (c[0], c[1], -0.2), (1.2, 0.18, 0.08), rz=yaw)


def lantern(c, lit, col=(1.0, 0.55, 0.3)):
    x, y, z = c
    if lit:
        m = W.emit_mat("lant_%.2f" % col[1], col, 3.2)
    else:
        m = M("lant_off", (0.85, 0.78, 0.7), 0.7, 0.0)
    sph(m, (x, y, z), 0.24, s=(1, 1, 1.25), seg=16)
    cyl(dark, (x, y, z + 0.27), 0.12, 0.12, 0.06, seg=12)
    cyl(dark, (x, y, z - 0.33), 0.12, 0.12, 0.05, seg=12)
    if lit:
        ld = bpy.data.lights.new(f"lant_{x:.1f}_{y:.1f}", "POINT")
        ld.energy, ld.color, ld.shadow_soft_size = 30, col, 0.15
        W.link(bpy.data.objects.new(ld.name, ld)).location = (x, y, z)


def campfire(c):
    x, y = c
    z = hgt(x, y)
    for k in range(10):
        a = k / 10 * 2 * math.pi
        bm = kit(stone, True)
        W.blob(bm, Vector((x + math.cos(a) * 0.9, y + math.sin(a) * 0.9, z + 0.12)), 0.2, k + 300, sub=1)
    for k in range(4):
        cube(wood, (x, y, z + 0.18), (1.4, 0.16, 0.16), rz=k * math.pi / 4)
    fl = [W.emit_mat("flame_o", (1.0, 0.28, 0.03), 7.0), W.emit_mat("flame_y", (1.0, 0.7, 0.2), 10.0)]
    for k in range(11):
        a = k * 2.3
        r = 0.16 if k else 0.0
        hh = 0.5 + 0.18 * math.sin(k * 1.7)
        tilt = Matrix.Rotation(0.25 * math.sin(k * 2.1), 4, Vector((math.sin(a), -math.cos(a), 0)))
        bmesh.ops.create_cone(kit(fl[0], True), cap_ends=True, segments=12, radius1=0.13 - 0.005 * k, radius2=0.0, depth=hh,
                              matrix=Tm((x + math.cos(a) * r, y + math.sin(a) * r, z + 0.3 + hh / 2)) @ tilt)
        bmesh.ops.create_cone(kit(fl[1], True), cap_ends=True, segments=12, radius1=0.08, radius2=0.0, depth=hh * 0.6,
                              matrix=Tm((x + math.cos(a) * r * 0.6, y + math.sin(a) * r * 0.6, z + 0.3 + hh * 0.3)))
    ld = bpy.data.lights.new("campfire", "POINT")
    ld.energy, ld.color, ld.shadow_soft_size = 220, (1.0, 0.5, 0.18), 0.4
    W.link(bpy.data.objects.new("campfire", ld)).location = (x, y, z + 0.9)
    for k in range(3):                            # logs to sit on
        a = k * 2.1 + 0.4
        cyl(wood, (x + math.cos(a) * 2.2, y + math.sin(a) * 2.2, z), 0.22, 0.22, 0.4, seg=12)


def tower(bm, c, r, h, mi=0):
    m = bmesh.ops.create_cone(bm, cap_ends=True, segments=24, radius1=r, radius2=r * 0.8, depth=h, matrix=Tm(c + Vector((0, 0, h / 2))))
    m2 = bmesh.ops.create_cone(bm, cap_ends=True, segments=24, radius1=r * 0.8, radius2=0.0, depth=r * 5, matrix=Tm(c + Vector((0, 0, h + r * 2.5))))
    for f in {f for v in m["verts"] + m2["verts"] for f in v.link_faces}:
        f.material_index = mi


def far_isle(name, c, r, depth, trees):
    c = Vector(c)
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=48, radius1=r, radius2=r * 0.05, depth=depth,
                          matrix=Tm((0, 0, -depth / 2)) @ Matrix.Rotation(math.pi, 4, "X"))
    bmesh.ops.subdivide_edges(bm, edges=bm.edges[:], cuts=3, use_grid_fill=True)
    for v in bm.verts:
        if v.co.z < -0.5:
            k = 1 + 0.3 * noise.noise(v.co / (r * 0.3) + Vector((r, 0, 0)))
            v.co.x *= k
            v.co.y *= k
    W.bm_obj(name + "_rock", bm, rock).location = c
    bm = bmesh.new()
    bmesh.ops.create_circle(bm, cap_ends=True, segments=48, radius=r)
    W.bm_obj(name + "_top", bm, grass).location = c + Vector((0, 0, 0.3))
    pts = [tuple(c + Vector((math.cos(a) * d, math.sin(a) * d, 0.3))) for a, d in
           [(rr.uniform(0, 6.283), r * math.sqrt(rr.random()) * 0.9) for _ in range(trees)]]
    W.instancer(name + "_trees", pts, tree_coll, [rr.choice([0, 1, 2, 4]) for _ in pts], [rr.uniform(1.0, 2.2) * r / 30 for _ in pts],
                [rr.uniform(0, 6.3) for _ in pts])


# ------------------------------------------------------------------ build the world
ground()
# main street and square
pave_rect(-4.6, 4.6, -52, -10)
pave_disc((0, 0), 13.5)
pave_rect(-2.2, 2.2, 12, 22)                       # path to the clock tower
pave_rect(11, 24, -3.0, 3.0)                       # path to the library
pave_rect(-26, -11, -1.6, 1.6)                     # west lane
fountain((0, 0))
BELL = clock_tower((0, 19.5))
LIB_M = library((21.0, 0.0), -math.pi / 2)
SHOPS = {}
SHOPS["post"] = house((-9.6, -40), math.pi / 2, 5.6, 5.0, 4.0, WALLS[3], ROOFS[3], shop=True, sign="post", awning="teal")
house((-9.6, -31), math.pi / 2, 5.0, 4.6, 3.6)
SHOPS["flowers"] = house((-9.6, -22), math.pi / 2, 5.6, 5.0, 3.8, WALLS[1], ROOFS[0], shop=True, sign="flowers", awning="pink")
house((-9.6, -13.5), math.pi / 2, 5.0, 4.6, 5.0, WALLS[5], ROOFS[2])
house((9.6, -40), -math.pi / 2, 5.0, 4.6, 3.6)
SHOPS["market"] = house((9.6, -31), -math.pi / 2, 5.6, 5.0, 3.8, WALLS[4], ROOFS[3], shop=True, sign="market", awning="blue")
SHOPS["cafe"] = house((9.6, -22), -math.pi / 2, 5.6, 5.0, 3.8, WALLS[0], ROOFS[2], shop=True, sign="cafe", awning="purple")
house((9.6, -13.5), -math.pi / 2, 5.0, 4.6, 5.0, WALLS[2], ROOFS[1])
SID_M = house((-18.0, 7.0), math.pi / 2 + 0.3, 5.6, 5.6, 6.0, WALLS[2], ROOFS[1], flat=True)
SID_ROOF = 6.2 + 0.2
stall((2.6, -32.0), -math.pi / 2, "red")
stall((-2.6, -27.0), math.pi / 2, "teal")
cafe_table((5.6, -20.6))
cafe_table((5.6, -24.2), "pink")
# parcels outside the post office
for k in range(7):
    px, py, pz = -6.6 + (k % 3) * 0.5, -41.2 + (k // 3) * 0.1, 0.2 + (k // 3) * 0.42
    s_ = 0.42 - 0.04 * (k % 2)
    cube(kraft, (px, py, pz), (s_, s_, s_ * 0.9), rz=0.2 * k)
    cube(ribbon, (px, py, pz), (s_ + 0.01, 0.05, s_ * 0.9 + 0.01), rz=0.2 * k)
# flower buckets outside the flower shop
FL_PTS = []
for k in range(8):
    bx, by = -6.7 + (k % 2) * 0.55, -24.2 + (k // 2) * 0.75
    cyl(chrome if k % 2 else M("bucket", (0.2, 0.45, 0.85), 0.3, 0.4), (bx, by, 0), 0.22, 0.26, 0.42, seg=16)
    for q in range(5):
        FL_PTS.append(((bx + rr.uniform(-0.12, 0.12), by + rr.uniform(-0.12, 0.12), 0.36), rr.randrange(6)))
# streetlamps
LAMPS = []
for y in range(-48, -10, 8):
    for x in (-5.3, 5.3):
        lamp(x, y, light=(abs(y + 38) < 9))
        LAMPS.append((x, y))
for k in range(8):
    a = k / 8 * 2 * math.pi + 0.2
    lamp(math.cos(a) * 14.2, math.sin(a) * 14.2, light=False)

# cottages around the town (not on streets, square, park, garden, library)
def free(x, y):
    zones = [(-6, 6, -54, -8), (-14, 14, -14, 14), (-3, 3, 10, 26), (10, 28, -6, 6), (-13, 13, -48, -9),
             (24, 50, -32, -4), (-46, -24, -34, -10), (-26, -10, 0, 14)]
    for x0, x1, y0, y1 in zones:
        if x0 < x <= x1 and y0 < y <= y1:
            return False
    return math.hypot(x, y) < 52
HOUSES = []
for gx in range(-48, 52, 9):
    for gy in range(-56, 50, 9):
        x, y = gx + rr.uniform(-1.8, 1.8), gy + rr.uniform(-1.8, 1.8)
        if not free(x, y) or (abs(x) < 16 and -56 < y < -8):
            continue
        house((x, y), face_yaw((x, y), (0, 0)) + rr.uniform(-0.3, 0.3), rr.uniform(4.4, 5.6), rr.uniform(4.2, 5.0), rr.choice([3.4, 3.8, 5.0]),
              lit=rr.random() < 0.75)
        HOUSES.append((x, y))

# park with hedges (Eddy)
PARK = Vector((37.0, -18.0))
pave_disc(PARK, 3.0, z=0.04)
for k in range(7):
    a = k / 7 * 2 * math.pi
    hx, hy = PARK.x + math.cos(a) * 7.0, PARK.y + math.sin(a) * 6.0
    shape = k % 3
    if shape == 0:
        sph(leafm, (hx, hy, 1.0), 1.0, s=(1, 1, 1.05), seg=24)
    elif shape == 1:
        cube(leafm, (hx, hy, 0.75), (1.6, 1.6, 1.5), smooth=False)
    else:
        cyl(leafm, (hx, hy, 0), 0.9, 0.05, 2.6, seg=24)
cube(leafm, (PARK.x - 1.6, PARK.y + 2.4, 0.55), (2.4, 0.8, 1.1))      # the hedge Eddy is trimming
cube(wood, (PARK.x + 2.0, PARK.y - 1.8, 0.45), (1.8, 0.45, 0.08), rz=0.4)
# garden (Finn): flower beds and a little greenhouse
GARDEN = Vector((-35.0, -22.0))
soil = M("soil", (0.12, 0.08, 0.05), 0.95, 0.0)
for k in range(4):
    bx0 = GARDEN.x - 6 + (k % 2) * 6.5
    by0 = GARDEN.y - 5 + (k // 2) * 5.5
    cube(wood, (bx0 + 2.2, by0 + 1.5, 0.15), (4.6, 3.2, 0.3))
    cube(soil, (bx0 + 2.2, by0 + 1.5, 0.31), (4.3, 2.9, 0.04))
    for q in range(150):
        FL_PTS.append(((bx0 + 0.2 + rr.random() * 4.0, by0 + 0.2 + rr.random() * 2.6, 0.32), (k * 2 + q // 60) % 6))
cube(glassm, (GARDEN.x + 9.0, GARDEN.y + 4.0, 1.4), (4.0, 3.0, 2.8))
cube(white, (GARDEN.x + 9.0, GARDEN.y + 4.0, 2.85), (4.2, 3.2, 0.1))
# farm, stream and Bruno's bridge
stream()
BRIDGE = Vector((-40.0 + 3 * math.sin(38 / 12), 38.0))
bridge_build(BRIDGE)
for k in range(6):                                  # crop rows
    for q in range(60):
        x = -66 + q * 0.4
        y = 26 + k * 2.2
        FL_PTS.append(((x, y, hgt(x, y)), 6))
house((-64.0, 46.0), math.pi, 8.0, 6.0, 4.4, M("barn", (0.72, 0.18, 0.12), 0.6), ROOFS[3], chimney=False)
for q in range(30):                                 # fence
    x = -70 + q * 1.0
    cube(wood, (x, 22.5, hgt(x, 22.5) + 0.5), (0.1, 0.1, 1.0))
cube(wood, (-55.5, 22.5, 0.75), (30, 0.06, 0.1))
cube(wood, (-55.5, 22.5, 0.4), (30, 0.06, 0.1))
# windmill hill (Max)
MILL = Vector((-80.0, 80.0))
HUB = windmill(MILL)
# woods (Blaze): dense trees with a clearing, a campfire and a string of lanterns
WOODS = Vector((-52.0, -64.0))
campfire((WOODS.x + 2.5, WOODS.y + 2.0))
LANTS = []
p0, p1 = Vector((WOODS.x - 4.5, WOODS.y + 0.5, 3.6)), Vector((WOODS.x + 4.0, WOODS.y - 1.0, 3.4))
for k in range(9):
    u = (k + 0.5) / 9
    p = p0.lerp(p1, u) - Vector((0, 0, 0.9 * math.sin(math.pi * u)))
    LANTS.append(p)
    lantern(p, lit=k < 6, col=[(1.0, 0.55, 0.3), (1.0, 0.35, 0.3), (1.0, 0.75, 0.35)][k % 3])
for k in range(30):
    a = k / 30
    p = p0.lerp(p1, a) - Vector((0, 0, 0.9 * math.sin(math.pi * a))) + Vector((0, 0, 0.32))
    sph(dark, tuple(p), 0.018, seg=6)
for p in (p0, p1):
    cyl(wood, (p.x, p.y, hgt(p.x, p.y)), 0.15, 0.12, p.z + 0.2, seg=10)
# lagoon dock (Ana)
lag = bmesh.new()
bmesh.ops.create_circle(lag, cap_ends=True, segments=64, radius=26)
W.bm_obj("lagoon_water", lag, water).location = (82, 30, -0.45)
DOCK = Vector((66.0, 30.0))
for k in range(24):
    cube(wood, (58.5 + k * 0.5, 30, 0.35), (0.46, 2.0, 0.08))
for k in range(5):
    for sy in (-1, 1):
        cyl(wood, (58.8 + k * 2.6, 30 + sy * 0.95, -1.2), 0.1, 0.1, 1.7, seg=8)
boat((71.0, 26.5), 0.3, (0.95, 0.95, 0.98))
boat((73.0, 33.5), -0.5, (0.25, 0.5, 0.95))
boat((79.0, 28.0), 1.2, (0.95, 0.45, 0.3))
# crystal city behind the town and a crystal isle beyond
bm = bmesh.new()
for k in range(26):
    a = rr.uniform(-0.9, 0.9)
    d = rr.uniform(0, 1)
    x = math.sin(a) * 90 * d
    y = 150 + 40 * d * math.cos(a)
    h = rr.uniform(25, 80) * (1.2 - d * 0.5)
    tower(bm, Vector((x, y, hgt(x, y))), rr.uniform(2.5, 5.0), h, rr.choice([0, 1]))
tower(bm, Vector((0, 170, 0)), 7.0, 130, 0)
W.bm_obj("crystal_city", bm, [glassm, chrome])
far_isle("isle_a", (-260, 420, 40), 60, 70, 60)
far_isle("isle_b", (320, 520, 90), 70, 80, 60)
far_isle("isle_c", (60, 700, 20), 90, 70, 80)
bm = bmesh.new()
for k in range(14):
    a = rr.uniform(0, 6.283)
    d = rr.uniform(0, 50)
    tower(bm, Vector((60 + math.cos(a) * d, 700 + math.sin(a) * d, 20)), rr.uniform(4, 9), rr.uniform(40, 160), rr.choice([0, 1]))
W.bm_obj("far_city", bm, [glassm, chrome])

# trees: town lawns, woods, countryside, lagoon shore
pts, ix, scl, rz = [], [], [], []
def add_tree(x, y, s=1.0, kinds=(0, 1, 2, 4, 5)):
    pts.append((x, y, hgt(x, y)))
    ix.append(rr.choice(kinds))
    scl.append(rr.uniform(0.8, 1.25) * s)
    rz.append(rr.uniform(0, 6.3))
for k in range(170):
    a, d = rr.uniform(0, 6.283), rr.uniform(16, 60)
    x, y = math.cos(a) * d, math.sin(a) * d
    if free(x, y) and all((x - hx) ** 2 + (y - hy) ** 2 > 16 for hx, hy in HOUSES):
        add_tree(x, y, 0.9)
for k in range(520):                               # the woods
    a, d = rr.uniform(0, 6.283), 6.5 + 26 * math.sqrt(rr.random())
    add_tree(WOODS.x + math.cos(a) * d, WOODS.y + math.sin(a) * d * 0.8, 1.2, (0, 1, 2, 3, 3, 4))
for k in range(160):                               # countryside
    x, y = rr.uniform(-150, 150), rr.uniform(60, 190)
    if math.hypot(x - MILL.x, y - MILL.y) > 16 and math.hypot(x, y - ISLE_C.y) < ISLE_R - 12 and not (-75 < x < -35 and 18 < y < 55):
        add_tree(x, y, 1.1)
for k in range(140):
    a, d = rr.uniform(0, 6.283), rr.uniform(60, ISLE_R - 12)
    x, y = math.cos(a) * d, ISLE_C.y + math.sin(a) * d
    if math.hypot(x - 82, y - 30) > 30 and math.hypot(x - WOODS.x, y - WOODS.y) > 36 and y < 130:
        add_tree(x, y, 1.1)
for k in range(16):
    a = rr.uniform(-1.2, 1.2)
    add_tree(82 + math.cos(a + math.pi) * 29, 30 + math.sin(a + math.pi) * 29, 1.0)
W.instancer("trees", pts, tree_coll, ix, scl, rz)

# flowers (garden, shop, crops) via the flower kit from sky_garden
def flower_src():
    coll = W.src_coll("flowers")
    stem = W.pbr("stem", (0.07, 0.25, 0.04), 0.6)
    cols = [(1.0, 0.42, 0.08), (0.95, 0.12, 0.35), (1.0, 0.8, 0.1), (0.98, 0.95, 0.9), (0.55, 0.25, 0.9), (1.0, 0.5, 0.6)]
    for ci, col in enumerate(cols):
        pet = W.pbr(f"pet{ci}", col, 0.45, spec=0.3)
        ctr = W.pbr(f"ctr{ci}", (0.9, 0.6, 0.05), 0.6)
        bm = bmesh.new()
        heads = []
        for f in range(3):
            hx, hy = rr.uniform(-0.08, 0.08), rr.uniform(-0.08, 0.08)
            hz = rr.uniform(0.16, 0.3)
            bmesh.ops.create_cone(bm, cap_ends=False, segments=5, radius1=0.006, radius2=0.004, depth=hz, matrix=Tm((hx, hy, hz / 2)))
            heads.append((hx, hy, hz))
        nst = len(bm.faces)
        for hx, hy, hz in heads:
            for p in range(7):
                a = p / 7 * 6.283
                mm = bmesh.ops.create_uvsphere(bm, u_segments=10, v_segments=6, radius=1.0)
                for v in mm["verts"]:
                    lv = Vector((v.co.x * 0.032, v.co.y * 0.014, v.co.z * 0.004))
                    lv = Matrix.Rotation(0.35, 3, "X") @ (lv + Vector((0, 0.03, 0)))
                    v.co = Matrix.Rotation(a, 3, "Z") @ lv + Vector((hx, hy, hz))
        npet = len(bm.faces)
        for hx, hy, hz in heads:
            bmesh.ops.create_uvsphere(bm, u_segments=10, v_segments=6, radius=0.013, matrix=Tm((hx, hy, hz + 0.004)))
        bm.faces.ensure_lookup_table()
        for i, f in enumerate(bm.faces):
            f.material_index = 0 if i < nst else 1 if i < npet else 2
        W.bm_obj(f"fl{ci}", bm, [stem, pet, ctr], coll=coll)
    bm = bmesh.new()
    for k in range(4):
        W.blob(bm, Vector((rr.uniform(-0.15, 0.15), rr.uniform(-0.15, 0.15), 0.18 + rr.uniform(0, 0.1))), rr.uniform(0.16, 0.24), k + 90)
    W.bm_obj("shrub", bm, bpy.data.materials["leaf1"], coll=coll)
    return coll
FL = flower_src()
W.instancer("flowers", [p for p, _ in FL_PTS], FL, [i for _, i in FL_PTS], [rr.uniform(1.2, 1.8) for _ in FL_PTS], [rr.uniform(0, 6.3) for _ in FL_PTS])
# grass tufts on the lawns near the town
GT = D.grass_tuft_coll()
gp, gi, gs, gr = [], [], [], []
paved = [(-4.8, 4.8, -52, -10), (-2.4, 2.4, 12, 22), (11, 24, -3.2, 3.2), (-26, -11, -1.8, 1.8)]
while len(gp) < 48000:
    x, y = rr.uniform(-75, 75), rr.uniform(-80, 60)
    if math.hypot(x, y) < 14 or any(x0 < x < x1 and y0 < y < y1 for x0, x1, y0, y1 in paved):
        continue
    if any(abs(x - hx) < 3.2 and abs(y - hy) < 3.2 for hx, hy in HOUSES):
        continue
    gp.append((x, y, hgt(x, y) + 0.05))
    gi.append(rr.randrange(3))
    gs.append(rr.uniform(0.8, 1.5))
    gr.append(rr.uniform(0, 6.3))
W.instancer("grass", gp, GT, gi, gs, gr)
flush_kit()

# ------------------------------------------------------------------ the AI agents team
AGENTS = {   # key: (label, colour, eyes)
    "otto": ("Otto the Autopilot", (1.0, 1.0, 1.0), "round"),
    "blaze": ("Blaze the Animator", (1.0, 0.12, 0.06), "round"),
    "finn": ("Finn the Footage Finder", (0.15, 0.5, 1.0), "round"),
    "penny": ("Penny the Picker", (1.0, 0.3, 0.7), "happy"),
    "max": ("Max the Market Scanner", (0.1, 0.9, 0.75), "wide"),
    "sid": ("Sid the Scout", (1.0, 0.9, 0.15), "tall"),
    "bruno": ("Bruno the Breakdown Artist", (1.0, 0.5, 0.1), "round"),
    "remy": ("Remy the Remaker", (0.62, 0.25, 1.0), "happy"),
    "nova": ("Nova the Narrator", (1.0, 0.72, 0.2), "happy"),
    "eddy": ("Eddy the Editor", (0.25, 1.0, 0.35), "round"),
    "rita": ("Rita the Reviewer", (0.32, 0.26, 1.0), "tall"),
    "felix": ("Felix the Fixer", (1.0, 0.6, 0.05), "wide"),
    "paige": ("Paige the Packager", (0.5, 1.0, 0.78), "happy"),
    "percy": ("Percy the Publisher", (0.8, 0.85, 0.95), "round"),
    "ana": ("Ana the Analyst", (0.1, 0.95, 1.0), "tall"),
    "rosa": ("Rosa", (0.8, 0.6, 1.0), "happy"), "will": ("Will", (0.8, 0.6, 1.0), "round"),
    "fiona": ("Fiona", (0.8, 0.6, 1.0), "tall"), "tara": ("Tara", (0.8, 0.6, 1.0), "happy"),
}
FOLK = [("folk_a", (1.0, 0.72, 0.55), "happy"), ("folk_b", (0.6, 0.85, 1.0), "round"), ("folk_c", (0.95, 0.6, 0.85), "happy"),
        ("folk_d", (0.7, 1.0, 0.6), "round")]
BOTS = {k: B.floater(k, col, eyes) for k, (_, col, eyes) in AGENTS.items()}
for nm, col, eyes in FOLK:
    BOTS[nm] = B.floater(nm, col, eyes)
for m_ in bpy.data.materials:
    if m_.name.startswith("fl_eye_") and m_.use_nodes:
        for nd in m_.node_tree.nodes:
            if "Strength" in nd.inputs:
                nd.inputs["Strength"].default_value = 5.0
            if "Emission Strength" in nd.inputs:
                nd.inputs["Emission Strength"].default_value = 5.0


def put(k, x, y, yaw, z=None, scale=1.3):
    rb = BOTS[k]
    rb["root"].location = (x, y, hgt(x, y) if z is None else z)
    rb["root"].rotation_euler.z = yaw
    rb["root"].scale = (scale, scale, scale)
    return rb


def hold(rb, i, ob, off=(0, -0.03, -0.06)):
    ob.parent = rb["arms"][i]["hand"]
    ob.location = off


def prop(name, mat, bmfn):
    bm = bmesh.new()
    bmfn(bm)
    return W.bm_obj(name, bm, mat)


t = T
# Otto rings the bell
put("otto", 0.9, 18.4, face_yaw((0.9, 18.4), (0.3, 12.0)) + 0.35, z=14.35)
B.float_pose(BOTS["otto"], t, seed=1, arms=[(2.6, 0.35), None], look=(0.4, -0.15), height=0.3)
BELL.rotation_euler = (0.25 * math.sin(t * 3.0), 0.0, 0.0)
# Blaze lights the next lantern in the woods
bl_p = LANTS[6] + Vector((-0.95, -0.35, 0))
put("blaze", bl_p.x, bl_p.y, face_yaw(bl_p, LANTS[6]) - 0.6, z=LANTS[6].z - 1.05)
B.float_pose(BOTS["blaze"], t, seed=2, arms=[None, (2.2, 0.25)], look=(0.0, -0.35), height=0.3)
torch = prop("torch_flame", W.emit_mat("torchflame", (1.0, 0.6, 0.2), 30.0),
             lambda bm: bmesh.ops.create_cone(bm, cap_ends=True, segments=12, radius1=0.06, radius2=0.0, depth=0.22, matrix=Tm((0, 0, 0.11))))
hold(BOTS["blaze"], 1, torch, (0, -0.02, 0.04))
tl = bpy.data.lights.new("torch", "POINT")
tl.energy, tl.color, tl.shadow_soft_size = 40, (1.0, 0.55, 0.2), 0.05
tlo = W.link(bpy.data.objects.new("torch", tl))
tlo.parent = torch
# Finn waters the garden
fp = Vector((-29.6, -25.5))
put("finn", fp.x, fp.y, face_yaw(fp, (-32.3, -25.5)) + 0.5)
B.float_pose(BOTS["finn"], t, seed=3, lean=(0.25, 0), look=(0, -0.3), arms=[None, (1.1, 0.15)], height=0.55)
can_m = W.pbr("can", (0.2, 0.55, 0.9), 0.25, coat=0.8)
def _can(bm):
    bmesh.ops.create_cone(bm, cap_ends=True, segments=24, radius1=0.06, radius2=0.055, depth=0.1)
    bmesh.ops.create_cone(bm, cap_ends=True, segments=10, radius1=0.012, radius2=0.018, depth=0.16,
                          matrix=Tm((0, -0.1, 0.03)) @ Matrix.Rotation(math.radians(-60), 4, "X"))
can = prop("can", can_m, _can)
hold(BOTS["finn"], 1, can)
drop_m = W.pbr("drop", (0.7, 0.9, 1.0), 0.02, emit=(0.6, 0.9, 1.0), emit_str=2.0)
bpy.context.view_layer.update()
sp = can.matrix_world @ Vector((0, -0.18, -0.06))
vel = (can.matrix_world.to_3x3() @ Vector((0, -1, -0.6))).normalized() * 1.2
for k in range(26):
    ph = ((t * 1.8 + k / 26) % 1.0) * 0.55
    d_ = prop(f"drop{k}", drop_m, lambda bm: bmesh.ops.create_uvsphere(bm, u_segments=8, v_segments=5, radius=0.011))
    d_.location = sp + vel * ph + Vector((0.02 * math.sin(k * 7), 0.02 * math.cos(k * 5), -4.9 * ph * ph))
# Penny hands a flower to a passer-by
put("penny", -6.3, -21.0, face_yaw((-6.3, -21.0), (-4.2, -21.4)) - 0.5)
B.float_pose(BOTS["penny"], t, seed=4, arms=[None, (1.3, 0.1)], look=(0.0, -0.1), tilt=0.15, height=0.35)
bouquet = prop("bouquet", M("bq", (1.0, 0.35, 0.55), 0.4, 0.3), lambda bm: [W.blob(bm, Vector((rr.uniform(-0.04, 0.04), rr.uniform(-0.04, 0.04), 0.08 + rr.uniform(0, 0.05))), 0.045, q) for q in range(7)])
hold(BOTS["penny"], 1, bouquet, (0, -0.02, 0.0))
put("folk_a", -4.2, -21.4, face_yaw((-4.2, -21.4), (-6.3, -21.0)) + 0.4)
B.float_pose(BOTS["folk_a"], t, seed=5, arms=[(1.0, 0.1), None], tilt=-0.12, height=0.33)
# Max flies a kite on the windmill hill
mp = MILL + Vector((7.0, -8.0))
put("max", mp.x, mp.y, face_yaw(mp, mp + Vector((2, 6))), z=hgt(mp.x, mp.y))
B.float_pose(BOTS["max"], t, seed=6, arms=[None, (2.0, 0.4)], look=(0.0, 0.5), height=0.4)
kite_p = Vector((mp.x + 6.0, mp.y + 9.0, hgt(mp.x, mp.y) + 13.0))
kite = prop("kite", stripe_mat("kite_m", (0.1, 0.85, 0.7)), lambda bm: bm.faces.new([bm.verts.new(v) for v in [(0, 0, 0.9), (0.6, 0, 0), (0, 0, -1.2), (-0.6, 0, 0)]]))
kite.location = kite_p
kite.rotation_euler = (0.2, 0.3, -0.6)
bpy.context.view_layer.update()
hand_w = BOTS["max"]["arms"][1]["hand"].matrix_world.translation
segs = []
for k in range(25):
    u = k / 24
    segs.append(hand_w.lerp(kite_p + Vector((0, 0, -1.2)), u) - Vector((0, 0, 1.5 * math.sin(math.pi * u))))
string = bmesh.new()
for a_, b_ in zip(segs, segs[1:]):
    dv = b_ - a_
    bmesh.ops.create_cone(string, cap_ends=False, segments=6, radius1=0.01, radius2=0.01, depth=dv.length,
                          matrix=Tm((a_ + b_) / 2) @ dv.to_track_quat("Z", "Y").to_matrix().to_4x4())
W.bm_obj("kite_string", string, white)
for k in range(5):                                 # kite tail bows
    bw = prop(f"bow{k}", ribbon, lambda bm: bmesh.ops.create_cube(bm, size=1.0, matrix=Sd((0.25, 0.02, 0.12))))
    bw.location = kite_p + Vector((-0.2 * k, 0.1 * k, -1.4 - 0.55 * k))
HUB.rotation_euler.y = t * 0.8
# Sid looks through a rooftop telescope
sid_base = SID_M @ Vector((0.6, 0.4, SID_ROOF))
put("sid", sid_base.x, sid_base.y, face_yaw(sid_base, sid_base + Vector((0.5, 1, 0))), z=sid_base.z)
B.float_pose(BOTS["sid"], t, seed=7, lean=(0.3, 0), look=(0.0, -0.15), arms=[(1.3, 0.3), (1.3, 0.3)], height=0.25)
def telescope(base, yaw):
    """Brass-and-white rooftop telescope on a tripod, aimed up toward the far islands. base = roof point, yaw = Sid's yaw."""
    Rw = Rz(yaw)
    apex = base + Rw @ Vector((0.0, -0.62, 1.05))
    dirv = (Rw @ Vector((0.0, -0.78, 0.62))).normalized()
    A = dirv.to_track_quat("Z", "Y").to_matrix().to_4x4()
    tube_w = M("scope_white", (0.95, 0.95, 0.97), 0.18, 0.6)
    iron = M("scope_iron", (0.12, 0.12, 0.14), 0.35, 0.3, metal=0.8)
    glass = M("scope_glass", (0.05, 0.1, 0.2), 0.05, 1.0, metal=0.2)
    def along(mat, r1, r2, z0, z1, off=(0, 0, 0), seg=28):
        cyl(mat, (off[0], off[1], z0), r1, r2, z1 - z0, Mw=Tm(apex) @ A, seg=seg)
    along(tube_w, 0.075, 0.095, -0.55, 0.75)            # main tube
    along(gold, 0.118, 0.118, 0.68, 0.9)                 # dew shield / objective ring
    along(gold, 0.085, 0.085, -0.6, -0.5)                # back ring
    along(gold, 0.1, 0.1, 0.05, 0.12)                    # middle band
    cyl(glass, (0, 0, 0.895), 0.105, 0.105, 0.012, Mw=Tm(apex) @ A, seg=28)
    along(iron, 0.028, 0.028, 0.0, 0.42, off=(0.0, 0.14, 0), seg=14)   # finder scope
    for zz in (0.08, 0.34):
        along(iron, 0.012, 0.012, zz, zz + 0.03, off=(0.0, 0.08, 0), seg=8)
    # eyepiece: short barrel angled up off the back end, toward Sid
    ep = Tm(apex) @ A @ Tm((0, 0.0, -0.58)) @ Matrix.Rotation(-1.2, 4, "X")
    cyl(iron, (0, 0, 0), 0.03, 0.035, 0.16, Mw=ep, seg=14)
    cyl(gold, (0, 0, 0.16), 0.04, 0.04, 0.03, Mw=ep, seg=14)
    # mount head + tripod legs
    sph(iron, apex - Vector((0, 0, 0.1)), 0.07)
    cube(iron, apex - Vector((0, 0, 0.04)), (0.14, 0.1, 0.1), rz=yaw)
    foot_z = base.z
    for k in range(3):
        a = yaw + k * 2 * math.pi / 3 + 0.3
        foot = Vector((apex.x + math.cos(a) * 0.5, apex.y + math.sin(a) * 0.5, foot_z))
        top = apex - Vector((0, 0, 0.14))
        L = (foot - top).length
        Ml = Tm(top) @ (foot - top).normalized().to_track_quat("Z", "Y").to_matrix().to_4x4()
        cyl(M("scope_leg", (0.45, 0.28, 0.15), 0.5, 0.3), (0, 0, 0), 0.018, 0.014, L, Mw=Ml, seg=8)
        sph(iron, foot, 0.025)
    flush_kit()


telescope(sid_base, BOTS["sid"]["root"].rotation_euler.z)
# Bruno lifts a stone onto his bridge
bp = BRIDGE + Vector((0.6, -1.5))
put("bruno", bp.x, bp.y, face_yaw(bp, BRIDGE), z=hgt(bp.x, bp.y) + 0.9)
B.float_pose(BOTS["bruno"], t, seed=8, arms=[(1.4, 0.1), (1.4, 0.1)], look=(0, -0.3), height=0.4)
st_o = prop("held_stone", stone, lambda bm: W.blob(bm, Vector((0, 0, 0)), 0.26, 77, sub=2, rough=0.18))
bpy.context.view_layer.update()
hs = (BOTS["bruno"]["arms"][0]["hand"].matrix_world.translation + BOTS["bruno"]["arms"][1]["hand"].matrix_world.translation) / 2
st_o.location = hs + Vector((0, 0, 0.05))
# Remy writes over tea at the café
put("remy", 6.4, -20.9, face_yaw((6.4, -20.9), (5.6, -20.6)) + math.pi * 0.0, z=0.05)
BOTS["remy"]["root"].rotation_euler.z = face_yaw((6.4, -20.9), (5.6, -20.6))
B.float_pose(BOTS["remy"], t, seed=9, lean=(0.2, 0), look=(0, -0.35), arms=[(0.9, 0.1), (0.8, 0.0)], height=0.5)
cube(white, (5.55, -20.75, 0.83), (0.36, 0.26, 0.03))
cube(M("book", (0.5, 0.25, 0.9), 0.5, 0.3), (5.55, -20.75, 0.85), (0.34, 0.24, 0.02))
cyl(white, (5.3, -20.4, 0.79), 0.06, 0.05, 0.09, seg=16)
cyl(M("tea", (0.45, 0.2, 0.05), 0.1, 0.8), (5.3, -20.4, 0.80), 0.05, 0.05, 0.08, seg=16)
# Nova sings in the square, bots sway along
put("nova", 0.0, -4.6, face_yaw((0, -4.6), (0, -12)))
B.float_pose(BOTS["nova"], t, seed=10, arms=[(1.6, 0.9), (1.6, 0.9)], look=(0, 0.3), tilt=0.15 * math.sin(t * 2), height=0.6)
for k, (nm, x, y) in enumerate((("folk_b", -2.6, -7.4), ("folk_c", 2.8, -7.2), ("folk_d", 3.4, -2.8))):
    put(nm, x, y, face_yaw((x, y), (0, -4.6)))
    B.float_pose(BOTS[nm], t + k, seed=11 + k, tilt=0.25 * math.sin(t * 2.2 + k), arms=[(0.6, 1.4), (0.6, 1.4)], height=0.35)
note_m = W.emit_mat("note", (1.0, 0.85, 0.4), 12.0)
for k in range(6):
    def _note(bm):
        bmesh.ops.create_uvsphere(bm, u_segments=12, v_segments=6, radius=1.0, matrix=Sd((0.09, 0.03, 0.065)))
        bmesh.ops.create_cube(bm, size=1.0, matrix=Tm((0.08, 0, 0.17)) @ Sd((0.025, 0.025, 0.34)))
        bmesh.ops.create_cube(bm, size=1.0, matrix=Tm((0.13, 0, 0.32)) @ Sd((0.11, 0.025, 0.04)))
    no = prop(f"note{k}", note_m, _note)
    a = k * 1.1 + t
    no.location = (math.cos(a) * 1.3, -4.6 + math.sin(a) * 0.6, 2.0 + 0.35 * k)
    no.rotation_euler.z = 0.3 * math.sin(k)
# Eddy trims the hedge
ep = PARK + Vector((0.4, 2.4))
put("eddy", ep.x, ep.y, face_yaw(ep, PARK + Vector((-0.6, 2.4))) + 0.5)
B.float_pose(BOTS["eddy"], t, seed=12, arms=[(1.2, 0.2), (1.2, 0.2)], look=(0, -0.2), height=0.55)
shears = prop("shears", chrome, lambda bm: [bmesh.ops.create_cube(bm, size=1.0, matrix=Rz(s_ * 0.25) @ Tm((0, -0.15, 0)) @ Sd((0.03, 0.32, 0.01))) for s_ in (-1, 1)])
hold(BOTS["eddy"], 1, shears, (0, -0.02, -0.03))
# Rita checks the fruit at the market stall
put("rita", 1.5, -33.4, face_yaw((1.5, -33.4), (-1.6, -37.0)) + 0.7)
B.float_pose(BOTS["rita"], t, seed=13, arms=[None, (1.7, 0.2)], look=(0, -0.05), tilt=0.12, height=0.45)
ap = prop("apple", fruit[0], lambda bm: bmesh.ops.create_uvsphere(bm, u_segments=14, v_segments=8, radius=0.07))
hold(BOTS["rita"], 1, ap, (0, -0.04, 0.03))
# Felix fixes a streetlamp (with sparks)
put("felix", 6.0, -38.5, face_yaw((6.0, -38.5), (5.3, -38)) + 0.4, z=2.05)
B.float_pose(BOTS["felix"], t, seed=14, arms=[(2.2, 0.15), None], look=(0, 0.35), height=0.0)
spark_m = W.emit_mat("spark", (0.8, 0.9, 1.0), 40.0)
for k in range(8):
    sk = prop(f"spark{k}", spark_m, lambda bm: bmesh.ops.create_cube(bm, size=1.0, matrix=Sd((0.012, 0.012, 0.09))))
    a = k * 0.8
    sk.location = (5.3 + 0.25 * math.cos(a), -38 + 0.25 * math.sin(a) - 0.1, 3.15 + 0.1 * math.sin(a * 3))
    sk.rotation_euler = (a, a * 0.5, 0)
# Paige wraps parcels at the post office
put("paige", -6.4, -39.4, face_yaw((-6.4, -39.4), (-2.4, -43.5)) + 0.3)
B.float_pose(BOTS["paige"], t, seed=15, arms=[(1.2, 0.1), (1.2, 0.1)], look=(0, -0.2), height=0.4)
pc = prop("parcel", kraft, lambda bm: bmesh.ops.create_cube(bm, size=1.0, matrix=Sd((0.2, 0.15, 0.14))))
bpy.context.view_layer.update()
pc.location = (BOTS["paige"]["arms"][0]["hand"].matrix_world.translation + BOTS["paige"]["arms"][1]["hand"].matrix_world.translation) / 2
pc.rotation_euler.z = BOTS["paige"]["root"].rotation_euler.z
# Percy flies the mail saucer over the town
mail = W.saucer("mail_saucer", (0.8, 0.85, 1.0))
mail.scale = (0.14, 0.14, 0.14)
mail.location = (8.0, -14.0, 15.5)
mail.rotation_euler = (0.06, 0.03, t * 0.3)
put("percy", 8.0, -14.0, face_yaw((8, -14), (0, -30)), z=15.5 + 0.5)
B.float_pose(BOTS["percy"], t, seed=16, arms=[None, (1.7, 1.0)], look=(0, -0.2), height=0.0)
bag = prop("mailbag", kraft, lambda bm: W.blob(bm, Vector((0, 0, 0)), 0.16, 5, sub=2, rough=0.12))
hold(BOTS["percy"], 0, bag, (0, 0, -0.14))
# Ana counts the boats on a hologram at the dock
ap_ = DOCK + Vector((1.5, 0.3))
put("ana", ap_.x, ap_.y, face_yaw(ap_, (80, 30)) + 0.6, z=0.4)
B.float_pose(BOTS["ana"], t, seed=17, arms=[None, (1.5, 0.5)], look=(0.3, -0.1), height=0.3)
plane_img("chart", "chart.png", Tm((DOCK.x + 3.4, DOCK.y + 0.8, 1.9)) @ Rz(face_yaw((DOCK.x + 3.4, DOCK.y + 0.8), (DOCK.x - 2, DOCK.y - 5))),
          1.9, 1.9 * 640 / 1000, strength=2.0, alpha=True, lit=False)
# Rosa, Will, Fiona and Tara read on the library steps
book_m = M("book2", (0.8, 0.3, 0.3), 0.5, 0.3)
for k, nm in enumerate(("rosa", "will", "fiona", "tara")):
    x = 16.8 - (k // 2) * 0.45
    y = -2.4 + k * 1.6
    sk = 1 + (k % 2)                                   # sit on step 1 or 2 (top of step k is 0.24 + 0.44k)
    p_ = (LIB_M @ Vector((-2.4 + k * 1.6, -4.0 - 1.9 + sk * 0.45, 0.24 + 0.44 * sk + 0.02)))
    put(nm, p_.x, p_.y, face_yaw((p_.x, p_.y), (8, 0)), z=p_.z, scale=1.15)
    B.float_pose(BOTS[nm], t + k, seed=20 + k, arms=[(1.0, 0.1), (1.0, 0.1)], look=(0, -0.35), tilt=0.1 * math.sin(k), height=0.2)
    bpy.context.view_layer.update()
    bo = prop(f"book_{nm}", book_m, lambda bm: bmesh.ops.create_cube(bm, size=1.0, matrix=Sd((0.22, 0.16, 0.03))))
    bo.location = (BOTS[nm]["arms"][0]["hand"].matrix_world.translation + BOTS[nm]["arms"][1]["hand"].matrix_world.translation) / 2 + Vector((0, 0, 0.03))
    bo.rotation_euler = (0.7, 0, BOTS[nm]["root"].rotation_euler.z)
# little saucers doing their morning rounds
for k, (p, c) in enumerate((((-20, -10, 22), (0.3, 0.9, 1.0)), ((30, 20, 26), (1.0, 0.6, 0.2)), ((-5, 60, 30), (0.6, 1.0, 0.6)))):
    u = W.saucer(f"ufo{k}", c)
    u.scale = (0.3, 0.3, 0.3)
    u.location = p
    u.rotation_euler = (0.06, 0.04, t + k)
    AC.ORBIT.append((u, Vector(p), 3.0, 0.12, k * 2.0))
AC.SWING.append((BELL, 0, 0.25, 3.0))
AC.SPIN.append((HUB, 1, 0.8))
AC.SPIN.append((mail, 2, 0.3))

# ------------------------------------------------------------------ shots
def rel(k, dx, dy, dz):
    p = BOTS[k]["root"].location
    return Vector((p.x + dx, p.y + dy, p.z + dz))


L6 = LANTS[6]
SHOTS = {   # name: (eye, target, lens, fstop, label keys)
    "sunrise": (Vector((0, -95, 26)), Vector((0, 80, 14)), 22, 8.0, []),
    "waking": (Vector((0.6, -56, 2.0)), Vector((0, -8, 4.0)), 26, 8.0, []),
    "otto": (Vector((0.3, 11.0, 15.0)), Vector((0.5, 19.0, 15.5)), 30, 4.0, ["otto"]),
    "blaze": (L6 + Vector((-2.2, -4.4, -0.8)), L6 + Vector((-0.6, -0.3, -0.6)), 30, 3.2, ["blaze"]),
    "finn": (Vector((-26.8, -29.6, 1.5)), Vector((-30.6, -25.2, 0.7)), 32, 3.2, ["finn"]),
    "penny": (Vector((-2.4, -25.8, 1.5)), Vector((-6.0, -21.4, 1.1)), 30, 3.5, ["penny"]),
    "max": (rel("max", 2.8, -2.6, 0.7), rel("max", -0.6, 1.8, 1.9), 24, 6.0, ["max"]),
    "sid": (rel("sid", 3.0, -3.4, 1.9), rel("sid", -0.6, -0.4, 0.75), 30, 3.5, ["sid"]),
    "bruno": (rel("bruno", 3.6, -3.8, 0.8), rel("bruno", -0.9, 0.9, 0.1), 28, 4.0, ["bruno"]),
    "remy": (Vector((2.0, -23.6, 1.5)), Vector((6.0, -20.8, 0.9)), 35, 3.0, ["remy"]),
    "nova": (Vector((0.3, -12.6, 1.6)), Vector((0.0, -4.6, 1.3)), 26, 4.0, ["nova"]),
    "eddy": (Vector((40.4, -20.2, 1.5)), Vector((37.1, -15.8, 0.9)), 32, 3.2, ["eddy"]),
    "rita": (Vector((-1.6, -37.0, 1.5)), Vector((2.0, -32.4, 1.1)), 32, 3.2, ["rita"]),
    "felix": (Vector((2.0, -43.2, 2.0)), Vector((5.6, -38.3, 2.6)), 30, 4.0, ["felix"]),
    "paige": (Vector((-3.6, -43.9, 1.6)), Vector((-6.4, -39.8, 0.9)), 32, 3.2, ["paige"]),
    "percy": (Vector((1.0, -27.0, 18.6)), Vector((8.0, -14.0, 15.6)), 32, 6.0, ["percy"]),
    "ana": (Vector((63.4, 25.0, 1.9)), Vector((68.0, 30.5, 1.3)), 28, 3.5, ["ana"]),
    "four": (Vector((8.5, -7.5, 2.2)), Vector((16.0, -0.4, 1.4)), 30, 4.0, ["rosa", "will", "fiona", "tara"]),
    "wide": (Vector((-10, -112, 40)), Vector((4, 10, 4)), 24, 8.0, []),
}
EXTRA_LABELS = []
if (SHOT.startswith("w") and SHOT != "wide") or SHOT.startswith("a"):
    exec(open(Path(__file__).parent / "workplaces.py", encoding="utf-8").read())
if SHOT.startswith("a"):
    exec(open(Path(__file__).parent / "finale.py", encoding="utf-8").read())
SKY = SHOT in ("sunrise", "wide", "a23", "a29", "a30", "a31", "a32")
eye, tgt, lens, fstop, labels = SHOTS[SHOT]
cam = W.cam_obj(eye, tgt, lens=lens)
cam.data.dof.use_dof = True
cam.data.dof.aperture_fstop = fstop
cam.data.dof.focus_distance = (tgt - eye).length
cam.data.clip_end = 6000

if SKY:                                              # small fairies and spirits roaming the whole sky
    S.flying_flock(cam, t, n_fairy=9, n_chibi=3, seed=sum(map(ord, SHOT)), dmin=8.0, dmax=18.0, size=0.7)

if LOOK == "moon":
    exec(open(Path(__file__).parent / "moon_world.py", encoding="utf-8").read())


def labels_now(cam_):
    out_ = []
    for k in labels:
        head = BOTS[k]["head"].matrix_world.translation + Vector((0, 0, 0.75 * BOTS[k]["root"].scale.z))
        v = world_to_camera_view(sc, cam_, head)
        out_.append(dict(key=k, text=AGENTS[k][0], x=v.x, y=1 - v.y))
    for text, pos, col in EXTRA_LABELS:
        v = world_to_camera_view(sc, cam_, pos)
        out_.append(dict(key="_", text=text, x=v.x, y=1 - v.y, col=list(col)))
    return out_


if int(opts["--frames"]) > 0:
    AC.render_clip(sc, cam, out / f"anim_{SHOT}", int(opts["--frames"]), t0=T, f0=int(opts["--f0"]), f1=(int(opts["--f1"]) or None), push=float(opts["--push"]),
                   drift=float(opts["--drift"]), lift=float(opts["--lift"]), label_fn=labels_now)
    sys.exit(0)

bpy.context.view_layer.update()
lab = []
for k in labels:
    head = BOTS[k]["head"].matrix_world.translation + Vector((0, 0, 0.75 * BOTS[k]["root"].scale.z))
    v = world_to_camera_view(sc, cam, head)
    lab.append(dict(key=k, text=AGENTS[k][0], x=v.x, y=1 - v.y))
for text, pos, col in EXTRA_LABELS:
    v = world_to_camera_view(sc, cam, pos)
    lab.append(dict(key="_", text=text, x=v.x, y=1 - v.y, col=list(col)))
(out / f"raw_7_{SHOT}.json").write_text(json.dumps(dict(shot=SHOT, labels=lab), indent=1))
sc.render.filepath = str(out / f"raw_7_{SHOT}.png")
bpy.ops.render.render(write_still=True)
