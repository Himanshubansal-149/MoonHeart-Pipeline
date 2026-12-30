"""Glossy white helper robots like the owner's pict/ references.

Height about 1.0 at scale 1. Faces -Y. bot(name, accent) -> rig dict; pose(rig, t, ...).
Shoulder perches: rig["perch"][0] (left), rig["perch"][1] (right), empties a partner can be parented to.
"""
import math

import bmesh
import bpy
from mathutils import Matrix, Vector


def _mat(name, build):
    m = bpy.data.materials.get(name)
    if m:
        return m
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    for n in list(nt.nodes):
        nt.nodes.remove(n)
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    nt.links.new(build(nt), out.inputs[0])
    return m


def _pbr(name, col, rough, metal=0.0, coat=0.0, emit=None, es=0.0, spec=0.5):
    def b(nt):
        p = nt.nodes.new("ShaderNodeBsdfPrincipled")
        p.inputs["Base Color"].default_value = (*col, 1)
        p.inputs["Roughness"].default_value = rough
        p.inputs["Metallic"].default_value = metal
        p.inputs["Coat Weight"].default_value = coat
        p.inputs["Coat Roughness"].default_value = 0.03
        p.inputs["Specular IOR Level"].default_value = spec
        if emit:
            p.inputs["Emission Color"].default_value = (*emit, 1)
            p.inputs["Emission Strength"].default_value = es
        return p.outputs[0]
    return _mat(name, b)


def _emit(name, col, s):
    def b(nt):
        e = nt.nodes.new("ShaderNodeEmission")
        e.inputs[0].default_value = (*col, 1)
        e.inputs[1].default_value = s
        return e.outputs[0]
    return _mat(name, b)


def superellipsoid(hx, hy, hz, p=2.8, seg=64):
    """Rounded-box sphere: p=2 sphere, higher p squarer."""
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=seg, v_segments=seg // 2, radius=1.0)
    e = 2.0 / p
    for v in bm.verts:
        x, y, z = v.co
        v.co = Vector((math.copysign(abs(x) ** e, x) * hx, math.copysign(abs(y) ** e, y) * hy, math.copysign(abs(z) ** e, z) * hz))
    return bm


def capsule(r, length, seg=32):
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=seg, v_segments=seg // 2, radius=r)
    for v in bm.verts:
        v.co.z += (length / 2) if v.co.z > 0 else -(length / 2)
    return bm


def bot(name, accent=(0.2, 0.75, 1.0), coll=None):
    if coll is None:
        coll = bpy.data.collections.new(name)
        bpy.context.scene.collection.children.link(coll)
    white = _pbr("bot2_white", (0.88, 0.89, 0.91), 0.16, coat=1.0)
    visor = _pbr("bot2_visor", (0.004, 0.005, 0.008), 0.05, coat=1.0, spec=1.0)
    grey = _pbr("bot2_joint", (0.16, 0.17, 0.19), 0.32, metal=0.85)
    eye = _emit("bot2_eye", (0.2, 0.9, 1.0), 14.0)
    acc = _pbr("bot2_acc_" + name, accent, 0.2, coat=1.0, emit=accent, es=6.0)
    accd = _pbr("bot2_accd_" + name, tuple(c * 0.55 for c in accent), 0.2, coat=1.0)

    def part(nm, bm, mat, parent, loc=(0, 0, 0), rot=None):
        me = bpy.data.meshes.new(name + "_" + nm)
        bm.to_mesh(me)
        bm.free()
        for pl in me.polygons:
            pl.use_smooth = True
        me.materials.append(mat)
        o = bpy.data.objects.new(name + "_" + nm, me)
        coll.objects.link(o)
        o.parent = parent
        o.location = loc
        if rot:
            o.rotation_euler = rot
        return o

    def empty(nm, parent, loc):
        o = bpy.data.objects.new(name + "_" + nm, None)
        coll.objects.link(o)
        o.parent = parent
        o.location = loc
        return o

    root = empty("root", None, (0, 0, 0))
    root.name = name
    hips = empty("hips", root, (0, 0, 0.30))
    part("pelvis", superellipsoid(0.12, 0.1, 0.06, 2.4, 40), grey, hips, (0, 0, 0.0))
    chest = empty("chest", hips, (0, 0, 0.05))
    part("torso", superellipsoid(0.17, 0.14, 0.17, 2.3, 56), white, chest, (0, 0, 0.13))
    part("chestlight", superellipsoid(0.055, 0.02, 0.055, 2.0, 32), acc, chest, (0, -0.132, 0.15))
    part("chestring", superellipsoid(0.075, 0.018, 0.075, 2.0, 32), accd, chest, (0, -0.124, 0.15))
    part("neck", capsule(0.05, 0.03), grey, chest, (0, 0, 0.31))
    head = empty("head", chest, (0, 0, 0.33))
    part("skull", superellipsoid(0.27, 0.23, 0.215, 2.7, 72), white, head, (0, 0, 0.2))
    part("face", superellipsoid(0.215, 0.2, 0.155, 2.9, 72), visor, head, (0, -0.06, 0.19))
    for sx in (-1, 1):
        part(f"eye{sx}", superellipsoid(0.034, 0.012, 0.05, 2.6, 24), eye, head, (sx * 0.078, -0.258, 0.215))
        bm = bmesh.new()
        bmesh.ops.create_cone(bm, cap_ends=True, segments=40, radius1=0.085, radius2=0.075, depth=0.06,
                              matrix=Matrix.Rotation(sx * math.pi / 2, 4, "Y"))
        part(f"ear{sx}", bm, white, head, (sx * 0.275, 0, 0.2))
        bm = bmesh.new()
        bmesh.ops.create_cone(bm, cap_ends=True, segments=40, radius1=0.05, radius2=0.05, depth=0.066,
                              matrix=Matrix.Rotation(sx * math.pi / 2, 4, "Y"))
        part(f"earlight{sx}", bm, acc, head, (sx * 0.285, 0, 0.2))
    sm = bmesh.new()
    for i in range(11):
        a = math.radians(-55 + i * 11)
        bmesh.ops.create_uvsphere(sm, u_segments=10, v_segments=6, radius=0.009,
                                  matrix=Matrix.Translation((math.sin(a) * 0.045, 0, -math.cos(a) * 0.028)))
    part("smile", sm, eye, head, (0, -0.262, 0.165))
    part("antenna", capsule(0.007, 0.07, 12), grey, head, (0, 0, 0.45))
    part("antip", superellipsoid(0.02, 0.02, 0.02, 2, 16), acc, head, (0, 0, 0.5))
    arms, perch = [], []
    for sx in (-1, 1):
        part(f"pad{sx}", superellipsoid(0.09, 0.085, 0.055, 2.2, 32), white, chest, (sx * 0.215, 0, 0.235))
        perch.append(empty(f"perch{sx}", chest, (sx * 0.265, 0.01, 0.288)))
        sh = empty(f"sh{sx}", chest, (sx * 0.2, 0, 0.2))
        part(f"shball{sx}", superellipsoid(0.045, 0.045, 0.045, 2, 20), grey, sh, (0, 0, 0))
        part(f"upper{sx}", capsule(0.042, 0.07), white, sh, (sx * 0.012, 0, -0.07))
        el = empty(f"el{sx}", sh, (sx * 0.012, 0, -0.14))
        part(f"elball{sx}", superellipsoid(0.035, 0.035, 0.035, 2, 20), grey, el, (0, 0, 0))
        part(f"fore{sx}", capsule(0.04, 0.06), white, el, (0, 0, -0.065))
        part(f"cuff{sx}", superellipsoid(0.042, 0.042, 0.012, 2, 24), acc, el, (0, 0, -0.1))
        hand = empty(f"hand{sx}", el, (0, 0, -0.13))
        part(f"palm{sx}", superellipsoid(0.038, 0.028, 0.038, 2.2, 24), grey, hand, (0, 0, -0.01))
        for k in range(3):
            part(f"fing{sx}{k}", capsule(0.011, 0.03, 10), white, hand, ((k - 1) * 0.022, 0, -0.06))
        part(f"thumb{sx}", capsule(0.011, 0.022, 10), white, hand, (-sx * 0.035, -0.012, -0.035), rot=(0, sx * 0.6, 0))
        arms.append(dict(sh=sh, el=el, hand=hand))
    legs = []
    for sx in (-1, 1):
        lg = empty(f"leg{sx}", hips, (sx * 0.075, 0, -0.03))
        part(f"thigh{sx}", capsule(0.045, 0.06), grey, lg, (0, 0, -0.06))
        kn = empty(f"knee{sx}", lg, (0, 0, -0.12))
        part(f"shin{sx}", capsule(0.055, 0.05), white, kn, (0, 0, -0.06))
        part(f"foot{sx}", superellipsoid(0.07, 0.1, 0.045, 2.4, 32), white, kn, (0, -0.02, -0.135))
        part(f"sole{sx}", superellipsoid(0.066, 0.096, 0.012, 2.4, 32), accd, kn, (0, -0.02, -0.172))
        legs.append(dict(leg=lg, knee=kn))
    return dict(root=root, hips=hips, chest=chest, head=head, arms=arms, legs=legs, perch=perch)


def pose(rb, t, walk=0.0, wave=0.0, look=(0.0, 0.0), seed=0.0, tilt=0.0):
    ph = t * 2 * math.pi * 1.5 + seed
    rb["hips"].location.z = 0.30 + walk * 0.02 * abs(math.sin(ph)) + (1 - walk) * 0.006 * math.sin(t * 2 + seed)
    for i, L in enumerate(rb["legs"]):
        a = math.sin(ph + i * math.pi) * 0.5 * walk
        L["leg"].rotation_euler.x = a
        L["knee"].rotation_euler.x = -max(0.0, math.sin(ph + i * math.pi + 1.2)) * 0.6 * walk
    for i, A in enumerate(rb["arms"]):
        sx = -1 if i == 0 else 1
        A["sh"].rotation_euler = (-math.sin(ph + i * math.pi) * 0.45 * walk + 0.05, sx * 0.1, 0)
        A["el"].rotation_euler = (0.35 + 0.2 * walk, 0, 0)
    if wave:
        A = rb["arms"][1]
        A["sh"].rotation_euler = (0.0, -2.35 * wave, 0.0)
        A["el"].rotation_euler = (0.0, -0.55 * wave + 0.3 * math.sin(t * 8) * wave, 0.0)
    rb["head"].rotation_euler = (look[1] + 0.04 * math.sin(t * 1.7 + seed), tilt, look[0] + 0.05 * math.sin(t * 1.1 + seed))
    rb["chest"].rotation_euler.y = 0.04 * math.sin(ph) * walk


def egg(top_r, bot_r, h, p=2.2, seg=64):
    """Rounded body wider at the shoulders, tapering to a soft round bottom (no legs)."""
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=seg, v_segments=seg // 2, radius=1.0)
    for v in bm.verts:
        x, y, z = v.co
        u = (z + 1) / 2                      # 0 bottom .. 1 top
        r = bot_r + (top_r - bot_r) * math.sin(u * math.pi / 2) ** 0.8
        e = 2.0 / p
        v.co = Vector((math.copysign(abs(x) ** e, x) * r, math.copysign(abs(y) ** e, y) * r * 0.88, z * h / 2))
    return bm


EYE_STYLES = ("round", "tall", "happy", "wide")


def floater(name, glow=(0.2, 0.8, 1.0), eyes="round", coll=None):
    """Cute hovering bot: big glossy head, black face, eyes and chest light in its spirit's colour."""
    if coll is None:
        coll = bpy.data.collections.new(name)
        bpy.context.scene.collection.children.link(coll)
    white = _pbr("bot2_white", (0.88, 0.89, 0.91), 0.16, coat=1.0)
    visor = _pbr("bot2_visor", (0.004, 0.005, 0.008), 0.05, coat=1.0, spec=1.0)
    grey = _pbr("bot2_joint", (0.16, 0.17, 0.19), 0.32, metal=0.85)
    eye = _emit("fl_eye_" + name, glow, 16.0)
    spark = _emit("fl_spark", (1, 1, 1), 30.0)
    blush = _emit("fl_blush", (1.0, 0.35, 0.45), 2.5)
    acc = _pbr("fl_acc_" + name, glow, 0.2, coat=1.0, emit=glow, es=8.0)

    def ob(nm, bm, mat, parent, loc=(0, 0, 0), rot=None):
        me = bpy.data.meshes.new(name + "_" + nm)
        bm.to_mesh(me)
        bm.free()
        for pl in me.polygons:
            pl.use_smooth = True
        me.materials.append(mat)
        o = bpy.data.objects.new(name + "_" + nm, me)
        coll.objects.link(o)
        o.parent = parent
        o.location = loc
        if rot:
            o.rotation_euler = rot
        return o

    def empty(nm, parent, loc):
        o = bpy.data.objects.new(name + "_" + nm, None)
        coll.objects.link(o)
        o.parent = parent
        o.location = loc
        return o

    root = empty("root", None, (0, 0, 0))
    root.name = name
    hover = empty("hover", root, (0, 0, 0.32))         # everything floats on this
    body = empty("body", hover, (0, 0, 0))
    ob("belly", egg(0.165, 0.07, 0.34, 2.3), white, body, (0, 0, 0.0))
    ob("chestlight", superellipsoid(0.05, 0.018, 0.05, 2.0, 32), acc, body, (0, -0.138, 0.04))
    ob("chestring", superellipsoid(0.068, 0.016, 0.068, 2.0, 32), grey, body, (0, -0.131, 0.04))
    ob("hoverglow", superellipsoid(0.06, 0.06, 0.012, 2.0, 32), acc, body, (0, 0, -0.17))
    head = empty("head", body, (0, 0, 0.17))
    ob("skull", superellipsoid(0.28, 0.24, 0.225, 2.6, 72), white, head, (0, 0, 0.2))
    ob("face", superellipsoid(0.225, 0.2, 0.165, 2.8, 72), visor, head, (0, -0.065, 0.19))
    fy = -0.268
    if eyes == "round":
        for sx in (-1, 1):
            ob(f"eye{sx}", superellipsoid(0.045, 0.012, 0.05, 2.0, 32), eye, head, (sx * 0.08, fy, 0.215))
    elif eyes == "tall":
        for sx in (-1, 1):
            ob(f"eye{sx}", superellipsoid(0.03, 0.012, 0.058, 2.8, 32), eye, head, (sx * 0.075, fy, 0.215))
    elif eyes == "wide":
        for sx in (-1, 1):
            ob(f"eye{sx}", superellipsoid(0.058, 0.012, 0.034, 2.6, 32), eye, head, (sx * 0.085, fy, 0.21))
    else:   # happy arcs ^ ^
        for sx in (-1, 1):
            bm = bmesh.new()
            for i in range(9):
                a = math.radians(-70 + i * 17.5)
                bmesh.ops.create_uvsphere(bm, u_segments=10, v_segments=6, radius=0.012,
                                          matrix=Matrix.Translation((math.sin(a) * 0.04, 0, math.cos(a) * 0.03)))
            ob(f"eye{sx}", bm, eye, head, (sx * 0.08, fy, 0.2))
    if eyes != "happy":
        for sx in (-1, 1):
            ob(f"spark{sx}", superellipsoid(0.011, 0.006, 0.011, 2.0, 12), spark, head, (sx * 0.08 + 0.016, fy - 0.008, 0.235))
    for sx in (-1, 1):
        ob(f"blush{sx}", superellipsoid(0.026, 0.006, 0.014, 2.0, 16), blush, head, (sx * 0.15, fy + 0.012, 0.15))
    sm = bmesh.new()
    for i in range(11):
        a = math.radians(-55 + i * 11)
        bmesh.ops.create_uvsphere(sm, u_segments=10, v_segments=6, radius=0.009,
                                  matrix=Matrix.Translation((math.sin(a) * 0.04, 0, -math.cos(a) * 0.024)))
    ob("smile", sm, eye, head, (0, fy - 0.002, 0.16))
    for sx in (-1, 1):
        bm = bmesh.new()
        bmesh.ops.create_cone(bm, cap_ends=True, segments=40, radius1=0.085, radius2=0.072, depth=0.06,
                              matrix=Matrix.Rotation(sx * math.pi / 2, 4, "Y"))
        ob(f"ear{sx}", bm, white, head, (sx * 0.285, 0, 0.2))
        bm = bmesh.new()
        bmesh.ops.create_cone(bm, cap_ends=True, segments=40, radius1=0.048, radius2=0.048, depth=0.066,
                              matrix=Matrix.Rotation(sx * math.pi / 2, 4, "Y"))
        ob(f"earlight{sx}", bm, acc, head, (sx * 0.296, 0, 0.2))
    ob("antenna", capsule(0.007, 0.06, 12), grey, head, (0, 0, 0.46))
    ob("antip", superellipsoid(0.022, 0.022, 0.022, 2, 16), acc, head, (0, 0, 0.51))
    arms = []
    for sx in (-1, 1):
        sh = empty(f"sh{sx}", body, (sx * 0.15, 0, 0.08))
        ob(f"shball{sx}", superellipsoid(0.04, 0.04, 0.04, 2, 20), grey, sh, (0, 0, 0))
        ob(f"arm{sx}", capsule(0.038, 0.09), white, sh, (sx * 0.02, 0, -0.075))
        hand = empty(f"hand{sx}", sh, (sx * 0.024, 0, -0.15))
        ob(f"mitt{sx}", superellipsoid(0.042, 0.035, 0.045, 2.2, 24), white, hand, (0, 0, -0.01))
        ob(f"cuff{sx}", superellipsoid(0.04, 0.04, 0.01, 2, 24), acc, hand, (0, 0, 0.03))
        arms.append(dict(sh=sh, hand=hand))
    lt = bpy.data.lights.new(name + "_under", "POINT")
    lt.energy, lt.color, lt.shadow_soft_size = 6.0, glow, 0.1
    lo = bpy.data.objects.new(name + "_under", lt)
    coll.objects.link(lo)
    lo.parent = body
    lo.location = (0, 0, -0.22)
    return dict(root=root, hover=hover, body=body, head=head, arms=arms)


FQ = float          # anim_core swaps this for a whole-turns-per-cycle rounding while a looped clip renders


def float_pose(rb, t, seed=0.0, bob=1.0, lean=(0.0, 0.0), look=(0.0, 0.0), arms=None, tilt=0.0, height=0.32):
    """Hover with a soft bob and sway. arms: list of two (forward, out) angles or None for idle swing."""
    rb["hover"].location.z = height + 0.035 * bob * math.sin(t * FQ(2.1) + seed) + 0.01 * math.sin(t * FQ(5.3) + seed * 2)
    rb["body"].rotation_euler = (lean[0] + 0.04 * math.sin(t * FQ(1.3) + seed), lean[1] + 0.05 * math.sin(t * FQ(1.7) + seed), 0)
    rb["head"].rotation_euler = (look[1] + 0.03 * math.sin(t * FQ(1.9) + seed), tilt + 0.04 * math.sin(t * FQ(1.2) + seed * 3), look[0])
    for i, A in enumerate(rb["arms"]):
        sx = -1 if i == 0 else 1
        if arms and arms[i] is not None:
            fwd, out = arms[i]
        else:
            fwd, out = 0.15 * math.sin(t * FQ(1.8) + seed + i), 0.25 + 0.05 * math.sin(t * FQ(2.2) + i)
        A["sh"].rotation_euler = (-fwd, -sx * out, 0)
