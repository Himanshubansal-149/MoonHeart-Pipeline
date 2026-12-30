"""Glowing see-through spirit animals for MoonSpirit Garden (metaballs + hologram shader).

Convention: the animal faces -Y, up is +Z, body length about 2-3 units at scale 1.
spirit(kind, col, t) -> object (rebuilt each frame so the pose can animate).
"""
import math

import bpy
from mathutils import Matrix, Vector

_MATS = {}


def holo_mat(col, key):
    if key in _MATS:
        return _MATS[key]
    m = bpy.data.materials.new("spirit_" + key)
    m.use_nodes = True
    m.surface_render_method = "BLENDED"
    m.use_transparency_overlap = False
    nt = m.node_tree
    for n in list(nt.nodes):
        nt.nodes.remove(n)
    out = nt.nodes.new("ShaderNodeOutputMaterial")

    def M(op, a, b=None):
        n = nt.nodes.new("ShaderNodeMath")
        n.operation = op
        for i, v in enumerate((a, b)):
            if v is None:
                continue
            if isinstance(v, (int, float)):
                n.inputs[i].default_value = v
            else:
                nt.links.new(v, n.inputs[i])
        return n.outputs[0]
    lw = nt.nodes.new("ShaderNodeLayerWeight")
    lw.inputs["Blend"].default_value = 0.5
    rim = M("POWER", lw.outputs["Facing"], 2.4)
    tc = nt.nodes.new("ShaderNodeTexCoord")
    # flowing energy bands along the body
    wv = nt.nodes.new("ShaderNodeTexWave")
    wv.wave_type = "BANDS"
    wv.bands_direction = "Y"
    wv.inputs["Scale"].default_value = 1.6
    wv.inputs["Distortion"].default_value = 6.0
    wv.inputs["Detail"].default_value = 3.0
    nt.links.new(tc.outputs["Object"], wv.inputs["Vector"])
    wv.name = "flow"
    band = M("POWER", wv.outputs["Fac"], 10.0)
    nz = nt.nodes.new("ShaderNodeTexNoise")
    nz.inputs["Scale"].default_value = 4.0
    nz.inputs["Detail"].default_value = 4.0
    nt.links.new(tc.outputs["Object"], nz.inputs["Vector"])
    body = M("ADD", M("MULTIPLY", rim, 1.6), 0.22)
    body = M("ADD", body, M("MULTIPLY", band, 0.18))
    body = M("ADD", body, M("MULTIPLY", M("POWER", nz.outputs["Fac"], 3.0), 0.5))
    em = nt.nodes.new("ShaderNodeEmission")
    em.inputs[0].default_value = (*col, 1)
    nt.links.new(M("MULTIPLY", body, 3.2), em.inputs[1])
    tr = nt.nodes.new("ShaderNodeBsdfTransparent")
    add = nt.nodes.new("ShaderNodeAddShader")
    nt.links.new(em.outputs[0], add.inputs[0])
    nt.links.new(tr.outputs[0], add.inputs[1])
    nt.links.new(add.outputs[0], out.inputs[0])
    _MATS[key] = m
    return m


def solid_mat(col, key, alpha=1.0, glow=1.2):
    """Opaque-ish coloured material with a soft glow: reads on bright skies (holo_mat only adds light)."""
    if key in _MATS:
        return _MATS[key]
    m = bpy.data.materials.new("solid_" + key)
    m.use_nodes = True
    nt = m.node_tree
    p = nt.nodes["Principled BSDF"]
    p.inputs["Base Color"].default_value = (*col, 1)
    p.inputs["Roughness"].default_value = 0.35
    p.inputs["Emission Color"].default_value = (*col, 1)
    p.inputs["Emission Strength"].default_value = glow
    p.inputs["Coat Weight"].default_value = 0.4
    if alpha < 1.0:
        p.inputs["Alpha"].default_value = alpha
        m.surface_render_method = "BLENDED"
    _MATS[key] = m
    return m


class MB:
    def __init__(self, name, mat):
        self.mb = bpy.data.metaballs.new(name)
        self.mb.resolution = 0.05
        self.mb.render_resolution = 0.022
        self.mb.threshold = 0.6
        self.ob = bpy.data.objects.new(name, self.mb)
        bpy.context.scene.collection.objects.link(self.ob)
        self.mb.materials.append(mat)

    def e(self, p, r, s=(1, 1, 1), neg=False, kind="ELLIPSOID", rot=None):
        el = self.mb.elements.new()
        el.type = kind
        el.co = p
        # s = intended semi-axes; Blender ellipsoid extent = radius * size, surface shows inside the field
        mx = max(s)
        el.radius = mx * 1.3
        el.size_x, el.size_y, el.size_z = (v / mx for v in s)
        el.stiffness = 2.0
        if rot is not None:
            el.rotation = rot
        el.use_negative = neg
        return el

    def chain(self, pts, r0, r1, s=(1, 1, 1), n=None):
        """Tube of balls along a polyline, radius r0 -> r1."""
        n = n or len(pts)
        pts = [Vector(p) for p in pts]
        L = [0.0]
        for a, b in zip(pts, pts[1:]):
            L.append(L[-1] + (b - a).length)
        steps = max(2, int(L[-1] / (min(r0, r1) * 0.8)) + 1)
        for k in range(steps):
            d = L[-1] * k / (steps - 1)
            i = max(j for j in range(len(L)) if L[j] <= d + 1e-9)
            i = min(i, len(pts) - 2)
            u = (d - L[i]) / max(L[i + 1] - L[i], 1e-6)
            p = pts[i].lerp(pts[i + 1], u)
            f = k / (steps - 1)
            rr = r0 + (r1 - r0) * f
            self.e(tuple(p), rr, (rr, rr, rr))


def rotq(axis, ang):
    from mathutils import Quaternion
    return Quaternion(axis, ang)


def bird(m, t, span=1.0, tail=1.0, neck=0.0, crest=0.0, beak=0.25, plump=1.0, flap_speed=2.6, long_tail=False):
    f = math.sin(t * flap_speed * 2 * math.pi / 2.6)
    m.e((0, 0, 0), 0.55, (0.42 * plump, 0.95, 0.42 * plump))
    hy, hz = -0.85 - neck * 0.5, 0.32 + neck * 1.1
    if neck:
        m.chain([(0, -0.6, 0.2), (0, -0.85, 0.6 * neck + 0.3), (0, -0.85 - neck * 0.4, hz)], 0.18, 0.15)
    m.e((0, hy, hz), 0.42, (0.36, 0.38, 0.36))
    m.e((0, hy - 0.36 - beak * 0.4, hz - 0.05), 0.14, (0.08, 0.1 + beak * 0.45, 0.07))
    if crest:
        for k in range(3):
            m.e((0, hy + 0.05 + 0.12 * k, hz + 0.32 + 0.12 * k * crest), 0.12, (0.04, 0.12, 0.2 * crest))
    for s in (-1, 1):
        pts = []
        n = 14
        for k in range(n):
            u = (k + 1) / n
            ang = f * 0.8 * u
            x = s * (0.25 + u * 1.9 * span) * math.cos(ang)
            z = 0.05 + (u * 1.9 * span) * math.sin(ang) * 0.9
            chord = (0.62 - 0.38 * u ** 1.5) * (1.0 + 0.25 * span)
            m.e((x, 0.1 + 0.45 * u, z), 0.4, (0.22 * span, chord, 0.09))
            if k % 2 == 0:   # primary feathers fan out at the trailing edge
                m.e((x, 0.15 + 0.45 * u + chord * 0.9, z - 0.02), 0.3, (0.1, 0.28 * (1 - 0.4 * u), 0.07))
    nt = 4 if not long_tail else 7
    for k in range(nt):
        u = (k + 1) / nt
        L = (0.9 if not long_tail else 2.6) * tail
        sway = 0.15 * math.sin(t * 2 + u * 3) * u
        m.e((sway, 0.75 + u * L, -0.08 - 0.15 * u * (1 if long_tail else 0.4)), 0.32, (0.16 + 0.2 * u * (1 if long_tail else 0.5), 0.3 + 0.1 * L, 0.08))


def swimmer(m, t, kind):
    ph = t * 1.6
    if kind == "whale":
        n = 12
        for k in range(n):
            u = k / (n - 1)
            y = -2.6 + u * 5.8
            z = 0.25 * math.sin(ph - u * 2.2) * u
            r = 1.05 * (1 - u) ** 0.6 * (1 - 0.35 * (1 - u) ** 6) + 0.12
            m.e((0, y, z), 0.9, (r * 0.95, 0.55, r * 0.8))
        m.e((0, -2.4, -0.35), 0.8, (0.8, 0.9, 0.45))          # lower jaw
        for s in (-1, 1):
            m.e((s * 1.55, -1.3, -0.55), 0.5, (1.25, 0.32, 0.07), rot=rotq((0, 1, 0), s * 0.5) @ rotq((0, 0, 1), s * 0.35))
            m.e((s * 0.85, 3.35, 0.32 * math.sin(ph - 2.2)), 0.5, (0.95, 0.42, 0.06), rot=rotq((0, 0, 1), -s * 0.45))
        m.e((0, 1.3, 0.75), 0.35, (0.06, 0.35, 0.3))         # small dorsal fin
    elif kind == "dolphin":
        for k in range(10):
            u = k / 9
            y = -1.4 + u * 3.2
            z = 0.18 * math.sin(ph * 1.6 - u * 2.5) * u
            r = 0.5 * math.sin(math.pi * min(1, u * 1.2 + 0.08)) + 0.06
            m.e((0, y, z), 0.6, (r * 0.85, 0.4, r))
        m.e((0, -1.75, -0.05), 0.2, (0.1, 0.35, 0.1))         # beak
        m.e((0, 0.0, 0.62), 0.4, (0.05, 0.32, 0.38), rot=rotq((1, 0, 0), 0.5))
        for s in (-1, 1):
            m.e((s * 0.5, -0.6, -0.35), 0.35, (0.5, 0.18, 0.05), rot=rotq((0, 1, 0), s * 0.6))
            m.e((s * 0.42, 1.95, 0.2 * math.sin(ph * 1.6 - 2.5)), 0.35, (0.45, 0.25, 0.05), rot=rotq((0, 0, 1), -s * 0.5))
    elif kind == "koi":
        for k in range(9):
            u = k / 8
            y = -1.0 + u * 2.4
            x = 0.2 * math.sin(ph * 2 - u * 3) * u
            r = 0.45 * math.sin(math.pi * min(1, u * 1.1 + 0.1)) + 0.05
            m.e((x, y, 0), 0.55, (r * 0.75, 0.35, r))
        for s in (-1, 1):
            m.e((s * 0.42, -0.4, -0.2), 0.3, (0.4, 0.25, 0.04), rot=rotq((0, 1, 0), s * 0.7))
            m.e((s * 0.1 - 1.2 * 0, -1.25, -0.08), 0.06, (0.02, 0.25, 0.02))      # whiskers
        # long flowing veil tail
        for k in range(8):
            u = (k + 1) / 8
            x = 0.5 * math.sin(ph * 2 - 3 - u * 2.5) * u
            for s in (-1, 1):
                m.e((x + s * 0.25 * u, 1.45 + u * 1.5, s * 0.15 * u), 0.3, (0.2 + 0.25 * u, 0.3, 0.04))
        m.e((0, 0.1, 0.42), 0.3, (0.04, 0.6, 0.18))


def quad(m, t, kind):
    """Four-legged spirits: fox, bear, hare, stag, lynx, beaver."""
    P = dict(fox=dict(bl=1.1, bh=0.45, leg=0.55, head=0.42, snout=0.55, ear=0.45, tail=1.4),
             bear=dict(bl=1.25, bh=0.85, leg=0.55, head=0.6, snout=0.3, ear=0.18, tail=0.1),
             hare=dict(bl=0.75, bh=0.5, leg=0.35, head=0.38, snout=0.2, ear=0.9, tail=0.15),
             stag=dict(bl=1.25, bh=0.55, leg=1.15, head=0.4, snout=0.45, ear=0.3, tail=0.2),
             lynx=dict(bl=1.05, bh=0.5, leg=0.6, head=0.45, snout=0.2, ear=0.38, tail=0.25),
             beaver=dict(bl=1.0, bh=0.6, leg=0.22, head=0.42, snout=0.22, ear=0.1, tail=0.8))[kind]
    stride = math.sin(t * 2 * math.pi * 1.1)
    bob = 0.04 * abs(stride)
    z0 = P["leg"] + P["bh"] * 0.6 + bob
    bl, bh = P["bl"], P["bh"]
    m.e((0, -bl * 0.35, z0 + 0.05), 0.7, (bh * 0.75, bl * 0.5, bh * 0.8))      # chest
    m.e((0, bl * 0.4, z0), 0.7, (bh * 0.7, bl * 0.5, bh * 0.72))             # hips
    hy, hz = -bl * 0.95, z0 + bh * 0.75 + (0.35 if kind == "stag" else 0.15)
    if kind == "stag":
        m.chain([(0, -bl * 0.55, z0 + 0.2), (0, hy + 0.15, hz - 0.1)], 0.22, 0.18)
    m.e((0, hy, hz), 0.6, (P["head"] * 0.8, P["head"], P["head"] * 0.8))
    m.e((0, hy - P["head"] * 0.7 - P["snout"] * 0.4, hz - 0.1), 0.35, (P["head"] * 0.4, P["snout"] * 0.6 + 0.12, P["head"] * 0.35))
    for s in (-1, 1):
        if kind == "hare":
            m.e((s * 0.14, hy + 0.15, hz + 0.75), 0.4, (0.1, 0.13, P["ear"] * 0.55), rot=rotq((0, 1, 0), s * 0.25 + 0.15 * math.sin(t * 2)))
        elif P["ear"] > 0.15:
            m.e((s * P["head"] * 0.5, hy + 0.08, hz + P["head"] * 0.7), 0.3, (0.12, 0.06, P["ear"] * 0.5), rot=rotq((0, 1, 0), s * 0.3))
            if kind == "lynx":
                m.e((s * P["head"] * 0.62, hy + 0.08, hz + P["head"] * 0.7 + P["ear"] * 0.55), 0.12, (0.02, 0.02, 0.15))
        else:
            m.e((s * P["head"] * 0.6, hy + 0.1, hz + P["head"] * 0.6), 0.25, (0.14, 0.08, 0.14))
    if kind == "stag":
        for s in (-1, 1):
            base = Vector((s * 0.18, hy + 0.1, hz + 0.35))
            tip = base + Vector((s * 0.55, 0.25, 0.95))
            m.chain([base, base + Vector((s * 0.25, 0.1, 0.45)), tip], 0.07, 0.04)
            for k in range(3):
                u = 0.35 + 0.25 * k
                p = base.lerp(tip, u)
                m.chain([p, p + Vector((s * 0.12, -0.25, 0.3))], 0.05, 0.03)
    # legs
    for fy, ph in ((-bl * 0.4, 0.0), (bl * 0.45, math.pi)):
        for s in (-1, 1):
            sw = 0.3 * math.sin(t * 2 * math.pi * 1.1 + ph + (0 if s > 0 else math.pi))
            top = Vector((s * bh * 0.35, fy, z0 - 0.1))
            foot = Vector((s * bh * 0.35, fy + sw * P["leg"], 0.06))
            knee = top.lerp(foot, 0.5) + Vector((0, -0.05, 0))
            r = 0.17 if kind not in ("bear", "beaver") else 0.24
            m.chain([top, knee, foot], r, r * 0.7)
    # tails
    if kind == "fox":
        for k in range(7):
            u = (k + 1) / 7
            sway = 0.25 * math.sin(t * 2.2 - u * 1.5) * u
            r = 0.28 + 0.25 * math.sin(u * math.pi * 0.85)
            m.e((sway, bl * 0.7 + u * 1.1, z0 + 0.1 + 0.55 * u - 0.15 * u * u), 0.6, (r * 0.75, 0.35, r * 0.75))
    elif kind == "beaver":
        m.e((0, bl * 0.85 + 0.45, 0.2), 0.5, (0.32, 0.55, 0.06))
    elif kind in ("hare", "bear", "lynx", "stag"):
        m.e((0, bl * 0.82, z0 + bh * 0.3), 0.3, (0.16, 0.14, 0.16))


def insect(m, t, kind):
    f = math.sin(t * 2 * math.pi * 1.4)
    m.chain([(0, -0.5, 0.05), (0, 0.0, 0.0), (0, 0.9, -0.08)], 0.14, 0.09)
    m.e((0, -0.6, 0.08), 0.18, (0.13, 0.13, 0.13))
    for s in (-1, 1):
        m.chain([(s * 0.05, -0.65, 0.18), (s * 0.25, -1.1, 0.55)], 0.03, 0.025)
        m.e((s * 0.27, -1.12, 0.57), 0.06, (0.05, 0.05, 0.05))
        a = 0.9 * f
        for big, (dy, sx, sy) in ((1, (-0.15, 0.95, 0.75)), (0, (0.45, 0.7, 0.55))):
            if kind == "moth":
                sx *= 1.1
            cx = s * (0.15 + sx * 0.8) * math.cos(a)
            cz = sx * 0.8 * math.sin(a) + 0.05
            m.e((cx, dy, cz), 0.6, (sx * 0.75, sy * 0.75, 0.08), rot=rotq((0, 1, 0), -s * a))


def dragon(m, t):
    ph = t * 1.4
    pts = []
    for k in range(26):
        u = k / 25
        y = -2.2 + u * 6.5
        x = 0.55 * math.sin(ph - u * 4.5) * (0.3 + u)
        z = 0.35 * math.sin(ph * 0.8 - u * 3.0)
        pts.append(Vector((x, y, z)))
    for k, p in enumerate(pts):
        u = k / 25
        r = 0.42 * (1 - u) ** 0.7 + 0.06
        m.e(tuple(p), 0.55, (r, 0.35, r))
        if k % 3 == 0 and k < 22:
            m.e(tuple(p + Vector((0, 0, r * 0.9))), 0.18, (0.03, 0.12, 0.16))   # spines
    h = pts[0]
    m.e(tuple(h + Vector((0, -0.4, 0.1))), 0.55, (0.36, 0.55, 0.3))
    m.e(tuple(h + Vector((0, -0.95, 0.0))), 0.35, (0.2, 0.4, 0.15))
    for s in (-1, 1):
        m.chain([h + Vector((s * 0.15, -0.2, 0.3)), h + Vector((s * 0.45, 0.4, 0.8)), h + Vector((s * 0.5, 0.9, 1.0))], 0.06, 0.03)
        m.chain([h + Vector((s * 0.2, -1.1, -0.05)), h + Vector((s * 0.6, -1.2, -0.4)), h + Vector((s * 0.9, -0.9, -0.7))], 0.04, 0.02)  # whiskers
        f = math.sin(ph * 1.5)
        root = pts[5]
        for k in range(5):
            u = (k + 1) / 5
            a = 0.6 * f * u
            m.e((root.x + s * (0.3 + 1.7 * u) * math.cos(a), root.y + 0.2 + 0.4 * u, root.z + 0.3 + 1.7 * u * math.sin(a) * 0.8),
                0.45, (0.32, 0.6 - 0.25 * u, 0.04))
        for leg in (4, 12):
            p = pts[leg]
            m.chain([p, p + Vector((s * 0.45, -0.1, -0.45)), p + Vector((s * 0.55, -0.3, -0.75))], 0.12, 0.07)


KINDS = {
    "whale": ("swim", {}), "dolphin": ("swim", {}), "koi": ("swim", {}),
    "hawk": ("bird", dict(span=1.4, tail=0.9, beak=0.25)),
    "nightingale": ("bird", dict(span=0.9, tail=1.1, beak=0.18, plump=1.1)),
    "phoenix": ("bird", dict(span=1.5, tail=1.0, crest=1.0, long_tail=True)),
    "owl": ("bird", dict(span=1.2, tail=0.6, beak=0.08, plump=1.35)),
    "hummingbird": ("bird", dict(span=0.7, tail=0.7, beak=1.4, flap_speed=9.0)),
    "swan": ("bird", dict(span=1.5, tail=0.6, neck=1.0, beak=0.3, plump=1.2)),
    "parrot": ("bird", dict(span=1.1, tail=1.0, crest=0.6, beak=0.3, long_tail=True)),
    "fox": ("quad", {}), "bear": ("quad", {}), "hare": ("quad", {}), "stag": ("quad", {}),
    "lynx": ("quad", {}), "beaver": ("quad", {}),
    "butterfly": ("insect", {}), "moth": ("insect", {}),
    "dragon": ("dragon", {}),
}


def spirit(kind, col, t, name=None, key=None):
    m = MB(name or ("sp_" + kind), holo_mat(col, key or kind))
    fam, kw = KINDS[kind]
    if fam == "swim":
        swimmer(m, t, kind)
    elif fam == "bird":
        bird(m, t, **kw)
    elif fam == "quad":
        quad(m, t, kind)
    elif fam == "insect":
        insect(m, t, kind)
    else:
        dragon(m, t)
    m.ob["kind"] = kind
    # energy bands drift along the body over time
    mat = m.mb.materials[0]
    fl = mat.node_tree.nodes.get("flow")
    if fl:
        fl.inputs["Phase Offset"].default_value = -t * 2.5
    return m.ob


def fairy(name, wing_col, t, sitting=True, pose=None, solid=False):
    """Tiny glowing fairy (about 1 unit tall at scale 1): warm light body, see-through wings.
    solid=True: coloured, mostly opaque body and wings that stay visible on a bright sky."""
    import bmesh
    if solid:
        tint = tuple(0.55 * c + 0.45 * w for c, w in zip((1.0, 0.8, 0.66), wing_col))
        body_m = solid_mat(tint, "fairy_sbody_" + name, 1.0, 0.9)
        wing_m = solid_mat(wing_col, "fairy_swing_" + name, 0.72, 2.2)
    else:
        body_m = holo_mat((1.0, 0.86, 0.62), "fairy_body")
        wing_m = holo_mat(wing_col, "fairy_wing_" + name)
    m = MB(name, body_m)
    m.e((0, 0, 0.88), 0.18, (0.175, 0.165, 0.175))              # big cute head
    m.e((0, 0.06, 0.97), 0.13, (0.15, 0.13, 0.12))              # hair
    m.e((0, 0.12, 1.08), 0.07, (0.075, 0.075, 0.075))           # bun
    for s_ in (-1, 1):
        m.e((s_ * 0.15, 0.03, 0.82), 0.07, (0.06, 0.07, 0.12))  # side hair
    cute_eyes(m.ob, [(-0.06, -0.165, 0.87), (0.06, -0.165, 0.87)], 0.03)
    m.chain([(0, 0, 0.74), (0, 0, 0.62)], 0.045, 0.06)          # neck / chest
    m.e((0, 0, 0.5), 0.15, (0.12, 0.09, 0.15))                  # dress top
    m.e((0, 0, 0.36), 0.2, (0.2, 0.17, 0.11))                   # skirt
    sw = math.sin(t * 2.2)
    for s in (-1, 1):
        if pose == "dive":        # superhero dive: arms reach forward, legs trail behind
            m.chain([(s * 0.1, 0, 0.64), (s * 0.12, -0.16, 0.74), (s * 0.09, -0.26, 0.86)], 0.03, 0.025)
            m.chain([(s * 0.06, 0.02, 0.3), (s * 0.07, 0.14, 0.16), (s * 0.06, 0.3, 0.1 + 0.05 * s)], 0.04, 0.03)
            continue
        if pose == "glide":       # arms spread wide like wings, one knee bent
            m.chain([(s * 0.1, 0, 0.64), (s * 0.25, -0.02, 0.66), (s * 0.38, 0.0, 0.7 + 0.04 * sw * s)], 0.03, 0.025)
            m.chain([(s * 0.06, 0, 0.3), (s * 0.07, 0.08 + 0.08 * (s > 0), 0.12), (s * 0.06, 0.2 + 0.12 * (s > 0), 0.1)], 0.04, 0.03)
            continue
        if pose == "twirl":       # happy spin, both arms up, legs kicked back
            m.chain([(s * 0.1, 0, 0.66), (s * 0.18, -0.02, 0.84), (s * 0.2, -0.04, 1.02)], 0.03, 0.025)
            m.chain([(s * 0.06, 0, 0.3), (s * 0.1, 0.12, 0.16), (s * 0.08, 0.06 + 0.1 * s, -0.02)], 0.04, 0.03)
            continue
        if pose == "swoop":       # one arm forward, one back, swooping turn
            m.chain([(s * 0.1, 0, 0.64), (s * 0.18, -0.12 * s, 0.7), (s * 0.22, -0.24 * s, 0.78)], 0.03, 0.025)
            m.chain([(s * 0.06, 0.02, 0.3), (s * 0.07, 0.16, 0.18), (s * 0.06, 0.3, 0.14 - 0.06 * s)], 0.04, 0.03)
            continue
        m.chain([(s * 0.1, 0, 0.62), (s * 0.2, -0.05, 0.48), (s * 0.24, -0.1, 0.38 + 0.03 * sw * s)], 0.03, 0.025)
        if sitting:
            m.chain([(s * 0.06, 0, 0.32), (s * 0.08, -0.22, 0.28), (s * 0.08, -0.25 + 0.04 * math.sin(t * 3 + s), 0.05)], 0.04, 0.03)
        else:
            m.chain([(s * 0.06, 0, 0.3), (s * 0.07, 0.03, 0.0)], 0.04, 0.03)
    m.ob["kind"] = "fairy"
    flap = math.sin(t * 2 * math.pi * 3.2)
    for s in (-1, 1):
        for up, (sx, sz) in ((1, (0.42, 0.5)), (-1, (0.3, 0.32))):
            bm = bmesh.new()
            bmesh.ops.create_uvsphere(bm, u_segments=28, v_segments=14, radius=1.0)
            for v in bm.verts:
                v.co = Vector((v.co.x * sx * 0.5 + s * sx * 0.5, v.co.y * 0.006, v.co.z * sz * 0.5 + up * sz * 0.45))
            me = bpy.data.meshes.new(f"{name}_w")
            bm.to_mesh(me)
            bm.free()
            me.materials.append(wing_m)
            wo = bpy.data.objects.new(f"{name}_w{s}{up}", me)
            bpy.context.scene.collection.objects.link(wo)
            wo.parent = m.ob
            wo.location = (s * 0.03, 0.08, 0.6)
            wo.rotation_euler = (0, 0, s * (0.5 + 0.45 * flap) - s * 0.0)
            wo["kind"] = "fairy"
            wo["wing_s"] = s
    return m.ob


_EYE = {}


def _eye_mats():
    if not _EYE:
        _EYE["iris"] = bpy.data.materials.new("cute_iris")
        m = _EYE["iris"]
        m.use_nodes = True
        p = m.node_tree.nodes["Principled BSDF"]
        p.inputs["Base Color"].default_value = (0.01, 0.012, 0.03, 1)
        p.inputs["Roughness"].default_value = 0.05
        p.inputs["Coat Weight"].default_value = 1.0
        _EYE["hi"] = bpy.data.materials.new("cute_hi")
        h = _EYE["hi"]
        h.use_nodes = True
        ph = h.node_tree.nodes["Principled BSDF"]
        ph.inputs["Emission Color"].default_value = (1, 1, 1, 1)
        ph.inputs["Emission Strength"].default_value = 12.0
    return _EYE["iris"], _EYE["hi"]


def _sphere_obj(name, r, sx, sy, sz, mat, parent, loc):
    import bmesh
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=20, v_segments=12, radius=1.0)
    for v in bm.verts:
        v.co = Vector((v.co.x * r * sx, v.co.y * r * sy, v.co.z * r * sz))
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    for pl in me.polygons:
        pl.use_smooth = True
    me.materials.append(mat)
    o = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(o)
    o.parent = parent
    o.location = loc
    o["kind"] = "eye"
    return o


def cute_eyes(parent, spots, r):
    """Big glossy dark eyes with two white sparkles: the 'cute' signal."""
    iris, hi = _eye_mats()
    for i, (x, y, z) in enumerate(spots):
        _sphere_obj(f"{parent.name}_eye{i}", r, 0.85, 0.45, 1.1, iris, parent, (x, y, z))
        _sphere_obj(f"{parent.name}_hi{i}", r * 0.32, 1, 0.6, 1, hi, parent, (x + r * 0.3, y - r * 0.4, z + r * 0.35))
        _sphere_obj(f"{parent.name}_hj{i}", r * 0.15, 1, 0.6, 1, hi, parent, (x - r * 0.3, y - r * 0.4, z - r * 0.4))


CHIBI = ("fox", "bunny", "owl", "dragon", "cat", "fawn")


def chibi(kind, col, t, name=None):
    """Cute baby spirit (about 1 unit tall): big head, tiny body, glossy eyes, soft glowing jelly body."""
    key = "chibi_" + "_".join(f"{c:.2f}" for c in col)
    if key not in _MATS:
        holo_mat(col, key)
        m_ = _MATS[key]
        nt = m_.node_tree
        # softer, fuller glow than the big spirits: more body, less wireframe rim
        for n in nt.nodes:
            if n.type == "MATH" and n.operation == "ADD" and abs(n.inputs[1].default_value - 0.22) < 1e-6:
                n.inputs[1].default_value = 0.32
            if n.type == "MATH" and n.operation == "MULTIPLY" and abs(n.inputs[1].default_value - 3.2) < 1e-6:
                n.inputs[1].default_value = 1.5
    m = MB(name or ("chibi_" + kind), _MATS[key])
    bob = 0.05 * math.sin(t * 2.6)
    hz = 0.78 + bob
    m.e((0, 0, hz), 0.42, (0.42, 0.38, 0.38))                        # head
    m.e((0, 0.02, 0.34 + bob * 0.6), 0.3, (0.26, 0.24, 0.3))         # body
    for s in (-1, 1):
        m.e((s * 0.14, -0.12, 0.12 + bob * 0.4), 0.11, (0.09, 0.1, 0.09))   # little paws
        m.e((s * 0.2, -0.1, 0.42 + bob * 0.5), 0.09, (0.08, 0.08, 0.09))
    ear_t = 0.08 * math.sin(t * 3.1)
    if kind in ("fox", "cat"):
        tall = 0.26 if kind == "fox" else 0.17
        for s in (-1, 1):
            m.e((s * 0.24, 0.02, hz + 0.36), 0.2, (0.11, 0.06, tall), rot=rotq((0, 1, 0), s * (0.3 + ear_t)))
        m.e((0, -0.36, hz - 0.08), 0.12, (0.12, 0.1, 0.08))           # snout
        if kind == "fox":
            for k in range(6):
                u = (k + 1) / 6
                sw = 0.18 * math.sin(t * 2.4 - u * 2) * u
                r_ = 0.13 + 0.12 * math.sin(u * math.pi * 0.9)
                m.e((sw + 0.1 * u, 0.3 + 0.25 * u, 0.3 + 0.45 * u - 0.1 * u * u), 0.3, (r_, r_ * 0.9, r_))
        else:
            m.chain([(0, 0.25, 0.2), (0.15, 0.45, 0.35), (0.1 + 0.08 * math.sin(t * 2), 0.5, 0.65)], 0.06, 0.05)
    elif kind == "bunny":
        for s in (-1, 1):
            m.e((s * 0.13, 0.05, hz + 0.52), 0.3, (0.08, 0.05, 0.3), rot=rotq((0, 1, 0), s * (0.15 + ear_t)) @ rotq((1, 0, 0), 0.15))
        m.e((0, 0.3, 0.25), 0.12, (0.12, 0.12, 0.12))
    elif kind == "owl":
        for s in (-1, 1):
            m.e((s * 0.25, 0.02, hz + 0.3), 0.1, (0.07, 0.05, 0.1), rot=rotq((0, 1, 0), s * 0.5))
            f = 0.6 * math.sin(t * 2 * math.pi * 2.2)
            m.e((s * (0.3 + 0.12 * math.cos(f)), 0.05, 0.42 + 0.15 * math.sin(f)), 0.25, (0.08, 0.16, 0.22), rot=rotq((0, 1, 0), s * (0.5 + f)))
        m.e((0, -0.38, hz - 0.08), 0.05, (0.04, 0.05, 0.05))
    elif kind == "dragon":
        for s in (-1, 1):
            m.e((s * 0.18, 0.08, hz + 0.36), 0.1, (0.05, 0.05, 0.14), rot=rotq((0, 1, 0), s * 0.35) @ rotq((1, 0, 0), 0.4))
            f = 0.7 * math.sin(t * 2 * math.pi * 1.6)
            m.e((s * (0.38 + 0.12 * math.cos(f)), 0.2, 0.55 + 0.14 * math.sin(f)), 0.3, (0.24, 0.16, 0.035), rot=rotq((0, 1, 0), s * (0.3 + f)))
        m.chain([(0, 0.25, 0.22), (0.12 * math.sin(t * 2), 0.55, 0.18), (0.2 * math.sin(t * 2 - 1), 0.8, 0.3)], 0.09, 0.04)
        m.e((0, -0.33, hz - 0.1), 0.13, (0.13, 0.12, 0.09))
    elif kind == "fawn":
        for s in (-1, 1):
            m.e((s * 0.36, 0.02, hz + 0.12), 0.15, (0.17, 0.05, 0.08), rot=rotq((0, 1, 0), s * (-0.4 + ear_t)))
            m.e((s * 0.1, 0.0, hz + 0.36), 0.05, (0.035, 0.035, 0.07))   # antler nubs
        m.e((0, -0.34, hz - 0.1), 0.12, (0.11, 0.11, 0.08))
        m.e((0, 0.3, 0.32), 0.07, (0.07, 0.06, 0.07))
    m.ob["kind"] = "chibi"
    cute_eyes(m.ob, [(-0.15, -0.355, hz + 0.02), (0.15, -0.355, hz + 0.02)], 0.075)
    return m.ob


# ---------------------------------------------------------------- flying flock
POSE_TILT = {"dive": (1.25, 0.0), "glide": (1.05, 0.45), "twirl": (0.15, 0.0), "swoop": (0.9, -0.55)}
FLOCK_COLS = [(0.25, 0.85, 1.0), (1.0, 0.3, 0.75), (0.6, 0.35, 1.0), (1.0, 0.72, 0.2), (0.35, 1.0, 0.6), (1.0, 0.45, 0.35)]


def _yaw_to(p, q):
    d = q - p
    return math.atan2(d.y, d.x) + math.pi / 2


def flying_flock(cam, t, n_fairy=7, n_chibi=3, seed=1, dmin=12.0, dmax=30.0, size=0.45, y_lo=0.15, y_hi=0.85, spread=0.95, **_):
    """Small fairies and spirits roaming the whole sky part of the view: spread evenly across the frame
    (one per screen column, jittered), each with its own flying pose, bank angle and heading, and a short faint trail."""
    import random
    import bmesh
    bpy.context.view_layer.update()
    cm = cam.matrix_world.to_3x3()
    fwd = (cm @ Vector((0, 0, -1))).normalized()
    right = (cm @ Vector((1, 0, 0))).normalized()
    up = (cm @ Vector((0, 1, 0))).normalized()
    sc_ = bpy.context.scene.render
    aspect = sc_.resolution_x / sc_.resolution_y
    tx = cam.data.sensor_width / (2 * cam.data.lens)
    ty = tx / aspect
    rr = random.Random(seed)
    n = n_fairy + n_chibi
    cols_x = [(-spread + (2 * spread) * (i + 0.5) / n) for i in range(n)]
    rr.shuffle(cols_x)
    poses = ["glide", "dive", "swoop", "twirl", "glide", "swoop", "dive"]
    objs = []
    for k in range(n):
        x = cols_x[k] + rr.uniform(-0.35, 0.35) * spread / n
        y = y_lo + (y_hi - y_lo) * ((k * 0.618 + rr.random() * 0.3) % 1.0)
        d = rr.uniform(dmin, dmax)
        p = cam.location + fwd * d + right * x * d * tx + up * y * d * ty
        ang = rr.uniform(0, 2 * math.pi)
        dirv = (right * math.cos(ang) + up * 0.3 * math.sin(ang) + fwd * rr.uniform(-0.5, 0.5)).normalized()
        col = FLOCK_COLS[k % len(FLOCK_COLS)]
        if k < n_fairy:
            pose = poses[k % len(poses)]
            o = fairy(f"flyfairy{k}", col, t + k * 0.37, sitting=False, pose=pose, solid=True)
            pitch, roll = POSE_TILT[pose]
            roll *= 1 if rr.random() < 0.5 else -1
            scl = size * rr.uniform(0.85, 1.15)
        else:
            pose = None
            kind = ["owl", "dragon", "owl", "dragon"][k - n_fairy]
            o = chibi(kind, [(0.55, 0.8, 1.0), (0.45, 1.0, 0.65), (1.0, 0.65, 0.9), (1.0, 0.8, 0.4)][k - n_fairy], t + k, name=f"flychibi{k}")
            pitch, roll = 0.35, rr.uniform(-0.5, 0.5)
            scl = size * 0.6 * rr.uniform(0.85, 1.1)
        o.location = p
        o.rotation_mode = "XYZ"
        o.rotation_euler = (pitch, roll, _yaw_to(p, p + dirv) + (t * 3.0 if pose == "twirl" else 0.0))
        o.scale = (scl, scl, scl)
        tm = emit_trail_mat(col)                      # short faint sparkle trail
        bm = bmesh.new()
        side = dirv.cross(fwd).normalized()
        bend = rr.uniform(-0.6, 0.6)
        for i in range(1, 11):
            u = i / 10
            q = p - dirv * (u * 1.4 * scl) + side * bend * (u ** 2) * 0.6 * scl + Vector((0, 0, 0.55 * scl))
            bmesh.ops.create_icosphere(bm, subdivisions=1, radius=0.025 * scl * (1 - u) + 0.004, matrix=Matrix.Translation(q))
        me = bpy.data.meshes.new(f"trail{k}")
        bm.to_mesh(me)
        bm.free()
        me.materials.append(tm)
        tr = bpy.data.objects.new(f"trail{k}", me)
        bpy.context.scene.collection.objects.link(tr)
        bpy.context.view_layer.update()
        tr.parent = o
        tr.matrix_parent_inverse = o.matrix_world.inverted()
        # motion data for animation: roam a big loop around p0 in the flight direction
        o["fly"] = True
        o["p0"] = list(p)
        o["dir"] = list(dirv)
        o["side"] = list(dirv.cross(up).normalized())
        o["rad"] = rr.uniform(2.5, 5.0) * (d / 12.0)
        o["spd"] = rr.uniform(0.9, 1.6) * (d / 12.0)
        o["ph"] = rr.uniform(0, 6.283)
        o["pitch"], o["roll"] = pitch, roll
        o["twirl"] = pose == "twirl"
        objs.append(o)
    return objs


_TRAIL = {}


def emit_trail_mat(col):
    k = tuple(round(c, 2) for c in col)
    if k in _TRAIL:
        return _TRAIL[k]
    m = bpy.data.materials.new("trail_%.2f_%.2f" % (col[0], col[1]))
    m.use_nodes = True
    nt = m.node_tree
    for n in list(nt.nodes):
        nt.nodes.remove(n)
    e = nt.nodes.new("ShaderNodeEmission")
    e.inputs["Color"].default_value = (*col, 1)
    e.inputs["Strength"].default_value = 3.0
    o = nt.nodes.new("ShaderNodeOutputMaterial")
    nt.links.new(e.outputs[0], o.inputs[0])
    _TRAIL[k] = m
    return m
