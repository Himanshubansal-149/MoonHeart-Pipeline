"""Golden-hour hero frames: a robot with its tiny spirit and fairy partners on its shoulders.

blender -b --factory-startup --python hero_frames.py -- <out_dir> <shot> [t] [--pct N]
shots: hero (one bot, close), trio (three bots walking the garden path)
"""
import math
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import bmesh
import bpy
from mathutils import Matrix, Vector

import spirit_world as W
import spirits3d as S
import bots3d as B

argv = sys.argv[sys.argv.index("--") + 1:]
pct = 100
if "--pct" in argv:
    i = argv.index("--pct")
    pct = int(argv[i + 1])
    argv = argv[:i] + argv[i + 2:]
out, shot = Path(argv[0]), argv[1]
t = float(argv[2]) if len(argv) > 2 else 0.0
out.mkdir(parents=True, exist_ok=True)

# golden hour, sun ahead and a little right, warm clouds and haze
W.SUN_EL, W.SUN_ROT = math.radians(6.5), math.radians(-14)
W.SUN_DISC = True
W.SKY_STR = 0.32
W.CLOUD_COL = (1.6, 1.05, 0.75)
W.HAZE_COL = (1.0, 0.7, 0.45)
W.HAZE_DENS = 0.0003
sc = W.setup(pct, 96 if pct >= 100 else 32)
sc.eevee.use_bokeh_jittered = True

GX, GY = W.rx(140) - 150, 140.0
W.KNOLL = (GX, GY, 90.0, 1.5)
tree_coll, tm, isle_c = W.base_world(sc, 30000, near=(GX, GY + 300, 340))
sun = bpy.data.objects["sun"]
sun.data.energy = 5.5
sun.data.color = (1.0, 0.62, 0.32)
rr = random.Random(4)

# ------------------------------------------------ garden set
ground_z = W.H(GX, GY)
W.grid("patch", GX - 45, GX + 45, GY - 30, GY + 70, 180, 200, tm)
stone = W.pbr("paver", (0.78, 0.74, 0.68), 0.35, coat=0.3)
glow = W.emit_mat("pathglow", (0.35, 0.9, 1.0), 5.0)
pts = []
for k in range(160):
    u = k / 159
    y = GY - 12 + u * 80
    x = GX + 0.6 + 2.5 * math.sin(u * 2.4)
    pts.append((x, y, W.H(x, y) + 0.05))
W.path_mesh("walk", pts, 2.4, stone, glow)


def flower_src():
    coll = W.src_coll("flowers2")
    stem = W.pbr("stem", (0.07, 0.25, 0.04), 0.6)
    cols = [(1.0, 0.42, 0.08), (0.95, 0.12, 0.35), (1.0, 0.8, 0.1), (0.98, 0.95, 0.9), (0.55, 0.25, 0.9), (1.0, 0.5, 0.6)]
    for ci, c in enumerate(cols):
        pet = W.pbr(f"pet{ci}", c, 0.45, spec=0.3)
        pet.node_tree.nodes["Principled BSDF"].inputs["Subsurface Weight"].default_value = 0.3
        ctr = W.pbr(f"ctr{ci}", (0.9, 0.6, 0.05) if ci != 1 else (0.2, 0.1, 0.02), 0.6)
        bm = bmesh.new()
        heads = []
        for f in range(3):
            hx, hy = rr.uniform(-0.09, 0.09), rr.uniform(-0.09, 0.09)
            hz = rr.uniform(0.28, 0.42)
            bmesh.ops.create_cone(bm, cap_ends=False, segments=5, radius1=0.006, radius2=0.004, depth=hz,
                                  matrix=Matrix.Translation((hx, hy, hz / 2)))
            heads.append((hx, hy, hz))
        nst = len(bm.faces)
        for hx, hy, hz in heads:
            for p in range(7):
                a = p / 7 * 6.283
                mm = bmesh.ops.create_uvsphere(bm, u_segments=10, v_segments=6, radius=1.0)
                for v in mm["verts"]:
                    lv = Vector((v.co.x * 0.032, v.co.y * 0.014, v.co.z * 0.004))
                    lv = Matrix.Rotation(0.35, 3, "X") @ (lv + Vector((0, 0.03, 0)))
                    lv = Matrix.Rotation(a, 3, "Z") @ lv
                    v.co = lv + Vector((hx, hy, hz))
        npet = len(bm.faces)
        for hx, hy, hz in heads:
            bmesh.ops.create_uvsphere(bm, u_segments=10, v_segments=6, radius=0.013, matrix=Matrix.Translation((hx, hy, hz + 0.004)))
        bm.faces.ensure_lookup_table()
        for i, f in enumerate(bm.faces):
            f.material_index = 0 if i < nst else 1 if i < npet else 2
        W.bm_obj(f"fl{ci}", bm, [stem, pet, ctr], coll=coll)
    # leafy filler plant
    bm = bmesh.new()
    for k in range(9):
        a = k / 9 * 6.283 + rr.uniform(-0.2, 0.2)
        mm = bmesh.ops.create_uvsphere(bm, u_segments=10, v_segments=6, radius=1.0)
        for v in mm["verts"]:
            lv = Vector((v.co.x * 0.035, v.co.y * 0.11, v.co.z * 0.006))
            lv = Matrix.Rotation(-0.7, 3, "X") @ (lv + Vector((0, 0.1, 0)))
            v.co = Matrix.Rotation(a, 3, "Z") @ lv + Vector((0, 0, 0.05))
    W.bm_obj("leafy", bm, bpy.data.materials["leaf3"], coll=coll)
    return coll


fcoll = flower_src()
fp, fi, fs, fr = [], [], [], []
for _ in range(70000):
    y = rr.uniform(GY - 10, GY + 60)
    side = rr.choice((-1, 1))
    cx = GX + 0.6 + 2.5 * math.sin((y - GY + 12) / 80 * 2.4)
    off = rr.uniform(1.5, 7.5)
    x = cx + side * off
    # beds come in colour drifts
    drift = int((y * 0.35 + side * 7 + math.sin(y * 0.2) * 3) // 3) % 6
    fp.append((x, y, W.H(x, y)))
    fi.append(drift if rr.random() < 0.55 else 6)
    fs.append(rr.uniform(0.6, 1.1) * (1 + 0.06 * off))
    fr.append(rr.uniform(0, 6.3))
W.instancer("beds", fp, fcoll, fi, fs, fr)
# hedges and garden trees framing the path
hp, hi, hs, hr = [], [], [], []
for k in range(70):
    y = GY + rr.uniform(-12, 60)
    side = rr.choice((-1, 1))
    x = GX + side * rr.uniform(7.5, 9.5) + 2.5 * math.sin((y - GY + 12) / 80 * 2.4)
    hp.append((x, y, W.H(x, y)))
    hi.append(5)
    hs.append(rr.uniform(0.3, 0.5))
    hr.append(rr.uniform(0, 6.3))
W.instancer("hedges", hp, tree_coll, hi, hs, hr)

# waterfall pouring from the floating island
wf_m, nt, o = W.new_mat("falls")
wf_m.surface_render_method = "BLENDED"
p = nt.nodes.new("ShaderNodeBsdfPrincipled")
p.inputs["Base Color"].default_value = (0.9, 0.95, 1.0, 1)
p.inputs["Roughness"].default_value = 0.1
p.inputs["Emission Color"].default_value = (1.0, 0.85, 0.65, 1)
p.inputs["Emission Strength"].default_value = 0.6
tc = nt.nodes.new("ShaderNodeTexCoord")
nz = nt.nodes.new("ShaderNodeTexNoise")
nz.inputs["Scale"].default_value = 0.08
nz.inputs["Detail"].default_value = 6
mp = nt.nodes.new("ShaderNodeMapping")
mp.inputs["Scale"].default_value = (1, 1, 0.08)
mp.inputs["Location"].default_value = (0, 0, t * 40)
nt.links.new(tc.outputs["Object"], mp.inputs[0])
nt.links.new(mp.outputs[0], nz.inputs["Vector"])
nt.links.new(W.math_n(nt, "POWER", nz.outputs["Fac"], 1.5), p.inputs["Alpha"])
nt.links.new(p.outputs[0], o.inputs[0])
for k, (ax, ay) in enumerate([(-120, -40), (95, -70)]):
    verts, faces = [], []
    top = isle_c + Vector((ax, ay, -2))
    for j in range(40):
        z = top.z - j / 39 * (top.z - 2)
        wdt = 9 + 14 * j / 39
        verts += [(top.x - wdt, top.y + j * 0.4, z), (top.x + wdt, top.y + j * 0.4, z)]
        if j:
            a = 2 * (j - 1)
            faces.append((a, a + 1, a + 3, a + 2))
    W.mesh_obj(f"fall{k}", verts, faces, wf_m)

# ------------------------------------------------ saucers in the warm sky
for i, (dx, dy, dz, c) in enumerate([(-60, 260, 95, (0.3, 0.9, 1.0)), (140, 520, 160, (1.0, 0.6, 0.2)), (-210, 700, 210, (0.5, 1.0, 0.7)), (40, 140, 48, (0.3, 0.9, 1.0))]):
    s = W.saucer(f"ufo{i}", c)
    s.location = (GX + dx + 6 * t, GY + dy, ground_z + dz)
    s.rotation_euler = (0.08, 0.05, t + i)
    s.scale = (0.6, 0.6, 0.6) if i == 3 else (1, 1, 1)

# ------------------------------------------------ characters
key = bpy.data.lights.new("key", "AREA")
key.energy, key.size, key.color = 120, 3.0, (1.0, 0.78, 0.55)
fill = bpy.data.lights.new("fill", "AREA")
fill.energy, fill.size, fill.color = 45, 4.0, (0.6, 0.8, 1.0)


def light(ld, pos, tgt):
    o = W.link(bpy.data.objects.new(ld.name, ld))
    o.location = pos
    o.rotation_euler = (Vector(tgt) - Vector(pos)).to_track_quat("-Z", "Y").to_euler()


def partners(rb, spirit_kind, scol, fcol, tt):
    sp = S.spirit(spirit_kind, scol, tt, name=rb["root"].name + "_sp")
    sp.parent = rb["perch"][0]
    sp.location = (-0.02, 0.0, 0.06 if S.KINDS[spirit_kind][0] == "quad" else 0.14)
    sp.rotation_euler = (0, 0, math.radians(200))
    sp.scale = (0.12, 0.12, 0.12) if S.KINDS[spirit_kind][0] == "quad" else (0.09, 0.09, 0.09)
    fy = S.fairy(rb["root"].name + "_fy", fcol, tt, sitting=True)
    fy.parent = rb["perch"][1]
    fy.location = (0.01, -0.02, -0.035)
    fy.rotation_euler = (0, 0, math.radians(-15))
    fy.scale = (0.22, 0.22, 0.22)


if shot == "hero":
    rb = B.bot("max", (0.15, 0.7, 1.0))
    bp = Vector((pts[30][0] + 0.2, pts[30][1], pts[30][2]))
    rb["root"].location = bp
    rb["root"].rotation_euler.z = math.radians(-18)
    rb["root"].scale = (1.3, 1.3, 1.3)
    B.pose(rb, t, walk=0.0, wave=1.0, look=(0.15, 0.05), seed=0.3, tilt=0.06)
    partners(rb, "fox", (1.0, 0.5, 0.15), (1.0, 0.45, 0.8), t)
    # other bots further down the path (soft in the background)
    for i, (k, a) in enumerate([(60, (1.0, 0.55, 0.2)), (78, (0.5, 1.0, 0.5)), (95, (0.9, 0.45, 1.0))]):
        o = B.bot(f"bg{i}", a)
        o["root"].location = pts[k]
        o["root"].rotation_euler.z = math.radians(180 + 20 * (i - 1))
        o["root"].scale = (1.3, 1.3, 1.3)
        B.pose(o, t + i, walk=1.0, seed=i)
    eye = bp + Vector((-1.4, -7.6, 0.95))
    tgt = bp + Vector((0.25, 0, 0.98))
    cam = W.cam_obj(eye, tgt, lens=80)
    cam.data.dof.use_dof = True
    cam.data.dof.focus_distance = (tgt - eye).length
    cam.data.dof.aperture_fstop = 1.4
    light(key, bp + Vector((-2.2, -2.2, 2.2)), bp + Vector((0, 0, 1.0)))
    light(fill, bp + Vector((2.5, -1.5, 1.2)), bp + Vector((0, 0, 1.0)))
elif shot == "trio":
    eye = Vector((pts[8][0] - 1.6, pts[8][1] - 2.0, pts[8][2] + 1.4))
    for i, (k, a, kind, sc_, fc) in enumerate([(26, (0.15, 0.7, 1.0), "whale", (0.45, 0.88, 1.0), (1.0, 0.55, 0.85)),
                                               (31, (1.0, 0.55, 0.2), "phoenix", (1.0, 0.6, 0.25), (0.5, 0.9, 1.0)),
                                               (36, (0.5, 1.0, 0.5), "hare", (0.7, 1.0, 0.7), (1.0, 0.85, 0.4))]):
        o = B.bot(f"bot{i}", a)
        px = pts[k]
        o["root"].location = (px[0] + (i - 1) * 0.7, px[1], px[2])
        o["root"].rotation_euler.z = math.radians(195 - 15 * i)
        o["root"].scale = (1.3, 1.3, 1.3)
        B.pose(o, t + i * 0.37, walk=1.0, seed=i * 2.1)
        partners(o, kind, sc_, fc, t + i)
    tgt = Vector(pts[31]) + Vector((0, 0, 1.0))
    cam = W.cam_obj(eye, tgt, lens=35)
    cam.data.dof.use_dof = True
    cam.data.dof.focus_distance = (tgt - eye).length
    cam.data.dof.aperture_fstop = 3.2
    light(key, eye + Vector((-2, 1, 2.5)), tgt)
    light(fill, eye + Vector((3, 2, 0.5)), tgt)

sc.render.filepath = str(out / f"{shot}_{t:05.2f}.png")
bpy.ops.render.render(write_still=True)
