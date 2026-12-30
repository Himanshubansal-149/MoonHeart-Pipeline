"""Higher-detail nature so frames read as real 3D, not flat drawings.

hd_trees() -> collection with the same instance order as spirit_world.tree_sources():
  0-2 broadleaf, 3 conifer, 4 poplar, 5 bush
Also: rock_mat(), ground_mat(), grass_tuft_coll()
"""
import math
import random

import bmesh
import bpy
from mathutils import Matrix, Vector, noise

import spirit_world as W

R = random.Random(31)


def leaf_mat(name, base):
    m, nt, out = W.new_mat(name)
    p = nt.nodes.new("ShaderNodeBsdfPrincipled")
    p.inputs["Roughness"].default_value = 0.55
    p.inputs["Specular IOR Level"].default_value = 0.35
    p.inputs["Subsurface Weight"].default_value = 0.35
    p.inputs["Subsurface Radius"].default_value = (0.3, 0.6, 0.15)
    p.inputs["Subsurface Scale"].default_value = 0.2
    tc = nt.nodes.new("ShaderNodeTexCoord")
    vo = nt.nodes.new("ShaderNodeTexVoronoi")
    vo.inputs["Scale"].default_value = 9.0
    nt.links.new(tc.outputs["Object"], vo.inputs["Vector"])
    nz = nt.nodes.new("ShaderNodeTexNoise")
    nz.inputs["Scale"].default_value = 1.2
    nz.inputs["Detail"].default_value = 4
    nt.links.new(tc.outputs["Object"], nz.inputs["Vector"])
    oi = nt.nodes.new("ShaderNodeObjectInfo")
    ao = nt.nodes.new("ShaderNodeAmbientOcclusion")
    ao.inputs["Distance"].default_value = 1.2
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    g = base
    ramp.color_ramp.elements[0].color = (g[0] * 0.35, g[1] * 0.4, g[2] * 0.3, 1)
    ramp.color_ramp.elements[1].color = (g[0] * 1.6, g[1] * 1.45, g[2] * 1.1, 1)
    mid = ramp.color_ramp.elements.new(0.55)
    mid.color = (*g, 1)
    f = W.math_n(nt, "ADD", W.math_n(nt, "MULTIPLY", vo.outputs["Distance"], 0.45), W.math_n(nt, "MULTIPLY", nz.outputs["Fac"], 0.35))
    f = W.math_n(nt, "ADD", f, W.math_n(nt, "MULTIPLY", oi.outputs["Random"], 0.25))
    f = W.math_n(nt, "MULTIPLY", f, W.math_n(nt, "ADD", W.math_n(nt, "MULTIPLY", ao.outputs["AO"], 0.6), 0.4))
    nt.links.new(f, ramp.inputs[0])
    nt.links.new(ramp.outputs[0], p.inputs["Base Color"])
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 1.0
    bump.inputs["Distance"].default_value = 0.08
    nt.links.new(vo.outputs["Distance"], bump.inputs["Height"])
    nt.links.new(bump.outputs[0], p.inputs["Normal"])
    nt.links.new(p.outputs[0], out.inputs[0])
    return m


def bark_mat():
    m, nt, out = W.new_mat("bark_hd")
    p = nt.nodes.new("ShaderNodeBsdfPrincipled")
    p.inputs["Roughness"].default_value = 0.9
    tc = nt.nodes.new("ShaderNodeTexCoord")
    wv = nt.nodes.new("ShaderNodeTexWave")
    wv.wave_type = "BANDS"
    wv.bands_direction = "Z"
    wv.inputs["Scale"].default_value = 3.0
    wv.inputs["Distortion"].default_value = 9.0
    wv.inputs["Detail"].default_value = 4
    nt.links.new(tc.outputs["Object"], wv.inputs["Vector"])
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].color = (0.05, 0.035, 0.025, 1)
    ramp.color_ramp.elements[1].color = (0.22, 0.16, 0.11, 1)
    nt.links.new(wv.outputs["Fac"], ramp.inputs[0])
    nt.links.new(ramp.outputs[0], p.inputs["Base Color"])
    b = nt.nodes.new("ShaderNodeBump")
    b.inputs["Strength"].default_value = 0.8
    nt.links.new(wv.outputs["Fac"], b.inputs["Height"])
    nt.links.new(b.outputs[0], p.inputs["Normal"])
    nt.links.new(p.outputs[0], out.inputs[0])
    return m


def _cluster(bm, c, r, seed):
    m = bmesh.ops.create_icosphere(bm, subdivisions=2, radius=r, matrix=Matrix.Translation(c))
    for v in m["verts"]:
        d = v.co - c
        k = 1 + 0.32 * noise.noise(d * (3.0 / r) + Vector((seed, seed * 0.7, 1))) + 0.12 * noise.noise(d * (9.0 / r) + Vector((seed, 2, 3)))
        v.co = c + d * k
    return m


def _branchy_trunk(bm, h, r0, rr, n_br=4):
    bmesh.ops.create_cone(bm, cap_ends=True, segments=10, radius1=r0, radius2=r0 * 0.45, depth=h, matrix=Matrix.Translation((0, 0, h / 2)))
    tips = []
    for k in range(n_br):
        a = k / n_br * 6.283 + rr.uniform(-0.3, 0.3)
        tilt = rr.uniform(0.5, 0.9)
        L = h * rr.uniform(0.35, 0.55)
        base = Vector((0, 0, h * rr.uniform(0.55, 0.85)))
        dirv = Vector((math.cos(a) * math.sin(tilt), math.sin(a) * math.sin(tilt), math.cos(tilt)))
        mid = base + dirv * L / 2
        q = dirv.to_track_quat("Z", "Y").to_matrix().to_4x4()
        bmesh.ops.create_cone(bm, cap_ends=True, segments=7, radius1=r0 * 0.45, radius2=r0 * 0.15, depth=L, matrix=Matrix.Translation(mid) @ q)
        tips.append(base + dirv * L)
    return tips


def hd_trees():
    coll = W.src_coll("trees_hd")
    bark = bark_mat()
    greens = [(0.07, 0.24, 0.03), (0.12, 0.3, 0.04), (0.05, 0.19, 0.04), (0.16, 0.33, 0.06), (0.09, 0.27, 0.07)]
    leaves = [leaf_mat(f"leaf_hd{i}", g) for i, g in enumerate(greens)]
    for k in range(3):
        rr = random.Random(100 + k)
        bm = bmesh.new()
        h = rr.uniform(4.5, 6.0)
        tips = _branchy_trunk(bm, h, 0.32, rr, 4 + k)
        n0 = len(bm.faces)
        crown = Vector((0, 0, h + 1.4))
        for b in range(34 + 6 * k):
            u = rr.random()
            d = Vector((rr.gauss(0, 1), rr.gauss(0, 1), rr.gauss(0, 0.8))).normalized()
            c = crown + Vector((d.x * 2.8, d.y * 2.8, d.z * 2.0)) * (0.55 + 0.45 * u ** 0.5)
            _cluster(bm, c, rr.uniform(0.75, 1.25), b + 17 * k)
        for tp in tips:
            _cluster(bm, tp + Vector((0, 0, 0.4)), 1.2, k * 5 + 3)
        bm.faces.ensure_lookup_table()
        for f in bm.faces[n0:]:
            f.material_index = 1
        W.bm_obj(f"treehd{k}", bm, [bark, leaves[k]], coll=coll)
    # conifer: many ragged tiers
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=8, radius1=0.3, radius2=0.12, depth=11, matrix=Matrix.Translation((0, 0, 5.5)))
    n0 = len(bm.faces)
    for i in range(11):
        z = 1.8 + i * 0.95
        r = 3.0 * (1 - i / 11.5) ** 0.9
        m = bmesh.ops.create_cone(bm, cap_ends=True, segments=16, radius1=r, radius2=r * 0.15, depth=1.6, matrix=Matrix.Translation((0, 0, z + 0.8)))
        for v in m["verts"]:
            if v.co.z < z + 0.3:
                a = math.atan2(v.co.y, v.co.x)
                kk = 1 + 0.25 * math.sin(a * 8 + i) + 0.15 * noise.noise(v.co * 2)
                v.co.x *= kk
                v.co.y *= kk
                v.co.z -= 0.25 * abs(math.sin(a * 8 + i))
    bm.faces.ensure_lookup_table()
    for f in bm.faces[n0:]:
        f.material_index = 1
    W.bm_obj("coniferhd", bm, [bark, leaves[2]], coll=coll)
    # poplar
    rr = random.Random(7)
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=8, radius1=0.3, radius2=0.15, depth=6, matrix=Matrix.Translation((0, 0, 3)))
    n0 = len(bm.faces)
    for b in range(40):
        z = rr.uniform(2.5, 14)
        rad = 1.7 * math.sin(math.pi * (z - 1.5) / 13.5) + 0.3
        a = rr.uniform(0, 6.283)
        _cluster(bm, Vector((math.cos(a) * rad * 0.6, math.sin(a) * rad * 0.6, z)), rr.uniform(0.6, 1.0), b + 300)
    bm.faces.ensure_lookup_table()
    for f in bm.faces[n0:]:
        f.material_index = 1
    W.bm_obj("poplarhd", bm, [bark, leaves[3]], coll=coll)
    # bush
    rr = random.Random(9)
    bm = bmesh.new()
    for b in range(14):
        d = Vector((rr.gauss(0, 1), rr.gauss(0, 1), abs(rr.gauss(0, 0.6)))).normalized()
        _cluster(bm, Vector((d.x * 1.0, d.y * 1.0, 0.5 + d.z * 0.8)), rr.uniform(0.45, 0.7), b + 500)
    W.bm_obj("bushhd", bm, leaves[4], coll=coll)
    return coll, leaves


def rock_mat(name="rock_hd", base=(0.45, 0.34, 0.26)):
    m, nt, out = W.new_mat(name)
    p = nt.nodes.new("ShaderNodeBsdfPrincipled")
    p.inputs["Roughness"].default_value = 0.85
    tc = nt.nodes.new("ShaderNodeTexCoord")
    wv = nt.nodes.new("ShaderNodeTexWave")
    wv.wave_type = "BANDS"
    wv.bands_direction = "Z"
    wv.inputs["Scale"].default_value = 0.35
    wv.inputs["Distortion"].default_value = 4.0
    wv.inputs["Detail"].default_value = 6
    nt.links.new(tc.outputs["Object"], wv.inputs["Vector"])
    nz = nt.nodes.new("ShaderNodeTexNoise")
    nz.inputs["Scale"].default_value = 0.6
    nz.inputs["Detail"].default_value = 10
    nz.inputs["Roughness"].default_value = 0.65
    nt.links.new(tc.outputs["Object"], nz.inputs["Vector"])
    vo = nt.nodes.new("ShaderNodeTexVoronoi")
    vo.inputs["Scale"].default_value = 1.4
    nt.links.new(tc.outputs["Object"], vo.inputs["Vector"])
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].color = (base[0] * 0.45, base[1] * 0.45, base[2] * 0.45, 1)
    ramp.color_ramp.elements[1].color = (base[0] * 1.5, base[1] * 1.45, base[2] * 1.4, 1)
    f = W.math_n(nt, "ADD", W.math_n(nt, "MULTIPLY", wv.outputs["Fac"], 0.5), W.math_n(nt, "MULTIPLY", nz.outputs["Fac"], 0.5))
    nt.links.new(f, ramp.inputs[0])
    nt.links.new(ramp.outputs[0], p.inputs["Base Color"])
    h = W.math_n(nt, "ADD", W.math_n(nt, "MULTIPLY", nz.outputs["Fac"], 0.6), W.math_n(nt, "MULTIPLY", vo.outputs["Distance"], 0.5))
    b = nt.nodes.new("ShaderNodeBump")
    b.inputs["Strength"].default_value = 0.9
    b.inputs["Distance"].default_value = 0.6
    nt.links.new(h, b.inputs["Height"])
    nt.links.new(b.outputs[0], p.inputs["Normal"])
    nt.links.new(p.outputs[0], out.inputs[0])
    return m


def ground_mat(name="ground_hd"):
    m, nt, out = W.new_mat(name)
    p = nt.nodes.new("ShaderNodeBsdfPrincipled")
    p.inputs["Roughness"].default_value = 0.8
    p.inputs["Sheen Weight"].default_value = 0.5
    tc = nt.nodes.new("ShaderNodeTexCoord")
    nz = nt.nodes.new("ShaderNodeTexNoise")
    nz.inputs["Scale"].default_value = 0.4
    nz.inputs["Detail"].default_value = 8
    nt.links.new(tc.outputs["Object"], nz.inputs["Vector"])
    nz2 = nt.nodes.new("ShaderNodeTexNoise")
    nz2.inputs["Scale"].default_value = 18
    nz2.inputs["Detail"].default_value = 4
    nt.links.new(tc.outputs["Object"], nz2.inputs["Vector"])
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].color = (0.04, 0.13, 0.015, 1)
    ramp.color_ramp.elements[1].color = (0.2, 0.38, 0.06, 1)
    f = W.math_n(nt, "ADD", W.math_n(nt, "MULTIPLY", nz.outputs["Fac"], 0.7), W.math_n(nt, "MULTIPLY", nz2.outputs["Fac"], 0.3))
    nt.links.new(f, ramp.inputs[0])
    nt.links.new(ramp.outputs[0], p.inputs["Base Color"])
    b = nt.nodes.new("ShaderNodeBump")
    b.inputs["Strength"].default_value = 0.6
    nt.links.new(nz2.outputs["Fac"], b.inputs["Height"])
    nt.links.new(b.outputs[0], p.inputs["Normal"])
    nt.links.new(p.outputs[0], out.inputs[0])
    return m


def grass_tuft_coll():
    coll = W.src_coll("grass_hd")
    m, nt, out = W.new_mat("blade")
    p = nt.nodes.new("ShaderNodeBsdfPrincipled")
    p.inputs["Roughness"].default_value = 0.5
    p.inputs["Subsurface Weight"].default_value = 0.3
    p.inputs["Subsurface Radius"].default_value = (0.2, 0.6, 0.1)
    tc = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(tc.outputs["Object"], sep.inputs[0])
    oi = nt.nodes.new("ShaderNodeObjectInfo")
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].color = (0.02, 0.08, 0.01, 1)
    ramp.color_ramp.elements[1].color = (0.32, 0.5, 0.08, 1)
    f = W.math_n(nt, "ADD", W.math_n(nt, "MULTIPLY", sep.outputs[2], 3.0), W.math_n(nt, "MULTIPLY", oi.outputs["Random"], 0.3))
    nt.links.new(f, ramp.inputs[0])
    nt.links.new(ramp.outputs[0], p.inputs["Base Color"])
    nt.links.new(p.outputs[0], out.inputs[0])
    for variant in range(3):
        rr = random.Random(variant + 40)
        verts, faces = [], []
        for k in range(34):
            a = rr.uniform(0, 6.283)
            r0 = rr.uniform(0, 0.07)
            h = rr.uniform(0.12, 0.32)
            lean = rr.uniform(0.15, 0.6)
            bx, by = math.cos(a) * r0, math.sin(a) * r0
            dx, dy = math.cos(a) * lean, math.sin(a) * lean
            side = Vector((-math.sin(a), math.cos(a), 0)) * 0.006
            base = len(verts)
            segs = 4
            for s in range(segs + 1):
                u = s / segs
                w = (1 - u) * 1.0
                cx = bx + dx * h * u * u
                cy = by + dy * h * u * u
                cz = h * u
                verts += [(cx - side.x * w, cy - side.y * w, cz), (cx + side.x * w, cy + side.y * w, cz)]
                if s:
                    q = base + 2 * (s - 1)
                    faces.append((q, q + 1, q + 3, q + 2))
        W.mesh_obj(f"tuft{variant}", verts, faces, m, coll=coll)
    return coll
