"""Long-video scene stills in the approved sky garden (scenes 1-6 etc.). Based on sky_garden.py.

blender -b --factory-startup --python scenes_garden.py -- <out_dir> --scene N [--pct N] [--samples N]

MoonSpirit Garden, sky-garden version (owner's reference image, 2026-12-28).

Golden-hour fantasy world above a sea of clouds: curved white garden terraces, floating islands with
waterfalls, a turquoise lagoon with a stone bridge, glass dome gardens, silver crystal towers, a low sun.
Cute floating bots (each with its own eye/chest colour) live freely: watering flowers, chatting with
hologram bubbles, flying on little wings, gliding. Glowing see-through fairies and spirits roam the sky.

blender -b --factory-startup --python sky_garden.py -- <out_dir> <t0> <t1> <fps> [--pct N] [--samples N]
"""
import math
import os
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import bmesh
import bpy
from mathutils import Matrix, Vector, noise

import spirit_world as W
import spirits3d as S
import bots3d as B

argv = sys.argv[sys.argv.index("--") + 1:]
opts = {}
SHOT = "wide"
if "--shot" in argv:
    i = argv.index("--shot")
    SHOT = argv[i + 1]
    argv = argv[:i] + argv[i + 2:]
for key in ("--pct", "--samples", "--f0", "--f1"):
    if key in argv:
        i = argv.index(key)
        opts[key] = int(argv[i + 1])
        argv = argv[:i] + argv[i + 2:]
SCENE = 1
if "--scene" in argv:
    i = argv.index("--scene")
    SCENE = int(argv[i + 1])
    argv = argv[:i] + argv[i + 2:]
NFR = 0
if "--frames" in argv:
    i = argv.index("--frames")
    NFR = int(argv[i + 1])
    argv = argv[:i] + argv[i + 2:]
ANIM_KEEP = False
LOOK = "golden"
if "--look" in argv:
    i = argv.index("--look")
    LOOK = argv[i + 1]
    argv = argv[:i] + argv[i + 2:]
out = Path(argv[0])
T0, T1, FPS = 1.0, 1.0, 30.0
SKY = SCENE in (1, 5, 23, 30, 32)          # scenes that get spirits and fairies flying in the sky
if SCENE == 3:
    SHOT = "close"
pct = opts.get("--pct", 50)
out.mkdir(parents=True, exist_ok=True)

W.SUN_EL, W.SUN_ROT = math.radians(7.5), math.radians(-38)
W.SUN_DISC = True
W.SKY_STR = 0.34
W.CLOUD_COL = (1.7, 1.15, 0.85)
W.HAZE_COL = (1.0, 0.78, 0.55)
W.HAZE_DENS = 0.0011
if LOOK == "vivid":                      # clearer, richer golden light
    W.SUN_EL = math.radians(9.0)
    W.SKY_STR = 0.5
    W.CLOUD_COL = (1.55, 1.3, 1.1)
    W.HAZE_COL = (0.95, 0.85, 0.75)
    W.HAZE_DENS *= 0.5
sc = W.setup(pct, opts.get("--samples", 32))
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
rr = random.Random(12)
tree_coll, leaf_m = W.tree_sources()   # flowers/hedges reuse its leaf materials
import detail3d as D
tree_coll, _hd_leaves = D.hd_trees()

# ------------------------------------------------------------------ materials
white = W.pbr("terrace", (0.92, 0.9, 0.87), 0.22, coat=0.6)
rock = D.rock_mat()
grass = D.ground_mat()
moss = D.ground_mat("moss_hd")
chrome = W.pbr("chrome", (0.86, 0.9, 0.95), 0.07, metal=1.0)
glassm = W.crystal_mat()


def lagoon_mat():
    m, nt, o = W.new_mat("lagoon")
    p = nt.nodes.new("ShaderNodeBsdfPrincipled")
    p.inputs["Base Color"].default_value = (0.0, 0.42, 0.5, 1)
    p.inputs["Roughness"].default_value = 0.03
    p.inputs["Subsurface Weight"].default_value = 0.0
    p.inputs["Emission Color"].default_value = (0.0, 0.55, 0.6, 1)
    p.inputs["Emission Strength"].default_value = 0.25
    geo = nt.nodes.new("ShaderNodeNewGeometry")
    nz = nt.nodes.new("ShaderNodeTexNoise")
    nz.inputs["Scale"].default_value = 0.6
    nz.inputs["Detail"].default_value = 5
    nz.name = "ripple"
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.name = "ripmap"
    nt.links.new(geo.outputs["Position"], mp.inputs[0])
    nt.links.new(mp.outputs[0], nz.inputs["Vector"])
    b = nt.nodes.new("ShaderNodeBump")
    b.inputs["Strength"].default_value = 0.05
    nt.links.new(nz.outputs["Fac"], b.inputs["Height"])
    nt.links.new(b.outputs[0], p.inputs["Normal"])
    nt.links.new(p.outputs[0], o.inputs[0])
    return m


water = lagoon_mat()


def falls_mat():
    m, nt, o = W.new_mat("falls")
    m.surface_render_method = "BLENDED"
    p = nt.nodes.new("ShaderNodeBsdfPrincipled")
    p.inputs["Base Color"].default_value = (0.95, 0.97, 1.0, 1)
    p.inputs["Roughness"].default_value = 0.15
    p.inputs["Emission Color"].default_value = (1.0, 0.9, 0.75, 1)
    p.inputs["Emission Strength"].default_value = 1.2
    tc = nt.nodes.new("ShaderNodeTexCoord")
    nz = nt.nodes.new("ShaderNodeTexNoise")
    nz.inputs["Scale"].default_value = 1.2
    nz.inputs["Detail"].default_value = 8
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.name = "flow"
    mp.inputs["Scale"].default_value = (1, 1, 0.12)
    nt.links.new(tc.outputs["Object"], mp.inputs[0])
    nt.links.new(mp.outputs[0], nz.inputs["Vector"])
    wv = nt.nodes.new("ShaderNodeTexWave")          # vertical water streaks
    wv.wave_type = "BANDS"
    wv.bands_direction = "X"
    wv.inputs["Scale"].default_value = 0.9
    wv.inputs["Distortion"].default_value = 3.0
    wv.inputs["Detail"].default_value = 4
    nt.links.new(mp.outputs[0], wv.inputs["Vector"])
    a = W.math_n(nt, "MULTIPLY", W.math_n(nt, "POWER", wv.outputs["Fac"], 2.0), W.math_n(nt, "POWER", nz.outputs["Fac"], 0.8))
    a = W.math_n(nt, "MULTIPLY", a, 1.1, clamp=True)
    nt.links.new(a, p.inputs["Alpha"])
    nt.links.new(p.outputs[0], o.inputs[0])
    return m


falls = falls_mat()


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


# ------------------------------------------------------------------ geometry helpers
def cloud_sea():
    verts, faces = [], []
    n = 260
    for j in range(n + 1):
        for i in range(n + 1):
            x = -3000 + 6000 * i / n
            y = -600 + 4200 * j / n
            h = 0.0
            for oc, amp in ((180, 28), (70, 12), (25, 4)):
                h += amp * max(0.0, noise.noise(Vector((x / oc, y / oc, 1.3))) + 0.25)
            verts.append((x, y, -40 + h))
    for j in range(n):
        for i in range(n):
            a = j * (n + 1) + i
            faces.append((a, a + 1, a + n + 2, a + n + 1))
    W.mesh_obj("cloudsea", verts, faces, cloud_mat())


def isle(name, c, r, depth, trees=40, top_mat=None, falls_at=(), lagoon=0.0, seed=1, vines=True):
    """Floating island: rocky cone underside, grassy top, trees, optional lagoon and waterfalls."""
    c = Vector(c)
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=64, radius1=r, radius2=r * 0.05, depth=depth,
                          matrix=Matrix.Translation((0, 0, -depth / 2)) @ Matrix.Rotation(math.pi, 4, "X"))
    bmesh.ops.subdivide_edges(bm, edges=bm.edges[:], cuts=5, use_grid_fill=True)
    for v in bm.verts:
        if v.co.z < -0.5:
            k = 1 + 0.3 * noise.noise(v.co / (r * 0.3) + Vector((seed, 0, 0))) + 0.1 * noise.noise(v.co / (r * 0.08))
            v.co.x *= k
            v.co.y *= k
    ob = W.bm_obj(name + "_rock", bm, rock)
    ob.location = c
    # moss lip hanging over the edge
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=64, radius1=r * 1.02, radius2=r * 0.98, depth=r * 0.08,
                          matrix=Matrix.Translation((0, 0, -r * 0.03)))
    for v in bm.verts:
        v.co.z += r * 0.03 * noise.noise(v.co / (r * 0.15))
    W.bm_obj(name + "_lip", bm, moss).location = c
    bm = bmesh.new()
    bmesh.ops.create_circle(bm, cap_ends=True, segments=64, radius=r * 1.0)
    bmesh.ops.subdivide_edges(bm, edges=bm.edges[:], cuts=3, use_grid_fill=True)
    for v in bm.verts:
        v.co.z = 0.02 * r + 0.02 * r * noise.noise(v.co / (r * 0.3))
    W.bm_obj(name + "_top", bm, top_mat or grass).location = c
    if lagoon:
        bm = bmesh.new()
        bmesh.ops.create_circle(bm, cap_ends=True, segments=64, radius=r * lagoon)
        W.bm_obj(name + "_water", bm, water).location = c + Vector((0, 0, 0.035 * r))
    pts, ix, scl, rz = [], [], [], []
    for k in range(trees):
        a = rr.uniform(0, 6.283)
        d = rr.uniform(max(lagoon * 1.05, 0.55), 0.95) * r if r > 25 else rr.uniform(0, 0.9) * r
        pts.append(tuple(c + Vector((math.cos(a) * d, math.sin(a) * d, 0.025 * r))))
        ix.append(rr.choice([0, 1, 2, 5, 5, 4]))
        scl.append(rr.uniform(0.45, 0.8) * min(1.0, max(0.3, r / 40)))
        rz.append(rr.uniform(0, 6.3))
    W.instancer(name + "_trees", pts, tree_coll, ix, scl, rz)
    # hanging vines under the lip
    vp, vi, vs, vr = [], [], [], []
    for k in range(int(r * 1.2) if vines else 0):
        a = rr.uniform(0, 6.283)
        vp.append(tuple(c + Vector((math.cos(a) * r * 0.98, math.sin(a) * r * 0.98, -r * rr.uniform(0.05, 0.2)))))
        vi.append(5)
        vs.append(rr.uniform(0.4, 0.9) * max(0.4, r / 40))
        vr.append(a)
    if vp:
        W.instancer(name + "_vines", vp, tree_coll, vi, vs, vr)
    for a in falls_at:
        p = c + Vector((math.cos(a) * r * 1.0, math.sin(a) * r * 1.0, 0.03 * r))
        out_d = Vector((math.cos(a), math.sin(a), 0))
        side = Vector((-out_d.y, out_d.x, 0))
        verts, faces = [], []
        drop = c.z + 40
        for j in range(48):
            u = j / 47
            z = p.z - u * drop
            push = out_d * (r * 0.02 + 6 * math.sqrt(u) * min(1, r / 30))
            wdt = r * 0.06 * (1 + 1.5 * u)
            q = p + push + Vector((0, 0, z - p.z))
            verts += [tuple(q - side * wdt), tuple(q + side * wdt)]
            if j:
                k = 2 * (j - 1)
                faces.append((k, k + 1, k + 3, k + 2))
        W.mesh_obj(name + "_fall", verts, faces, falls)
    return c


def terrace(name, centre, r_in, r_out, a0, a1, z, thick=0.45):
    """Curved white garden walkway (ring sector, rounded rim) with a planter bed on the inside."""
    verts, faces = [], []
    n = 90
    prof = []
    for k in range(12):
        ang = k / 12 * 2 * math.pi
        px = math.cos(ang)
        pz = math.sin(ang)
        prof.append((math.copysign(abs(px) ** 0.35, px), math.copysign(abs(pz) ** 0.35, pz)))
    rm, hw = (r_in + r_out) / 2, (r_out - r_in) / 2
    for i in range(n + 1):
        a = a0 + (a1 - a0) * i / n
        ca, sa = math.cos(a), math.sin(a)
        for px, pz in prof:
            rad = rm + px * hw
            verts.append((centre[0] + ca * rad, centre[1] + sa * rad, z + pz * thick / 2))
    m = len(prof)
    for i in range(n):
        for k in range(m):
            a, b = i * m + k, i * m + (k + 1) % m
            faces.append((a, b, b + m, a + m))
    W.mesh_obj(name, verts, faces, white)
    # glowing trim line on the outer edge
    verts, faces = [], []
    for i in range(n + 1):
        a = a0 + (a1 - a0) * i / n
        ca, sa = math.cos(a), math.sin(a)
        for d in (r_out - 0.02, r_out + 0.03):
            verts.append((centre[0] + ca * d, centre[1] + sa * d, z + thick / 2 - 0.08))
        if i:
            k = 2 * (i - 1)
            faces.append((k, k + 1, k + 3, k + 2))
    W.mesh_obj(name + "_trim", verts, faces, W.emit_mat("trim", (0.4, 0.9, 1.0), 6.0), smooth=False)


def flower_src():
    coll = W.src_coll("flowers")
    stem = W.pbr("stem", (0.07, 0.25, 0.04), 0.6)
    cols = [(1.0, 0.42, 0.08), (0.95, 0.12, 0.35), (1.0, 0.8, 0.1), (0.98, 0.95, 0.9), (0.55, 0.25, 0.9), (1.0, 0.5, 0.6)]
    for ci, col in enumerate(cols):
        pet = W.pbr(f"pet{ci}", col, 0.45, spec=0.3)
        pet.node_tree.nodes["Principled BSDF"].inputs["Subsurface Weight"].default_value = 0.3
        ctr = W.pbr(f"ctr{ci}", (0.9, 0.6, 0.05), 0.6)
        bm = bmesh.new()
        heads = []
        for f in range(3):
            hx, hy = rr.uniform(-0.08, 0.08), rr.uniform(-0.08, 0.08)
            hz = rr.uniform(0.16, 0.3)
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
                    v.co = Matrix.Rotation(a, 3, "Z") @ lv + Vector((hx, hy, hz))
        npet = len(bm.faces)
        for hx, hy, hz in heads:
            bmesh.ops.create_uvsphere(bm, u_segments=10, v_segments=6, radius=0.013, matrix=Matrix.Translation((hx, hy, hz + 0.004)))
        bm.faces.ensure_lookup_table()
        for i, f in enumerate(bm.faces):
            f.material_index = 0 if i < nst else 1 if i < npet else 2
        W.bm_obj(f"fl{ci}", bm, [stem, pet, ctr], coll=coll)
    bm = bmesh.new()
    for k in range(9):
        a = k / 9 * 6.283 + rr.uniform(-0.2, 0.2)
        mm = bmesh.ops.create_uvsphere(bm, u_segments=10, v_segments=6, radius=1.0)
        for v in mm["verts"]:
            lv = Vector((v.co.x * 0.035, v.co.y * 0.11, v.co.z * 0.006))
            lv = Matrix.Rotation(-0.7, 3, "X") @ (lv + Vector((0, 0.1, 0)))
            v.co = Matrix.Rotation(a, 3, "Z") @ lv + Vector((0, 0, 0.05))
    W.bm_obj("leafy", bm, bpy.data.materials["leaf3"], coll=coll)
    bm = bmesh.new()
    for k in range(4):
        W.blob(bm, Vector((rr.uniform(-0.15, 0.15), rr.uniform(-0.15, 0.15), 0.18 + rr.uniform(0, 0.1))), rr.uniform(0.16, 0.24), k + 90)
    W.bm_obj("shrub", bm, bpy.data.materials["leaf1"], coll=coll)
    return coll


FL = flower_src()


def bed(name, centre, r0, r1, a0, a1, z, n):
    """Flower bed in a ring sector (soil + dense flowers in colour drifts + shrubs)."""
    soil = W.pbr("soil", (0.12, 0.08, 0.05), 0.95)
    verts, faces = [], []
    m = 40
    for i in range(m + 1):
        a = a0 + (a1 - a0) * i / m
        for rad in (r0, r1):
            verts.append((centre[0] + math.cos(a) * rad, centre[1] + math.sin(a) * rad, z))
        if i:
            k = 2 * (i - 1)
            faces.append((k, k + 1, k + 3, k + 2))
    W.mesh_obj(name + "_soil", verts, faces, soil)
    pts, ix, scl, rz = [], [], [], []
    for k in range(n):
        a = rr.uniform(a0, a1)
        rad = rr.uniform(r0, r1)
        px, py = centre[0] + math.cos(a) * rad, centre[1] + math.sin(a) * rad
        drift = int((noise.noise(Vector((px / 1.6, py / 1.6, 7.0))) + 1.0) * 4.5 + 6) % 6
        pts.append((px, py, z))
        q = rr.random()
        ix.append(drift if q < 0.86 else 6 if q < 0.995 else 7)
        scl.append(rr.uniform(1.1, 1.7) * (0.45 if ix[-1] == 7 else 1.0))
        rz.append(rr.uniform(0, 6.3))
    W.instancer(name + "_fl", pts, FL, ix, scl, rz)


def dome(name, c, r):
    c = Vector(c)
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=48, v_segments=24, radius=r)
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if v.co.z < -0.01], context="VERTS")
    W.bm_obj(name, bm, glassm).location = c
    bm = bmesh.new()
    for k in range(12):
        a = k / 12 * math.pi
        for v in range(40):
            pass
    ring = bmesh.new()
    bmesh.ops.create_cone(ring, cap_ends=True, segments=48, radius1=r * 1.04, radius2=r * 1.04, depth=r * 0.06)
    W.bm_obj(name + "_ring", ring, chrome).location = c
    pts, ix, scl, rz = [], [], [], []
    for k in range(int(r * 4)):
        a = rr.uniform(0, 6.283)
        d = rr.uniform(0, 0.8) * r
        pts.append(tuple(c + Vector((math.cos(a) * d, math.sin(a) * d, 0))))
        ix.append(rr.choice([0, 1, 5, 4]))
        scl.append(rr.uniform(0.25, 0.5) * r / 10)
        rz.append(rr.uniform(0, 6.3))
    W.instancer(name + "_plants", pts, tree_coll, ix, scl, rz)


def tower(bm, c, r, h, mi=0):
    """Silver-glass tower: slim cylinder, a few rings, pointed crown."""
    m = bmesh.ops.create_cone(bm, cap_ends=True, segments=24, radius1=r, radius2=r * 0.8, depth=h, matrix=Matrix.Translation(c + Vector((0, 0, h / 2))))
    m2 = bmesh.ops.create_cone(bm, cap_ends=True, segments=24, radius1=r * 0.8, radius2=0.0, depth=r * 5, matrix=Matrix.Translation(c + Vector((0, 0, h + r * 2.5))))
    for f in {f for v in m["verts"] + m2["verts"] for f in v.link_faces}:
        f.material_index = mi


def bridge(name, p0, p1, z, rise):
    p0, p1 = Vector(p0), Vector(p1)
    d = (p1 - p0)
    side = Vector((-d.y, d.x, 0)).normalized()
    verts, faces = [], []
    n = 40
    stonem = W.pbr("bridge", (0.75, 0.72, 0.66), 0.6)
    for i in range(n + 1):
        u = i / n
        q = p0.lerp(p1, u)
        zz = z + rise * math.sin(u * math.pi)
        for s, dz in ((-1, 0), (1, 0), (1, -0.6), (-1, -0.6)):
            v = q + side * 1.6 * s
            verts.append((v.x, v.y, zz + dz))
        if i:
            a = 4 * (i - 1)
            for k in range(4):
                faces.append((a + k, a + (k + 1) % 4, a + 4 + (k + 1) % 4, a + 4 + k))
    W.mesh_obj(name, verts, faces, stonem, smooth=False)


# ------------------------------------------------------------------ world layout (camera looks +Y)
cloud_sea()
T_C = (4.0, 6.0)          # terrace ring centre
terrace("terrace_a", T_C, 9.0, 11.6, math.radians(200), math.radians(300), 10.3)
bed("bed_a", T_C, 6.2, 8.9, math.radians(200), math.radians(300), 10.45, 16000)
terrace("rim_a1", T_C, 8.85, 9.15, math.radians(200), math.radians(300), 10.55, 0.4)
terrace("rim_a2", T_C, 5.95, 6.25, math.radians(200), math.radians(300), 10.55, 0.4)
terrace("terrace_b", (24.0, 22.0), 6.5, 8.4, math.radians(150), math.radians(260), 7.5)
bed("bed_b", (24.0, 22.0), 4.0, 6.4, math.radians(150), math.radians(260), 7.65, 6000)
terrace("rim_b", (24.0, 22.0), 6.3, 6.6, math.radians(150), math.radians(260), 7.75, 0.4)
# the ground under the foreground terraces is a planted island
isle("home", (1.4, -1.0, 10.25), 9.0, 20.0, trees=0, top_mat=moss, falls_at=(math.radians(-150),), vines=False)
GT = D.grass_tuft_coll()
_gp, _gi, _gs, _gr = [], [], [], []
for _k in range(50000):
    _a = rr.uniform(0, 6.283)
    _d = 9.0 * math.sqrt(rr.random())
    x_, y_ = 1.4 + math.cos(_a) * _d, -1.0 + math.sin(_a) * _d
    dT = math.hypot(x_ - T_C[0], y_ - T_C[1])
    angT = math.degrees(math.atan2(y_ - T_C[1], x_ - T_C[0])) % 360
    if 5.9 < dT < 11.7 and 198 < angT < 302:
        continue
    _gp.append((x_, y_, 10.25 + 0.18))
    _gi.append(rr.randrange(3))
    _gs.append(rr.uniform(0.8, 1.5))
    _gr.append(rr.uniform(0, 6.3))
W.instancer("home_grass", _gp, GT, _gi, _gs, _gr)
isle("bedside", (24.0, 22.0, 7.4), 7.0, 14.0, trees=3, falls_at=(math.radians(-60),))
# lagoon island in the middle with a stone bridge and little islets
lag = isle("lagoon", (10.0, 140.0, -10.0), 60.0, 55.0, trees=90, lagoon=0.65, falls_at=(math.radians(-80), math.radians(-115), math.radians(-40)))
bridge("bridge", (-18, 116, 0), (38, 120, 0), -7.6, 5.0)
for k, (dx, dy, r) in enumerate([(-15, 20, 9), (25, -10, 6), (0, 40, 12)]):
    isle(f"islet{k}", (10 + dx * 0.7, 140 + dy * 0.7, -7.4), r * 0.7, r * 0.3, trees=int(r))
# big floating isles left and right with waterfalls
isle("left_isle", (-46.0, 48.0, 30.0), 22.0, 34.0, trees=40, falls_at=(math.radians(-60), math.radians(-20)))
dome("dome_l", (-50.0, 50.0, 30.5), 11.0)
isle("right_isle", (120.0, 160.0, 46.0), 30.0, 40.0, trees=60, falls_at=(math.radians(-120),))
dome("dome_r", (60.0, 62.0, 6.8), 9.0)
isle("dome_r_base", (60.0, 62.0, 6.6), 12.0, 16.0, trees=8, falls_at=(math.radians(-100),))
isle("far_isle1", (-160.0, 380.0, 70.0), 40.0, 55.0, trees=70, falls_at=(math.radians(-90),))
isle("far_isle2", (240.0, 520.0, 110.0), 46.0, 60.0, trees=70, falls_at=(math.radians(-100),))
isle("far_isle3", (60.0, 700.0, 30.0), 60.0, 50.0, trees=60)
# crystal city on a big island far behind the lagoon
city_c = Vector((20.0, 520.0, 0.0))
isle("city_isle", city_c, 170.0, 120.0, trees=200, falls_at=(math.radians(-70), math.radians(-110), math.radians(-150)))
bm = bmesh.new()
tower(bm, city_c + Vector((0, 0, 3)), 14, 300, 0)
for k in range(34):
    a = rr.uniform(0, 6.283)
    d = rr.uniform(20, 150)
    h = rr.uniform(40, 240) * (1 - d / 190)
    tower(bm, city_c + Vector((math.cos(a) * d, math.sin(a) * d * 0.8, 3)), rr.uniform(4, 10), h, rr.choice([0, 1]))
ct = W.bm_obj("city_towers", bm, [glassm, chrome], smooth=True)
# saucers
ufos = []
for i, c in enumerate([(0.3, 0.9, 1.0), (1.0, 0.6, 0.2)]):
    u = W.saucer(f"ufo{i}", c)
    u.scale = (0.8, 0.8, 0.8)
    ufos.append(u)

# ------------------------------------------------------------------ characters (each lives its own way)
GLOWS = dict(blue=(0.15, 0.6, 1.0), green=(0.25, 1.0, 0.35), purple=(0.65, 0.3, 1.0), pink=(1.0, 0.3, 0.7),
             orange=(1.0, 0.5, 0.1), cyan=(0.2, 1.0, 0.95), yellow=(1.0, 0.85, 0.15))
bots = {}
for nm, col, eyes in [("gardener", "blue", "round"), ("chat_a", "green", "happy"), ("chat_b", "pink", "round"),
                      ("glider", "purple", "tall"), ("flyer_a", "cyan", "wide"), ("flyer_b", "green", "round"),
                      ("napper", "orange", "happy"), ("greeter", "cyan", "round"), ("reader", "yellow", "tall"), ("islander", "purple", "round")]:
    bots[nm] = B.floater(nm, GLOWS[col], eyes)

# little wings for the flyers
wing_m = S.holo_mat((0.85, 1.0, 1.0), "botwing")
wings = {}
for nm in ("flyer_a", "flyer_b"):
    ws = []
    for s in (-1, 1):
        bm = bmesh.new()
        bmesh.ops.create_uvsphere(bm, u_segments=24, v_segments=12, radius=1.0)
        for v in bm.verts:
            v.co = Vector((v.co.x * 0.22 + s * 0.22, v.co.y * 0.01, v.co.z * 0.13 + 0.05))
        wo = W.bm_obj(f"{nm}_wing{s}", bm, wing_m)
        wo.parent = bots[nm]["body"]
        wo.location = (s * 0.1, 0.12, 0.08)
        ws.append((wo, s))
    wings[nm] = ws

# watering can for the gardener, held in the right hand
can_m = W.pbr("can", (0.2, 0.55, 0.9), 0.25, coat=0.8)
bm = bmesh.new()
bmesh.ops.create_cone(bm, cap_ends=True, segments=24, radius1=0.06, radius2=0.055, depth=0.1)
bmesh.ops.create_cone(bm, cap_ends=True, segments=10, radius1=0.012, radius2=0.018, depth=0.16,
                      matrix=Matrix.Translation((0, -0.1, 0.03)) @ Matrix.Rotation(math.radians(-60), 4, "X"))
can = W.bm_obj("can", bm, can_m)
can.parent = bots["gardener"]["arms"][1]["hand"]
can.location = (0, -0.03, -0.05)
drop_m = W.pbr("drop", (0.7, 0.9, 1.0), 0.02, emit=(0.6, 0.9, 1.0), emit_str=2.0)
drops = []
for k in range(26):
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=8, v_segments=5, radius=0.009)
    drops.append(W.bm_obj(f"drop{k}", bm, drop_m))

# hologram chat bubbles above the chatting pair
bub_m = S.holo_mat((0.4, 0.95, 1.0), "bubble")
icon_m = W.emit_mat("icon", (1.0, 0.35, 0.6), 12.0)
icon2_m = W.emit_mat("icon2", (0.4, 1.0, 0.5), 12.0)
bubbles = []
for k, im in enumerate((icon_m, icon2_m)):
    bm = B.superellipsoid(0.16, 0.01, 0.11, 3.2, 32)
    bo = W.bm_obj(f"bubble{k}", bm, bub_m)
    bm = bmesh.new()
    if k == 0:   # heart
        for s in (-1, 1):
            bmesh.ops.create_uvsphere(bm, u_segments=12, v_segments=8, radius=0.032, matrix=Matrix.Translation((s * 0.028, 0, 0.012)))
        bmesh.ops.create_cone(bm, cap_ends=True, segments=4, radius1=0.05, radius2=0.0, depth=0.07,
                              matrix=Matrix.Translation((0, 0, -0.03)) @ Matrix.Rotation(math.pi, 4, "X") @ Matrix.Diagonal((1, 0.3, 1, 1)))
    else:        # leaf
        mm = bmesh.ops.create_uvsphere(bm, u_segments=12, v_segments=8, radius=1.0)
        for v in mm["verts"]:
            v.co = Matrix.Rotation(0.7, 3, "Y") @ Vector((v.co.x * 0.03, v.co.y * 0.01, v.co.z * 0.065))
    io = W.bm_obj(f"icon{k}", bm, im)
    io.parent = bo
    io.location = (0, -0.015, 0)
    bubbles.append(bo)

# fairies (glowing, see-through, about bot size) and sky spirits
FAIRY_COLS = [(0.45, 0.9, 1.0), (1.0, 0.45, 0.85), (0.7, 0.45, 1.0), (1.0, 0.8, 0.35)]

# ------------------------------------------------------------------ camera
cam = W.cam_obj(Vector((-3.0, -13.0, 14.5)), Vector((14, 120, -4)), lens=22)
cam.data.dof.use_dof = True
cam.data.dof.aperture_fstop = 5.6


def place(rb, pos, yaw):
    rb["root"].location = pos
    rb["root"].rotation_euler.z = yaw


def ring_pt(c, r, a, z):
    return Vector((c[0] + math.cos(a) * r, c[1] + math.sin(a) * r, z))


def face_yaw(frm, to):
    d = Vector(to) - Vector(frm)
    return math.atan2(d.y, d.x) + math.pi / 2     # bots face -Y in rest pose


import anim_core as _ACL
AC_lang = _ACL.lang
LOOPT = None
if os.environ.get("LOOP"):                      # LOOP="a,C": from frame a everything that flies repeats every C frames
    _la, _lc = (int(v) for v in os.environ["LOOP"].split(","))
    LOOPT = (T0 + _la / FPS, _lc / FPS)
    _ACL.LOOP = LOOPT


def ufo_update(t):
    for uo, p_, v_, zb, fz in ((ufos[0], (-80, 260, 70), (9, 2, 0), 2, 1.0), (ufos[1], (150, 330, 95), (-6, 0, 0), 2, 0.7)):
        P, V = Vector(p_), Vector(v_)
        if LOOPT is None or t < LOOPT[0]:
            q = P + V * t
        else:                                       # loop: same speed and heading, on a wide circle that closes once per cycle
            ta, cs = LOOPT
            om = 2 * math.pi / cs
            r = V.length / om
            vh = V.normalized()
            nn = Vector((-vh.y, vh.x, 0))
            q = P + V * ta + (vh * math.sin(om * (t - ta)) + nn * (1 - math.cos(om * (t - ta)))) * r
        q.z += zb * math.sin(AC_lang(t, fz))
        uo.location = q
    for k, uo in enumerate(ufos):
        uo.rotation_euler = (0.06, 0.04, AC_lang(t, 0.8) + k)


def drops_update(t):
    sp = can.matrix_world @ Vector((0, -0.18, -0.06))
    vel = (can.matrix_world.to_3x3() @ Vector((0, -1, -0.6))).normalized() * 1.2
    for k, dr in enumerate(drops):
        ph = ((AC_lang(t, 2 * math.pi * 1.8) / (2 * math.pi) + k / len(drops)) % 1.0) * 0.55
        dr.location = sp + vel * ph + Vector((0.02 * math.sin(k * 7), 0.02 * math.cos(k * 5), -4.9 * ph * ph))


def frame(t):
    # camera: slow, smooth glide forward and to the right with a gentle rise
    u = (t - T0) / max(1e-6, (T1 - T0))
    e = 0.5 - 0.5 * math.cos(math.pi * min(1, max(0, u)))
    eye = Vector((-3.0 + 3.0 * e, -13.0 + 2.5 * e, 14.5 + 0.4 * e))
    tgt = Vector((14 + 6 * e, 120, -4))
    cam.data.lens = 22
    cam.data.dof.aperture_fstop = 5.6
    if SHOT == "close":       # low and close over the flower bed: gardener, fox kit, bunny, fairy
        gpz = ring_pt(T_C, 8.0, math.radians(232), 10.45)
        eye = gpz + Vector((-2.4 + 0.3 * e, -2.9 + 0.2 * e, 1.2))
        tgt = gpz + Vector((0.2, 0.1, 0.8))
        cam.data.lens = 40
        cam.data.dof.aperture_fstop = 2.0
    cam.location = eye
    cam.rotation_euler = (tgt - eye).to_track_quat("-Z", "Y").to_euler()
    cam.data.dof.focus_distance = 14.0 if SHOT != "close" else (tgt - eye).length

    # gardener: hovers over the bed, tilting the can, drifting slowly along it
    g = bots["gardener"]
    ga = math.radians(232) + _ACL.lterm(t, 0.06, 0.4, 0.0, math.sin)
    gp = ring_pt(T_C, 8.0, ga, 10.45)
    place(g, gp, face_yaw(gp, cam.location) + (0.45 if SHOT == "close" else 1.0))
    B.float_pose(g, t, seed=0.2, lean=(0.25, 0.0), look=(0.0, -0.3), arms=[None, (1.1 + 0.15 * math.sin(t * 1.5), 0.15)], height=0.45)
    g["root"].scale = (1.25, 1.25, 1.25)
    bpy.context.view_layer.update()
    drops_update(t)
    # two friends chatting on the far terrace, gesturing and tilting heads
    ca, cb = bots["chat_a"], bots["chat_b"]
    pa = ring_pt((24.0, 22.0), 7.4, math.radians(196), 7.7)
    pb = ring_pt((24.0, 22.0), 7.4, math.radians(206), 7.7)
    place(ca, pa, face_yaw(pa, pb) + 0.5)
    place(cb, pb, face_yaw(pb, pa) - 0.5)
    talk_a = max(0.0, math.sin(t * 1.2))
    talk_b = max(0.0, -math.sin(t * 1.2))
    B.float_pose(ca, t, seed=1.0, arms=[None, (0.6 + 0.6 * talk_a * (0.5 + 0.5 * math.sin(t * 7)), 0.3)], tilt=0.18 * talk_b, height=0.4)
    B.float_pose(cb, t, seed=2.0, arms=[(0.5 + 0.6 * talk_b * (0.5 + 0.5 * math.sin(t * 6)), 0.3), None], tilt=-0.18 * talk_a, height=0.4)
    for o in (ca, cb):
        o["root"].scale = (1.25, 1.25, 1.25)
    for k, (bo, who, amt) in enumerate(((bubbles[0], pa, talk_a), (bubbles[1], pb, talk_b))):
        bo.location = Vector(who) + Vector((0, 0, 1.75 + 0.05 * math.sin(t * 2 + k)))
        bo.rotation_euler.z = face_yaw(bo.location, cam.location)
        s = 0.2 + 1.0 * min(1.0, amt * 2.5)
        bo.scale = (s, s, s)
    # glider: drifts lazily in a loop over the lagoon edge, looking around
    gl = bots["glider"]
    a = t * 0.25
    LT = _ACL.lterm
    gp = Vector((9 + LT(t, 6, 0.25, 0, math.cos), 34 + LT(t, 5, 0.325, 0, math.sin), 8.5 + LT(t, 0.4, 0.5, 0, math.sin)))
    nxt = Vector((9 + LT(t + 0.2, 6, 0.25, 0, math.cos), 34 + LT(t + 0.2, 5, 0.325, 0, math.sin), 8.5))
    place(gl, gp, face_yaw(gp, nxt))
    B.float_pose(gl, t, seed=3.0, lean=(0.15, 0.12 * math.sin(AC_lang(t, 0.25))), look=(0.5 * math.sin(AC_lang(t, 0.7)), 0.1), height=0.0)
    gl["root"].scale = (1.3, 1.3, 1.3)
    # flyers: little wings, playful loops in the sky
    for k, nm in enumerate(("flyer_a", "flyer_b")):
        f = bots[nm]
        w_ = 0.35 + 0.1 * k
        a = t * w_ + k * 2.5
        c0 = Vector((-6 + 30 * k, 26 + 20 * k, 14 + 4 * k))
        LT = _ACL.lterm
        fp = c0 + Vector((LT(t, 7, w_, k * 2.5, math.cos), LT(t, 4, w_, k * 2.5, math.sin), LT(t, 1.5, 2 * w_, k * 5.0, math.sin)))
        fn = c0 + Vector((LT(t + 0.1, 7, w_, k * 2.5, math.cos), LT(t + 0.1, 4, w_, k * 2.5, math.sin), LT(t + 0.1, 1.5, 2 * w_, k * 5.0, math.sin)))
        place(f, fp, face_yaw(fp, fn))
        B.float_pose(f, t, seed=4 + k, lean=(0.3, 0.25 * math.cos(AC_lang(t, w_) + k * 2.5)), arms=[(0.6, 1.2), (0.6, 1.2)], height=0.0)
        f["root"].scale = (1.3, 1.3, 1.3)
        for wo, s in wings[nm]:
            wo.rotation_euler = (0, s * 0.6 * math.sin(AC_lang(t, 2 * math.pi * 3) + k), 0)
    # napper: dozing on the terrace edge, slow breathing bob
    nb = bots["napper"]
    npos = ring_pt(T_C, 10.3, math.radians(282), 10.55)
    place(nb, npos, face_yaw(npos, cam.location) + 0.4)
    B.float_pose(nb, t * 0.5, seed=5, bob=0.4, look=(0.0, 0.25), tilt=0.25, height=0.22, arms=[(0.1, 0.1), (0.1, 0.1)])
    nb["root"].scale = (1.25, 1.25, 1.25)
    # greeter: floats up close and waves hello at the viewer
    gr = bots["greeter"]
    gpos = ring_pt(T_C, 10.0, math.radians(248), 10.75) + Vector((0, 0, 0.1 * math.sin(t * 0.8)))
    place(gr, gpos, face_yaw(gpos, cam.location) - 0.25)
    wave = 0.5 + 0.5 * math.sin(t * 1.1)
    B.float_pose(gr, t, seed=8, arms=[None, (0.3, 1.6 + 0.9 * wave + 0.25 * math.sin(t * 8))], tilt=0.12 * math.sin(t * 1.3), height=0.35)
    gr["root"].scale = (1.3, 1.3, 1.3)
    # reader: sits by the dome looking at a hologram page
    rd = bots["reader"]
    rpos = Vector((52.0, 60.0, 6.95))
    place(rd, rpos, face_yaw(rpos, cam.location))
    B.float_pose(rd, t, seed=6, look=(0.0, -0.2), arms=[(1.0, 0.2), (1.0, 0.2)], height=0.25)
    rd["root"].scale = (1.6, 1.6, 1.6)
    # islander: waves from the left floating island
    il = bots["islander"]
    ipos = Vector((-38.0, 40.0, 31.3))
    place(il, ipos, face_yaw(ipos, cam.location))
    B.float_pose(il, t, seed=7, arms=[None, (0.3, 2.4 + 0.3 * math.sin(t * 7))], height=0.3)
    il["root"].scale = (2.2, 2.2, 2.2)
    # saucers cruise between the islands
    ufo_update(t)
    # falls and lagoon flow
    if not os.environ.get("GARDEN_NOFLOW"):
        falls.node_tree.nodes["flow"].inputs["Location"].default_value = (0, 0, t * 6.0)
        water.node_tree.nodes["ripmap"].inputs["Location"].default_value = (t * 0.3, t * 0.2, 0)
    if not ANIM_KEEP:
        for o in [o for o in bpy.data.objects if o.get("kind")]:
            bpy.data.objects.remove(o)
    scene_extra(t)


def sky_spirits(t, n_fairy=4, n_chibi=2):
    """Small glowing fairies and spirits flying in the upper part of the view (never on the ground)."""
    cam_m = cam.matrix_world
    fwd = (cam_m.to_3x3() @ Vector((0, 0, -1))).normalized()
    right = (cam_m.to_3x3() @ Vector((1, 0, 0))).normalized()
    up = (cam_m.to_3x3() @ Vector((0, 1, 0))).normalized()
    rr_ = random.Random(SCENE * 7)
    for k in range(n_fairy + n_chibi):
        d = rr_.uniform(7, 16)
        sx = rr_.uniform(-0.75, 0.75)
        sy = rr_.uniform(0.18, 0.42)
        a = t * 0.6 + k * 1.3
        p = cam.location + fwd * d + right * (sx * d * 0.55 + 0.4 * math.cos(a)) + up * (sy * d * 0.55 + 0.25 * math.sin(a * 1.7))
        pn = p + right * (-math.sin(a)) + up * 0.1 * math.cos(a)
        if k < n_fairy:
            fy = S.fairy(f"skyfairy{k}", FAIRY_COLS[k % 4], t + k, sitting=False)
            fy.location = p
            fy.rotation_euler = (0.25, 0, face_yaw(p, pn))
            fy.scale = (0.8, 0.8, 0.8)
        else:
            kind = ["owl", "dragon", "owl"][k - n_fairy]
            so = S.chibi(kind, [(0.6, 0.8, 1.0), (0.5, 1.0, 0.7), (1.0, 0.7, 0.9)][k - n_fairy], t + k, name=f"skychibi{k}")
            so.location = p
            so.rotation_euler = (0, 0, face_yaw(p, pn))
            so.scale = (0.5, 0.5, 0.5)


def img_mat(key, path, strength=1.4, alpha=False):
    m = bpy.data.materials.new("img_" + key)
    m.use_nodes = True
    nt = m.node_tree
    for nd in list(nt.nodes):
        nt.nodes.remove(nd)
    out_ = nt.nodes.new("ShaderNodeOutputMaterial")
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = bpy.data.images.load(path)
    em = nt.nodes.new("ShaderNodeEmission")
    em.inputs["Strength"].default_value = strength
    nt.links.new(tex.outputs["Color"], em.inputs["Color"])
    if alpha:
        m.surface_render_method = "BLENDED"
        tr = nt.nodes.new("ShaderNodeBsdfTransparent")
        mx = nt.nodes.new("ShaderNodeMixShader")
        nt.links.new(tex.outputs["Alpha"], mx.inputs["Fac"])
        nt.links.new(tr.outputs[0], mx.inputs[1])
        nt.links.new(em.outputs[0], mx.inputs[2])
        nt.links.new(mx.outputs[0], out_.inputs[0])
    else:
        nt.links.new(em.outputs[0], out_.inputs[0])
    return m, tex.image


def holo_screen(name, path, centre, height, look_at, frame=True, alpha=False, strength=1.4):
    """Floating hologram screen showing an image, facing look_at, with a glowing cyan frame."""
    m, im = img_mat(name, path, strength, alpha)
    w = height * im.size[0] / max(1, im.size[1])
    me = bpy.data.meshes.new(name)
    me.from_pydata([(-w / 2, 0, -height / 2), (w / 2, 0, -height / 2), (w / 2, 0, height / 2), (-w / 2, 0, height / 2)], [], [(0, 1, 2, 3)])
    uv = me.uv_layers.new()
    for li, c in zip(me.loops, [(1, 0), (0, 0), (0, 1), (1, 1)]):
        uv.data[li.index].uv = c
    me.materials.append(m)
    o = W.link(bpy.data.objects.new(name, me))
    o.location = centre
    d = Vector(look_at) - Vector(centre)
    o.rotation_euler = (0, 0, math.atan2(d.y, d.x) - math.pi / 2)
    o.rotation_euler.x = -math.atan2(d.z, math.hypot(d.x, d.y)) * 0.6
    if frame:
        fm = S.holo_mat((0.35, 0.95, 1.0), "screenframe")
        bm = bmesh.new()
        pad = height * 0.05
        for (x0, z0, x1, z1) in [(-w / 2 - pad, height / 2, w / 2 + pad, height / 2 + pad), (-w / 2 - pad, -height / 2 - pad, w / 2 + pad, -height / 2),
                                 (-w / 2 - pad, -height / 2, -w / 2, height / 2), (w / 2, -height / 2, w / 2 + pad, height / 2)]:
            vs = [bm.verts.new(v) for v in [(x0, 0.002, z0), (x1, 0.002, z0), (x1, 0.002, z1), (x0, 0.002, z1)]]
            bm.faces.new(vs)
        fo = W.bm_obj(name + "_frame", bm, fm)
        fo.parent = o
        glow = bpy.data.lights.new(name + "_glow", "AREA")
        glow.energy, glow.size, glow.color = 40 * height, w, (0.6, 0.9, 1.0)
        lo = W.link(bpy.data.objects.new(name + "_glow", glow))
        lo.parent = o
        lo.location = (0, -0.3, 0)
        lo.rotation_euler = (-math.pi / 2, 0, 0)
    return o


ASSET = Path("D:/ytp-media/work/longvid/scene_assets")


def aim(eye, tgt, lens, fstop=5.6, focus=None):
    cam.location = Vector(eye)
    cam.rotation_euler = (Vector(tgt) - Vector(eye)).to_track_quat("-Z", "Y").to_euler()
    cam.data.lens = lens
    cam.data.dof.aperture_fstop = fstop
    cam.data.dof.focus_distance = focus or (Vector(tgt) - Vector(eye)).length


_built = {}


def scene_extra(t):
    gpz = ring_pt(T_C, 8.0, math.radians(232), 10.45)
    if SCENE == 1:
        pass                                            # the approved wide opening
    elif SCENE == 2:                                    # quick tour: the chatting pair on the far terrace and the dome
        aim((12.5, 11.0, 10.6), (19.0, 21.5, 8.6), 30, 4.0)
    elif SCENE == 3:                                    # flower garden + the Short on a floating screen
        eye = gpz + Vector((-2.4, -2.9, 1.2))
        tgt = gpz + Vector((0.2, 0.1, 0.8))
        aim(eye, tgt, 40, 2.8)
        if "s3" not in _built:
            fwd = (tgt - eye).normalized()
            right = Vector((fwd.y, -fwd.x, 0)).normalized()
            c = tgt + right * 1.2 + fwd * 1.3 + Vector((0, 0, 0.45))
            _built["s3"] = holo_screen("short_screen", str(ASSET / "short_card.png"), c, 1.3, eye, strength=2.2)
    elif SCENE == 4:                                    # greeter up close, waving
        gr = bots["greeter"]
        gp = gr["root"].location.copy()
        aim(gp + Vector((-1.2, -3.0, 0.75)), gp + Vector((0.55, 0.0, 0.55)), 38, 2.2)
        place(gr, gp, face_yaw(gp, cam.location) - 0.15)
        B.float_pose(gr, t, seed=8, arms=[(0.3, 2.3 + 0.25 * math.sin(t * 8)), None], tilt=0.12, height=0.35)
    elif SCENE == 5:                                    # channel page hologram over the lagoon, bots look up at it
        eye = Vector((0.5, -8.5, 12.4))
        aim(eye, (9.0, 60.0, 17.0), 24, 8.0, 20.0)
        if "s5" not in _built:
            _built["s5"] = holo_screen("channel_screen", str(ASSET / "channel.png"), (9.0, 48.0, 18.0), 22.0, eye, strength=3.2)
        spots = [(-1.0, -1.5), (1.2, -0.6), (3.3, -1.8), (-2.6, 0.2), (5.0, -0.2)]
        for (nm, (x, y)) in zip(("gardener", "chat_a", "chat_b", "napper", "greeter"), spots):
            rb = bots[nm]
            p = Vector((x, y, 10.6))
            place(rb, p, face_yaw(p, (9.0, 48.0, 18.0)))
            B.float_pose(rb, t + x, seed=x, look=(0.0, 0.45), arms=[None, (0.4 + 0.8 * (nm == "greeter"), 0.3)], height=0.35)
            rb["root"].scale = (1.3, 1.3, 1.3)
    elif SCENE == 6:                                    # saucers carry a glowing subscribe button and bell across the sky
        aim((-3.0, -13.0, 14.5), (10, 60, 14), 26, 8.0, 30.0)
        ufos[0].location = (-2.0, 40.0, 22.0)
        ufos[1].location = (16.0, 52.0, 24.0)
        for k, uo in enumerate(ufos):
            uo.scale = (0.55, 0.55, 0.55)
            uo.rotation_euler = (0.08, 0.05, AC_lang(t, 1.0) + k)
        if "s6" not in _built:
            _built["s6"] = [holo_screen("sub_btn", str(ASSET / "subscribe.png"), (-2.0, 40.0, 17.6), 3.2, cam.location, frame=False, alpha=True, strength=2.0),
                            holo_screen("bell", str(ASSET / "bell.png"), (16.0, 52.0, 19.4), 3.6, cam.location, frame=False, alpha=True, strength=2.2)]
            beam = S.holo_mat((0.6, 0.95, 1.0), "beam")
            for k, (x, y, z0, z1) in enumerate([(-2.0, 40.0, 21.3, 19.4), (16.0, 52.0, 23.3, 21.4)]):
                bm = bmesh.new()
                bmesh.ops.create_cone(bm, cap_ends=False, segments=32, radius1=1.6, radius2=0.5, depth=z0 - z1)
                W.bm_obj(f"beam{k}", bm, beam).location = (x, y, (z0 + z1) / 2)
    if SKY and not ANIM_KEEP:
        if SCENE == 1:
            S.flying_flock(cam, t, n_fairy=10, n_chibi=3, seed=11, dmin=8.0, dmax=17.0, size=0.6, y_lo=0.1, y_hi=0.9)
        else:
            S.flying_flock(cam, t, n_fairy=6, n_chibi=2, seed=SCENE * 7, dmin=8.0, dmax=17.0, size=0.6)


if os.environ.get("ANALYZE"):                   # ANALYZE="a0,a1,b0,b1,n": best loop start a / end b for the bots
    import json
    a0, a1, b0, b1, nb = (int(v) for v in os.environ["ANALYZE"].split(","))
    parts = []
    for rb in bots.values():
        st_ = [rb["root"]]
        while st_:
            o = st_.pop(); parts.append(o); st_ += list(o.children)
    pts = [Vector((0, 0, 0)), Vector((0.3, 0, 0)), Vector((0, 0.3, 0)), Vector((0, 0, 0.3))]
    frame(T0 + a0 / FPS)
    ANIM_KEEP = True
    AC_fly_ = __import__("anim_core")._fly
    parts += [o for o in bpy.data.objects if o.get("fly")] + list(ufos)
    S_ = {}
    for f in list(range(a0, a1 + 1)) + list(range(b0 + nb + 1, b1 + nb + 2)):
        frame(T0 + f / FPS)
        AC_fly_(T0 + f / FPS)
        bpy.context.view_layer.update()
        S_[f] = [list(o.matrix_world @ q) for o in parts for q in pts]
    from bpy_extras.object_utils import world_to_camera_view as _w2c
    vis = {}
    for f in (a0, (a0 + b1) // 2, b1):
        frame(T0 + f / FPS)
        bpy.context.view_layer.update()
        for bn, rb in bots.items():
            v = _w2c(sc, cam, rb["root"].matrix_world.translation)
            if 0 <= v.x <= 1 and 0 <= v.y <= 1 and v.z > 0:
                vis.setdefault(bn, []).append(f)
    print("ONSCREEN", vis, flush=True)
    json.dump({"n": nb, "S": S_, "names": [o.name for o in parts], "bot": [bn for bn, rb in bots.items() for _ in range(0)]}, open(str(out / ("analyze_s%d.json" % SCENE)), "w"))
    print("ANALYZE DONE", len(parts), flush=True)
    sys.exit(0)

if os.environ.get("BRIDGE"):                    # real 3D in-between frames: from frame A onward, gliding into frame B
    # BRIDGE="a,b,n": n frames that continue after frame a and arrive just before frame b. Every object's
    # transform (and the camera, waterfall and lagoon flow) blends from the a-trajectory to the b-trajectory
    # with a smooth ease, so the scene moves continuously; nothing is cross-faded.
    import time
    T1 = T0 + NFR / FPS                             # same camera timing as the animation render
    import anim_core as _AC
    AC_fly = _AC._fly
    a_, b_, n_ = (int(v) for v in os.environ["BRIDGE"].split(","))
    adir = out / f"anim_{SCENE:02d}_bridge_{a_}_{b_}"
    adir.mkdir(parents=True, exist_ok=True)
    sc.render.image_settings.file_format = "JPEG"
    sc.render.image_settings.quality = 95
    keepA = set()                                   # the watering bot stays on its own path (out of frame)
    stack = [bots["gardener"]["root"]]
    while stack:
        o = stack.pop()
        keepA.add(o.name)
        stack += list(o.children)
    keepA |= {d.name for d in drops} | {can.name}
    pathA = {bots[nm]["root"].name for nm in ("flyer_a", "flyer_b", "glider")}
    if SCENE != 4:                                  # only scene 4 hides the watering bot
        keepA = set()
    fliers = []                                     # fairies keep flying FORWARD along their own circles
    for o in bpy.data.objects:
        if o.get("fly"):
            fliers.append(o)

    def _fwd(v0, v1, nat, per):                     # end value = v1 + k*per, the forward one closest to the natural advance
        m = round((v0 + nat - v1) / per)
        e = v1 + m * per
        while e <= v0:
            e += per
        return e

    tS, tE = T0 + a_ / FPS, T0 + b_ / FPS
    dur = (n_ + 1) / FPS
    FLY = {}
    for o in fliers:
        w = o["spd"] / max(o["rad"], 0.1)
        a0, a1 = tS * w + o["ph"], tE * w + o["ph"]
        f0, f1 = tS * 2 * math.pi * 3.2, tE * 2 * math.pi * 3.2
        FLY[o.name] = (a0, _fwd(a0, a1, w * dur, 2 * math.pi), f0, _fwd(f0, f1, 2 * math.pi * 3.2 * dur, 2 * math.pi),
                       tS * 3.0, _fwd(tS * 3.0, tE * 3.0, 3.0 * dur, 2 * math.pi), w * dur)
    print("FLIERS", len(fliers), "speed ratios", [round((v[1] - v[0]) / v[6], 2) for v in FLY.values()], flush=True)

    def place_flier(o, u):
        a0, a1, f0, f1, w0, w1, _ = FLY[o.name]
        a = a0 + (a1 - a0) * u
        p0 = Vector(o["p0"]); d = Vector(o["dir"]); s_ = Vector(o["side"])
        o.location = p0 + (d * math.sin(a) + s_ * (math.cos(a) - 1.0)) * o["rad"] + Vector((0, 0, 0.25 * o["rad"] * math.sin(a * 2.0)))
        tan = d * math.cos(a) - s_ * math.sin(a)
        yaw = math.atan2(tan.y, tan.x) + math.pi / 2
        o.rotation_euler = (o["pitch"], o["roll"] - 0.35 * math.sin(a), yaw + ((w0 + (w1 - w0) * u) if o["twirl"] else 0.0))
        for c in o.children:
            if "wing_s" in c:
                c.rotation_euler.z = c["wing_s"] * (0.5 + 0.45 * math.sin(f0 + (f1 - f0) * u + o["ph"]))
    flow_n = falls.node_tree.nodes["flow"].inputs["Location"]
    rip_n = water.node_tree.nodes["ripmap"].inputs["Location"]

    def snap(t):
        frame(t)
        AC_fly(t)
        bpy.context.view_layer.update()
        st = {o.name: o.matrix_basis.copy() for o in bpy.data.objects}
        return st, Vector(flow_n.default_value), Vector(rip_n.default_value)
    for k in range(n_):
        u = (k + 1) / (n_ + 1)
        al = u * u * (3 - 2 * u)
        tA = T0 + (a_ + 1 + k) / FPS
        tB = T0 + (b_ - n_ + k) / FPS
        SA, fA, rA = snap(tA)
        ANIM_KEEP = True
        SB, fB, rB = snap(tB)
        for o in bpy.data.objects:
            if o.name not in SA or o.name not in SB:
                continue
            if LOOPT is not None and o.name in pathA:   # path-flying bots are exactly periodic: A-state is exact
                o.matrix_basis = SA[o.name]
                continue
            if o.name in keepA:                     # the watering bot is out of shot on both sides: hide it
                o.hide_render = True
                continue
            la, qa, sa = SA[o.name].decompose()
            lb, qb, sb = SB[o.name].decompose()
            if qa.dot(qb) < 0:
                qb.negate()
            o.matrix_basis = Matrix.LocRotScale(la.lerp(lb, al), qa.slerp(qb, al), sa.lerp(sb, al))
        if LOOPT is not None:                      # fliers and saucers are exactly periodic: use their cycle time
            tc = LOOPT[0] + (a_ - b_ + 1 + k) / FPS
            AC_fly(tc)
            if SCENE == 6:                             # scene 6 saucers hover in place and only spin
                for k_, uo in enumerate(ufos):
                    uo.rotation_euler = (0.08, 0.05, AC_lang(tc, 1.0) + k_)
            else:
                ufo_update(tc)
            bpy.context.view_layer.update()
            drops_update(tc)
            flow_n.default_value = fA                  # waterfall just keeps flowing forward
        else:
            for o in fliers:
                place_flier(o, u)
            flow_n.default_value = fA.lerp(fB, al)
        rip_n.default_value = rA.lerp(rB, al)
        bpy.context.view_layer.update()
        t_ = time.time()
        sc.render.filepath = str(adir / f"b_{k:02d}.jpg")
        bpy.ops.render.render(write_still=True)
        print(f"BRIDGE {k} alpha {al:.2f} {time.time() - t_:.1f}s", flush=True)
    print("BRIDGE DONE", flush=True)
    sys.exit(0)

if NFR > 0:                                     # animation: build once, then move everything frame by frame
    import json, time
    import anim_core as AC
    T1 = T0 + NFR / FPS
    adir = out / f"anim_{SCENE:02d}"
    adir.mkdir(parents=True, exist_ok=True)
    sc.render.image_settings.file_format = "JPEG"
    sc.render.image_settings.quality = 95
    F0 = int(opts.get("--f0", 0)); F1 = min(NFR, int(opts.get("--f1", NFR)))
    todo = [f for f in range(F0, F1) if not (adir / f"f_{f:05d}.jpg").exists()]
    print(f"ANIM {adir.name}: {NFR} frames, {len(todo)} to render", flush=True)
    if todo and os.environ.get("CULL"):           # drop scenery this clip's camera never sees
        import cull as CU
        views = []
        for tt in (T0, T0 + NFR / FPS / 2, T0 + (NFR - 1) / FPS):
            frame(tt)
            views.append(CU.snapshot(cam))
        CU.cull(sc, cam, views)
    first = True
    for f in todo:
        t = T0 + f / FPS
        frame(t)
        if first and LOOK == "moon":
            exec(open(Path(__file__).parent / "moon_world.py", encoding="utf-8").read())
        first = False
        ANIM_KEEP = True
        AC._fly(t)
        t_ = time.time()
        sc.render.filepath = str(adir / f"f_{f:05d}.jpg")
        bpy.ops.render.render(write_still=True)
        print(f"FRAME {f} {time.time() - t_:.1f}s", flush=True)
    print("ANIM DONE", flush=True)
    sys.exit(0)

n = max(1, int(round((T1 - T0) * FPS)))
for i in range(n if T1 > T0 else 1):
    t = T0 + i / FPS
    frame(t)
    if LOOK == "moon" and i == 0:
        exec(open(Path(__file__).parent / "moon_world.py", encoding="utf-8").read())
        for m_ in bpy.data.materials:              # moonlit cloud sea: cool silver glow instead of warm
            if m_.name.startswith("cloudsea") and m_.use_nodes:
                for n_ in m_.node_tree.nodes:
                    if n_.type == "BSDF_PRINCIPLED":
                        n_.inputs["Base Color"].default_value = (0.7, 0.76, 0.95, 1)
                        n_.inputs["Emission Color"].default_value = (0.45, 0.55, 1.0, 1)
                        n_.inputs["Emission Strength"].default_value = 0.25
    sc.render.filepath = str(out / f"raw_{SCENE:02d}.png")
    bpy.ops.render.render(write_still=True)
