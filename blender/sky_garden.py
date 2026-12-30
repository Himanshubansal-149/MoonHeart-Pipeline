"""MoonSpirit Garden, sky-garden version (owner's reference image, 2026-12-28).

Golden-hour fantasy world above a sea of clouds: curved white garden terraces, floating islands with
waterfalls, a turquoise lagoon with a stone bridge, glass dome gardens, silver crystal towers, a low sun.
Cute floating bots (each with its own eye/chest colour) live freely: watering flowers, chatting with
hologram bubbles, flying on little wings, gliding. Glowing see-through fairies and spirits roam the sky.

blender -b --factory-startup --python sky_garden.py -- <out_dir> <t0> <t1> <fps> [--pct N] [--samples N]
"""
import math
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
for key in ("--pct", "--samples"):
    if key in argv:
        i = argv.index(key)
        opts[key] = int(argv[i + 1])
        argv = argv[:i] + argv[i + 2:]
out = Path(argv[0])
T0, T1, FPS = float(argv[1]), float(argv[2]), float(argv[3])
pct = opts.get("--pct", 50)
out.mkdir(parents=True, exist_ok=True)

W.SUN_EL, W.SUN_ROT = math.radians(7.5), math.radians(-38)
W.SUN_DISC = True
W.SKY_STR = 0.34
W.CLOUD_COL = (1.7, 1.15, 0.85)
W.HAZE_COL = (1.0, 0.78, 0.55)
W.HAZE_DENS = 0.0011
sc = W.setup(pct, opts.get("--samples", 32))
sc.eevee.use_bokeh_jittered = False
W.sky_world(sc)
haze = bpy.data.objects["haze"]
haze.scale = (5000, 5000, 600)
haze.location = (0, 1500, 250)
sun = bpy.data.objects["sun"]
sun.data.energy = 5.0
sun.data.color = (1.0, 0.7, 0.42)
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
    ga = math.radians(232) + 0.06 * math.sin(t * 0.4)
    gp = ring_pt(T_C, 8.0, ga, 10.45)
    place(g, gp, face_yaw(gp, cam.location) + (0.45 if SHOT == "close" else 1.0))
    B.float_pose(g, t, seed=0.2, lean=(0.25, 0.0), look=(0.0, -0.3), arms=[None, (1.1 + 0.15 * math.sin(t * 1.5), 0.15)], height=0.45)
    g["root"].scale = (1.25, 1.25, 1.25)
    sp = can.matrix_world @ Vector((0, -0.18, -0.06))
    vel = (can.matrix_world.to_3x3() @ Vector((0, -1, -0.6))).normalized() * 1.2
    for k, dr in enumerate(drops):
        ph = ((t * 1.8 + k / len(drops)) % 1.0) * 0.55
        dr.location = sp + vel * ph + Vector((0.02 * math.sin(k * 7), 0.02 * math.cos(k * 5), -4.9 * ph * ph))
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
    gp = Vector((9 + 6 * math.cos(a), 34 + 5 * math.sin(a * 1.3), 8.5 + 0.4 * math.sin(a * 2)))
    nxt = Vector((9 + 6 * math.cos(a + 0.05), 34 + 5 * math.sin((a + 0.05) * 1.3), 8.5))
    place(gl, gp, face_yaw(gp, nxt))
    B.float_pose(gl, t, seed=3.0, lean=(0.15, 0.12 * math.sin(a)), look=(0.5 * math.sin(t * 0.7), 0.1), height=0.0)
    gl["root"].scale = (1.3, 1.3, 1.3)
    # flyers: little wings, playful loops in the sky
    for k, nm in enumerate(("flyer_a", "flyer_b")):
        f = bots[nm]
        a = t * (0.35 + 0.1 * k) + k * 2.5
        c0 = Vector((-6 + 30 * k, 26 + 20 * k, 14 + 4 * k))
        fp = c0 + Vector((7 * math.cos(a), 4 * math.sin(a), 1.5 * math.sin(a * 2)))
        fn = c0 + Vector((7 * math.cos(a + 0.05), 4 * math.sin(a + 0.05), 1.5 * math.sin(a * 2 + 0.1)))
        place(f, fp, face_yaw(fp, fn))
        B.float_pose(f, t, seed=4 + k, lean=(0.3, 0.25 * math.cos(a)), arms=[(0.6, 1.2), (0.6, 1.2)], height=0.0)
        f["root"].scale = (1.3, 1.3, 1.3)
        for wo, s in wings[nm]:
            wo.rotation_euler = (0, s * 0.6 * math.sin(t * 2 * math.pi * 3 + k), 0)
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
    ufos[0].location = (-80 + 9 * t, 260 + 2 * t, 70 + 2 * math.sin(t))
    ufos[1].location = (150 - 6 * t, 330, 95 + 2 * math.sin(t * 0.7))
    for k, uo in enumerate(ufos):
        uo.rotation_euler = (0.06, 0.04, t * 0.8 + k)
    # falls and lagoon flow
    falls.node_tree.nodes["flow"].inputs["Location"].default_value = (0, 0, t * 6.0)
    water.node_tree.nodes["ripmap"].inputs["Location"].default_value = (t * 0.3, t * 0.2, 0)
    # fairies and sky spirits are rebuilt every frame so their wings and bodies can move
    for o in [o for o in bpy.data.objects if o.get("kind")]:
        bpy.data.objects.remove(o)
    fpaths = [(Vector((-1.6, 0.6, 11.9)), 0.9, 0.5), (Vector((5.0, 6.0, 12.8)), 1.8, 0.4),
              (Vector((18.0, 18.0, 10.2)), 1.8, 0.6), (Vector((-12.0, 30.0, 16.0)), 3.0, 0.3)]
    for k, (c0, rad, sp_) in enumerate(fpaths):
        a = t * sp_ + k * 1.7
        p = c0 + Vector((rad * math.cos(a), rad * 0.6 * math.sin(a), 0.4 * math.sin(a * 2.3)))
        pn = c0 + Vector((rad * math.cos(a + 0.05), rad * 0.6 * math.sin(a + 0.05), 0))
        fy = S.fairy(f"fairy{k}", FAIRY_COLS[k], t + k, sitting=False)
        fy.location = p
        fy.rotation_euler = (0.25, 0, face_yaw(p, pn))
        fy.scale = (0.9, 0.9, 0.9)
    # cute baby spirits living around the bots
    gpos_ = ring_pt(T_C, 8.0, math.radians(232) + 0.06 * math.sin(t * 0.4), 10.45)
    hop = abs(math.sin(t * 2.8)) * 0.35
    chib = [
        ("fox", (1.0, 0.6, 0.3), gpos_ + Vector((0.9 + 0.2 * math.sin(t * 0.9), -0.6, 1.0 + 0.15 * math.sin(t * 1.7))), 0.55),
        ("bunny", (1.0, 0.55, 0.8), gpos_ + Vector((-0.5 + 0.15 * math.sin(t * 0.7), -1.4, 0.1 + hop)), 0.45),
        ("owl", (0.6, 0.8, 1.0), Vector((2.5 + 1.6 * math.cos(t * 0.8), 0.6 + 1.0 * math.sin(t * 0.8), 12.6 + 0.3 * math.sin(t * 1.6))), 0.5),
        ("dragon", (0.5, 1.0, 0.7), Vector((6.0 + 2.6 * math.cos(t * 0.5 + 2), 4.0 + 1.8 * math.sin(t * 0.5 + 2), 13.6 + 0.4 * math.sin(t))), 0.6),
        ("cat", (0.8, 0.6, 1.0), Vector((17.8, 18.6, 8.05 + 0.08 * math.sin(t * 2))), 0.6),
        ("fawn", (1.0, 0.85, 0.45), Vector((7.0, -3.7, 10.7 + 0.1 * math.sin(t * 1.4))), 0.55),
    ]
    for k, (kind, col, p, scl) in enumerate(chib):
        so = S.chibi(kind, col, t + k * 0.7, name=f"chibi_{kind}")
        so.location = p
        so.rotation_euler = (0, 0, face_yaw(p, cam.location) + 0.35 * math.sin(t * 0.6 + k))
        so.scale = (scl, scl, scl)

n = max(1, int(round((T1 - T0) * FPS)))
for i in range(n if T1 > T0 else 1):
    t = T0 + i / FPS
    frame(t)
    sc.render.filepath = str(out / f"g{int(round(t * 30)):05d}.png")
    bpy.ops.render.render(write_still=True)
