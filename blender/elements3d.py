"""Element spirits and fairies of the AI agents team (MoonSpirit Garden).

Most are slim sprites/fairies/wisps; only earth, bubble and cloud are chubby.
elem(kind, t, name) -> root empty; every object made is tagged ["kind"] so a frame loop can clear them.
Kinds: fire water flower wind star earth moon music leaf ice thunder bubble cloud crystal light team
"""
import math

import bmesh
import bpy
from mathutils import Matrix, Vector, Quaternion

import spirits3d as S

AGENT_SPIRITS = [
    ("Blaze the Animator", "fire", "fire spirit"),
    ("Finn the Footage Finder", "water", "water spirit"),
    ("Penny the Picker", "flower", "flower fairy"),
    ("Max the Market Scanner", "wind", "wind spirit"),
    ("Sid the Scout", "star", "star spirit"),
    ("Bruno the Breakdown Artist", "earth", "earth spirit"),
    ("Remy the Remaker", "moon", "moon spirit"),
    ("Nova the Narrator", "music", "music fairy"),
    ("Eddy the Editor", "leaf", "leaf spirit"),
    ("Rita the Reviewer", "ice", "ice spirit"),
    ("Felix the Fixer", "thunder", "thunder spirit"),
    ("Paige the Packager", "bubble", "bubble spirit"),
    ("Percy the Publisher", "cloud", "cloud spirit"),
    ("Ana the Analyst", "crystal", "crystal spirit"),
    ("Rosa, Will, Fiona & Tara", "team", "four little fairies"),
    ("Otto the Autopilot", "light", "light spirit"),
]

_M = {}


def _new(name):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    for n in list(nt.nodes):
        nt.nodes.remove(n)
    return m, nt, nt.nodes.new("ShaderNodeOutputMaterial")


def _math(nt, op, a, b=None, clamp=False):
    n = nt.nodes.new("ShaderNodeMath")
    n.operation = op
    n.use_clamp = clamp
    for i, v in enumerate((a, b)):
        if v is None:
            continue
        if isinstance(v, (int, float)):
            n.inputs[i].default_value = v
        else:
            nt.links.new(v, n.inputs[i])
    return n.outputs[0]


def soft(key, col, alpha=0.95, emit=0.9, rim=2.5, sss=0.5):
    """Soft glowing body: pastel, a little see-through in the middle, bright at the edges."""
    if key in _M:
        return _M[key]
    m, nt, out = _new("el_" + key)
    m.surface_render_method = "BLENDED"
    p = nt.nodes.new("ShaderNodeBsdfPrincipled")
    p.inputs["Base Color"].default_value = (*col, 1)
    p.inputs["Roughness"].default_value = 0.35
    p.inputs["Subsurface Weight"].default_value = sss
    p.inputs["Coat Weight"].default_value = 0.5
    p.inputs["Emission Color"].default_value = (*col, 1)
    lw = nt.nodes.new("ShaderNodeLayerWeight")
    lw.inputs["Blend"].default_value = 0.4
    nt.links.new(_math(nt, "MULTIPLY", _math(nt, "ADD", emit, _math(nt, "MULTIPLY", lw.outputs["Fresnel"], rim)), 0.85), p.inputs["Emission Strength"])
    nt.links.new(_math(nt, "ADD", alpha, _math(nt, "MULTIPLY", lw.outputs["Fresnel"], 1 - alpha), clamp=True), p.inputs["Alpha"])
    nt.links.new(p.outputs[0], out.inputs[0])
    _M[key] = m
    return m


def fire_mat():
    if "fire" in _M:
        return _M["fire"]
    m, nt, out = _new("el_fire")
    m.surface_render_method = "BLENDED"
    tc = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(tc.outputs["Object"], sep.inputs[0])
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.name = "scroll"
    nt.links.new(tc.outputs["Object"], mp.inputs[0])
    nz = nt.nodes.new("ShaderNodeTexNoise")
    nz.inputs["Scale"].default_value = 5.0
    nz.inputs["Detail"].default_value = 5
    nt.links.new(mp.outputs[0], nz.inputs["Vector"])
    hgt = _math(nt, "ADD", _math(nt, "MULTIPLY", sep.outputs[2], 1.1), _math(nt, "MULTIPLY", nz.outputs["Fac"], 0.5))
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    cr = ramp.color_ramp
    cr.elements[0].position, cr.elements[0].color = 0.2, (1.0, 0.95, 0.6, 1)
    cr.elements[1].position, cr.elements[1].color = 1.1, (0.9, 0.12, 0.02, 1)
    e = cr.elements.new(0.6)
    e.color = (1.0, 0.45, 0.05, 1)
    nt.links.new(hgt, ramp.inputs[0])
    em = nt.nodes.new("ShaderNodeEmission")
    nt.links.new(ramp.outputs[0], em.inputs[0])
    em.inputs[1].default_value = 4.0
    tr = nt.nodes.new("ShaderNodeBsdfTransparent")
    mix = nt.nodes.new("ShaderNodeMixShader")
    a = _math(nt, "SUBTRACT", 1.0, _math(nt, "MULTIPLY", _math(nt, "SUBTRACT", hgt, 0.75), 2.2, clamp=True), clamp=True)
    nt.links.new(a, mix.inputs[0])
    nt.links.new(tr.outputs[0], mix.inputs[1])
    nt.links.new(em.outputs[0], mix.inputs[2])
    nt.links.new(mix.outputs[0], out.inputs[0])
    _M["fire"] = m
    return m


def glass_mat(key, col, emit=0.8, rough=0.03, thin=0.0):
    if key in _M:
        return _M[key]
    m, nt, out = _new("el_" + key)
    m.surface_render_method = "BLENDED"
    p = nt.nodes.new("ShaderNodeBsdfPrincipled")
    p.inputs["Base Color"].default_value = (*col, 1)
    p.inputs["Roughness"].default_value = rough
    p.inputs["Transmission Weight"].default_value = 1.0
    p.inputs["IOR"].default_value = 1.33
    p.inputs["Emission Color"].default_value = (*col, 1)
    if thin:
        try:
            p.inputs["Thin Film Thickness"].default_value = thin
        except KeyError:
            pass
    lw = nt.nodes.new("ShaderNodeLayerWeight")
    lw.inputs["Blend"].default_value = 0.3
    nt.links.new(_math(nt, "ADD", emit * 0.4, _math(nt, "MULTIPLY", lw.outputs["Fresnel"], emit * 3)), p.inputs["Emission Strength"])
    nt.links.new(_math(nt, "ADD", 0.35, _math(nt, "MULTIPLY", lw.outputs["Fresnel"], 0.65)), p.inputs["Alpha"])
    nt.links.new(p.outputs[0], out.inputs[0])
    _M[key] = m
    return m


def cloud_mat():
    if "cloud" in _M:
        return _M["cloud"]
    m, nt, out = _new("el_cloud")
    p = nt.nodes.new("ShaderNodeBsdfPrincipled")
    p.inputs["Base Color"].default_value = (0.97, 0.97, 1.0, 1)
    p.inputs["Roughness"].default_value = 0.9
    p.inputs["Sheen Weight"].default_value = 1.0
    p.inputs["Subsurface Weight"].default_value = 0.6
    p.inputs["Emission Color"].default_value = (1.0, 0.9, 0.85, 1)
    p.inputs["Emission Strength"].default_value = 0.25
    tc = nt.nodes.new("ShaderNodeTexCoord")
    nz = nt.nodes.new("ShaderNodeTexNoise")
    nz.inputs["Scale"].default_value = 6
    nz.inputs["Detail"].default_value = 6
    nt.links.new(tc.outputs["Object"], nz.inputs["Vector"])
    b = nt.nodes.new("ShaderNodeBump")
    b.inputs["Strength"].default_value = 0.5
    nt.links.new(nz.outputs["Fac"], b.inputs["Height"])
    nt.links.new(b.outputs[0], p.inputs["Normal"])
    nt.links.new(p.outputs[0], out.inputs[0])
    _M["cloud"] = m
    return m


def earth_mats():
    if "earth" not in _M:
        m, nt, out = _new("el_earth")
        p = nt.nodes.new("ShaderNodeBsdfPrincipled")
        p.inputs["Roughness"].default_value = 0.7
        tc = nt.nodes.new("ShaderNodeTexCoord")
        vo = nt.nodes.new("ShaderNodeTexVoronoi")
        vo.inputs["Scale"].default_value = 6
        nt.links.new(tc.outputs["Object"], vo.inputs["Vector"])
        ramp = nt.nodes.new("ShaderNodeValToRGB")
        ramp.color_ramp.elements[0].color = (0.32, 0.22, 0.14, 1)
        ramp.color_ramp.elements[1].color = (0.62, 0.48, 0.34, 1)
        nt.links.new(vo.outputs["Distance"], ramp.inputs[0])
        nt.links.new(ramp.outputs[0], p.inputs["Base Color"])
        b = nt.nodes.new("ShaderNodeBump")
        b.inputs["Strength"].default_value = 0.4
        nt.links.new(vo.outputs["Distance"], b.inputs["Height"])
        nt.links.new(b.outputs[0], p.inputs["Normal"])
        p.inputs["Emission Color"].default_value = (1.0, 0.6, 0.25, 1)
        p.inputs["Emission Strength"].default_value = 0.15
        nt.links.new(p.outputs[0], out.inputs[0])
        _M["earth"] = m
        _M["moss"] = soft("moss", (0.25, 0.65, 0.12), alpha=1.0, emit=0.15, rim=0.6, sss=0.3)
    return _M["earth"], _M["moss"]


def emit(key, col, s):
    if key in _M:
        return _M[key]
    m, nt, out = _new("el_" + key)
    e = nt.nodes.new("ShaderNodeEmission")
    e.inputs[0].default_value = (*col, 1)
    e.inputs[1].default_value = s
    nt.links.new(e.outputs[0], out.inputs[0])
    _M[key] = m
    return m


# ------------------------------------------------------------------ mesh helpers
def _mesh(name, bm, mat, parent, loc=(0, 0, 0), rot=(0, 0, 0), smooth=True):
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    for p in me.polygons:
        p.use_smooth = smooth
    me.materials.append(mat)
    o = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(o)
    o.parent = parent
    o.location = loc
    o.rotation_euler = rot
    o["kind"] = "elem"
    return o


def _ell(sx, sy, sz, seg=24):
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=seg, v_segments=seg // 2, radius=1.0)
    for v in bm.verts:
        v.co = Vector((v.co.x * sx, v.co.y * sy, v.co.z * sz))
    return bm


def _dark():
    if "dark" not in _M:
        _M["dark"] = soft("dark", (0.03, 0.012, 0.02), alpha=1.0, emit=0.0, rim=0.0, sss=0.0)
    return _M["dark"]


def _mb(P, name, mat):
    m = S.MB(name, mat)
    m.ob.parent = P
    m.ob["kind"] = "elem"
    return m


def _arc(parent, name, x, y, z, w, h, up, r, mat):
    """Bead arc: up=True is a ^ (happy closed eye), False is a smile."""
    bm = bmesh.new()
    for i in range(11):
        a = math.radians(-70 + i * 14)
        zz = (math.cos(a) * h) if up else (-math.cos(a) * h)
        bmesh.ops.create_uvsphere(bm, u_segments=8, v_segments=5, radius=r, matrix=Matrix.Translation((math.sin(a) * w, 0, zz)))
    _mesh(name, bm, mat, parent, (x, y, z))


IRIS = {"fire": (1.0, 0.3, 0.02), "water": (0.02, 0.4, 1.0), "flower": (0.95, 0.12, 0.5), "wind": (0.0, 0.7, 0.45),
        "star": (1.0, 0.55, 0.02), "earth": (0.5, 0.25, 0.06), "moon": (0.4, 0.25, 1.0), "music": (0.95, 0.45, 0.02),
        "leaf": (0.15, 0.6, 0.05), "ice": (0.1, 0.55, 1.0), "thunder": (0.5, 0.18, 1.0), "bubble": (0.05, 0.55, 0.95),
        "cloud": (1.0, 0.3, 0.55), "crystal": (0.0, 0.65, 0.85), "team": (0.55, 0.25, 0.95), "light": (1.0, 0.65, 0.15)}
_CUR = {"iris": (0.5, 0.3, 0.9)}


def _iris_mats(col):
    k = "iris_" + "_".join(f"{c:.2f}" for c in col)
    if k not in _M:
        m, nt, out = _new("el_" + k)
        p = nt.nodes.new("ShaderNodeBsdfPrincipled")
        p.inputs["Base Color"].default_value = (*col, 1)
        p.inputs["Roughness"].default_value = 0.05
        p.inputs["Coat Weight"].default_value = 1.0
        p.inputs["Emission Color"].default_value = (*col, 1)
        p.inputs["Emission Strength"].default_value = 1.2
        nt.links.new(p.outputs[0], out.inputs[0])
        lite = tuple(min(1.0, c * 0.5 + 0.6) for c in col)
        _M[k] = (m, emit(k + "_glow", lite, 4.0))
    return _M[k]


def _pivot(parent, name, loc, rz):
    e = bpy.data.objects.new(name, None)
    bpy.context.scene.collection.objects.link(e)
    e.parent = parent
    e.location = loc
    e.rotation_euler.z = rz
    e["kind"] = "elem"
    return e


def _tube(pts, radii, ring=10):
    bm = bmesh.new()
    rings = []
    pts = [Vector(q) for q in pts]
    for i, (q, r) in enumerate(zip(pts, radii)):
        tng = (pts[min(i + 1, len(pts) - 1)] - pts[max(i - 1, 0)]).normalized()
        n1 = tng.cross(Vector((0, 1, 0)))
        if n1.length < 1e-4:
            n1 = Vector((1, 0, 0))
        n1.normalize()
        n2 = tng.cross(n1).normalized()
        rings.append([bm.verts.new(q + (n1 * math.cos(a) + n2 * math.sin(a) * 0.55) * r)
                      for a in [k / ring * 2 * math.pi for k in range(ring)]])
    for r0, r1 in zip(rings, rings[1:]):
        for k in range(ring):
            bm.faces.new((r0[k], r0[(k + 1) % ring], r1[(k + 1) % ring], r1[k]))
    bm.faces.new(list(reversed(rings[0])))
    bm.faces.new(rings[-1])
    return bm


def anime_eyes(parent, hz, hr, d, ex, ez, r, col, happy=False, lashes=True):
    """Anime eye on the head surface: deep coloured iris brightening at the bottom, dark pupil,
    two big highlights, one smooth thick upper lash with a flick at the outer corner."""
    deep = tuple(c * 0.35 for c in col)
    iris, glow = _iris_mats(col)
    irisd, _ = _iris_mats(deep)
    hi = emit("eye_hi", (1, 1, 1), 14.0)
    for s_ in (-1, 1):
        x = s_ * ex
        u = min(0.95, (x / hr) ** 2 + ((ez - hz) / hr) ** 2)
        y = -d * math.sqrt(1 - u) + 0.004
        pv = _pivot(parent, f"{parent.name}_ep{s_}", (x, y, ez), -math.asin(max(-0.9, min(0.9, x / hr))) * 0.9)
        if happy:
            pts = [(math.cos(a) * r * 0.75, -0.006, math.sin(a) * r * 0.5 - r * 0.15) for a in [math.radians(170 - 8 * i) for i in range(21)]]
            _mesh(f"{pv.name}_he", _tube(pts, [r * (0.08 + 0.06 * math.sin(math.radians(170 - 8 * i))) for i in range(21)]), _dark(), pv)
            continue
        _mesh(f"{pv.name}_iris", _ell(r * 0.86, r * 0.16, r * 1.05, 24), irisd, pv, (0, 0, 0))
        _mesh(f"{pv.name}_iris2", _ell(r * 0.74, r * 0.12, r * 0.72, 24), iris, pv, (0, -r * 0.06, -r * 0.24))
        _mesh(f"{pv.name}_glow", _ell(r * 0.52, r * 0.1, r * 0.3, 20), glow, pv, (0, -r * 0.12, -r * 0.58))
        _mesh(f"{pv.name}_pupil", _ell(r * 0.36, r * 0.1, r * 0.48, 20), _dark(), pv, (0, -r * 0.14, r * 0.08))
        _mesh(f"{pv.name}_h1", _ell(r * 0.32, r * 0.08, r * 0.36, 16), hi, pv, (s_ * r * 0.28, -r * 0.24, r * 0.36))
        _mesh(f"{pv.name}_h2", _ell(r * 0.14, r * 0.06, r * 0.14, 12), hi, pv, (-s_ * r * 0.3, -r * 0.24, -r * 0.42))
        if lashes:
            ang = [math.radians(175 - 7.5 * i) for i in range(21)]
            pts = [(s_ * math.cos(a) * r * 0.95, -r * 0.1, math.sin(a) * r * 1.02 + r * 0.06) for a in ang]
            pts += [(s_ * r * (1.0 + 0.1 * k), -r * 0.1, r * (0.2 + 0.14 * k)) for k in (1, 2, 3)]
            rad = [r * (0.07 + 0.11 * math.sin(a) ** 2) for a in ang] + [r * 0.09, r * 0.065, r * 0.035]
            _mesh(f"{pv.name}_lash", _tube(pts, rad), _dark(), pv)


def face(parent, hz, hr, depth=None, happy=False, mouth="smile", eye_k=0.25, brows=False):
    """Big cute anime face sat low on the head: coloured eyes, blush, a small smile."""
    d = depth if depth is not None else hr * 0.92
    ez = hz - hr * 0.1
    ex = hr * 0.38
    r = hr * eye_k
    anime_eyes(parent, hz, hr, d, ex, ez, r, _CUR["iris"], happy=happy)

    def surf(x, z, off=0.004):
        u = min(0.95, (x / hr) ** 2 + ((z - hz) / hr) ** 2)
        return -d * math.sqrt(1 - u) - off
    mz = hz - hr * 0.42
    if mouth == "open":
        bm = _ell(hr * 0.13, hr * 0.04, hr * 0.09, 20)
        for v in bm.verts:
            v.co.z = min(v.co.z, 0.0)
        _mesh(parent.name + "_mouth", bm, soft("mouth_in", (0.45, 0.05, 0.1), alpha=1.0, emit=0.2, rim=0.2), parent, (0, surf(0, mz), mz + hr * 0.04))
        _mesh(parent.name + "_tongue", _ell(hr * 0.07, hr * 0.03, hr * 0.03, 12), soft("tongue", (1.0, 0.42, 0.5), alpha=1.0, emit=0.4, rim=0.3),
              parent, (0, surf(0, mz) - hr * 0.012, mz - hr * 0.02))
    else:
        _arc(parent, parent.name + "_smile", 0, surf(0, mz, 0.0), mz + hr * 0.03, hr * 0.09, hr * 0.045, False, hr * 0.014, _dark())
    bm_ = emit("blush", (1.0, 0.3, 0.45), 3.0)
    for s_ in (-1, 1):
        bx, bz = s_ * hr * 0.62, hz - hr * 0.33
        o = _mesh(f"{parent.name}_blush{s_}", _ell(hr * 0.13, hr * 0.025, hr * 0.065, 14), bm_, parent, (bx, surf(bx, bz, -0.002), bz))
        o.rotation_euler.z = -s_ * math.asin(min(0.9, abs(bx) / hr)) * 0.9
    if brows:
        for s_ in (-1, 1):
            bx, bz = s_ * ex, ez + r * 1.6
            o = _mesh(f"{parent.name}_brow{s_}", _ell(r * 0.5, r * 0.06, r * 0.08, 12), soft("brow", (0.3, 0.15, 0.1), alpha=1.0, emit=0.1, rim=0.3),
                      parent, (bx, surf(bx, bz), bz))
            o.rotation_euler = (0, s_ * 0.15, -s_ * math.asin(min(0.9, abs(bx) / hr)) * 0.9)


def wing_mat(key, c1, c2, alpha=0.5, strength=3.0):
    """Glowing wing: colour gradient from root to tip, bright veins, see-through panes."""
    k = "wing_" + key
    if k in _M:
        return _M[k]
    m, nt, out = _new("el_" + k)
    m.surface_render_method = "BLENDED"
    tc = nt.nodes.new("ShaderNodeTexCoord")
    ln = nt.nodes.new("ShaderNodeVectorMath")
    ln.operation = "LENGTH"
    nt.links.new(tc.outputs["Object"], ln.inputs[0])
    g = _math(nt, "MULTIPLY", ln.outputs["Value"], 2.0, clamp=True)
    mix = nt.nodes.new("ShaderNodeMix")
    mix.data_type = "RGBA"
    mix.inputs["A"].default_value = (*c1, 1)
    mix.inputs["B"].default_value = (*c2, 1)
    nt.links.new(g, mix.inputs["Factor"])
    vor = nt.nodes.new("ShaderNodeTexVoronoi")
    vor.feature = "DISTANCE_TO_EDGE"
    vor.inputs["Scale"].default_value = 9.0
    nt.links.new(tc.outputs["Object"], vor.inputs["Vector"])
    mr = nt.nodes.new("ShaderNodeMapRange")
    mr.inputs["From Min"].default_value = 0.0
    mr.inputs["From Max"].default_value = 0.05
    mr.inputs["To Min"].default_value = 1.0
    mr.inputs["To Max"].default_value = 0.0
    nt.links.new(vor.outputs["Distance"], mr.inputs["Value"])
    vein = mr.outputs["Result"]
    p = nt.nodes.new("ShaderNodeBsdfPrincipled")
    p.inputs["Roughness"].default_value = 0.15
    p.inputs["Thin Film Thickness"].default_value = 450.0
    nt.links.new(mix.outputs["Result"], p.inputs["Base Color"])
    nt.links.new(mix.outputs["Result"], p.inputs["Emission Color"])
    nt.links.new(_math(nt, "MULTIPLY", _math(nt, "ADD", _math(nt, "ADD", 0.5, _math(nt, "MULTIPLY", vein, 1.8)), g), strength), p.inputs["Emission Strength"])
    nt.links.new(_math(nt, "ADD", _math(nt, "MULTIPLY", _math(nt, "ADD", 0.45, _math(nt, "MULTIPLY", g, 0.7)), alpha), _math(nt, "MULTIPLY", vein, 0.45), clamp=True), p.inputs["Alpha"])
    nt.links.new(p.outputs[0], out.inputs[0])
    _M[k] = m
    return m


def fade_mat(key, col, strength=2.5):
    """Wisp that fades out toward its lower tip (dresses dissolving into light)."""
    k = "fade_" + key
    if k in _M:
        return _M[k]
    m, nt, out = _new("el_" + k)
    m.surface_render_method = "BLENDED"
    tc = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(tc.outputs["Object"], sep.inputs[0])
    p = nt.nodes.new("ShaderNodeBsdfPrincipled")
    p.inputs["Base Color"].default_value = (*col, 1)
    p.inputs["Emission Color"].default_value = (*col, 1)
    p.inputs["Emission Strength"].default_value = strength
    p.inputs["Roughness"].default_value = 0.3
    nt.links.new(_math(nt, "ADD", 0.55, _math(nt, "MULTIPLY", sep.outputs[2], 3.0), clamp=True), p.inputs["Alpha"])
    nt.links.new(p.outputs[0], out.inputs[0])
    _M[k] = m
    return m


def dust(parent, col, n, z0, t, spread=0.25, fall=0.55):
    """Trail of glowing dust drifting down and behind (like the reference fairies)."""
    m_ = emit("dust_" + "_".join(f"{c:.2f}" for c in col), tuple(min(1, c * 0.6 + 0.45) for c in col), 9.0)
    bm = bmesh.new()
    for k in range(n):
        u = ((k * 0.618 + t * 0.15) % 1)
        a = k * 2.399
        rr = spread * (0.3 + u)
        r_ = 0.004 + 0.009 * ((k * 0.37) % 1) * (1 - u * 0.6)
        bmesh.ops.create_icosphere(bm, subdivisions=1, radius=r_,
                                   matrix=Matrix.Translation((math.cos(a) * rr, 0.05 + abs(math.sin(a)) * rr * 0.8, z0 - u * fall)))
    _mesh(parent.name + "_dust", bm, m_, parent, (0, 0, 0))


def wings(parent, mat, kind, t, z=0.62, size=1.0, speed=3.0, y=0.08):
    """Tapered wing lobes (narrow at the root, wide at the tip), flapping. mat may be (root_col, tip_col)."""
    if isinstance(mat, tuple):
        mat = wing_mat("_".join(f"{c:.2f}" for c in mat[0] + mat[1]), mat[0], mat[1])
    flap = math.sin(t * 2 * math.pi * speed)
    lobes = {"butterfly": [(0.66, 0.4, 38), (0.44, 0.26, -32)], "leaf": [(0.6, 0.22, 30), (0.48, 0.17, -22)],
             "crystal": [(0.58, 0.34, 36), (0.4, 0.24, -30)], "small": [(0.32, 0.2, 35), (0.24, 0.15, -30)]}[kind]
    for s_ in (-1, 1):
        for k, (L, W, ang) in enumerate(lobes):
            L *= size
            W *= size
            bm = bmesh.new()
            if kind == "crystal":
                bmesh.ops.create_icosphere(bm, subdivisions=1, radius=1.0)
            else:
                bmesh.ops.create_uvsphere(bm, u_segments=32, v_segments=16, radius=1.0)
            ca, sa = math.cos(math.radians(ang)), math.sin(math.radians(ang))
            for v in bm.verts:
                u = (v.co.x + 1) / 2                                      # 0 root .. 1 tip
                al = u * L
                wd = v.co.z * W * 0.5 * (0.25 + 0.75 * math.sin(min(1.0, u * 1.15) * math.pi / 2))
                if kind == "leaf":
                    wd *= 0.5 + 0.5 * math.sin(u * math.pi)
                x, zz = al * ca - wd * sa, al * sa + wd * ca
                v.co = Vector((s_ * x, v.co.y * 0.008 + 0.03 * u * u, zz))
            o = _mesh(f"{parent.name}_w{s_}{k}", bm, mat, parent, (s_ * 0.04, y, z), smooth=(kind != "crystal"))
            o.rotation_euler = (0, 0, s_ * (0.3 + 0.3 * flap))


def sparkles(parent, n, rad, z0, z1, t, col=(1.0, 0.95, 0.7)):
    m_ = emit("spark_" + "_".join(f"{c:.2f}" for c in col), col, 14.0)
    for k in range(n):
        a = k * 2.399 + t * 0.4
        tw = 0.5 + 0.5 * math.sin(t * 5 + k * 1.7)
        o = _mesh(f"{parent.name}_spk{k}", star_mesh(0.035 * tw + 0.01, 0.008, 0.004, 4), m_, parent,
                  (math.cos(a) * rad, math.sin(a) * rad * 0.5, z0 + (z1 - z0) * ((k * 0.618) % 1)), smooth=False)
        o.rotation_euler.y = t + k


def chibi_body(P, name, mat, t, hz=0.62, hr=0.3, body=(0.21, 0.18, 0.2), bz=0.27, legs="sit", arm=(0.0, 0.0), arms=True):
    """Chibi build: big round head, soft rounded body, short stubby arms and legs."""
    m = _mb(P, name, mat)
    m.e((0, 0, hz), hr, (hr, hr * 0.92, hr * 0.95))
    m.e((0, 0, bz), max(body), body)
    if arms:
        for s_, a in ((-1, arm[0]), (1, arm[1])):
            sh = Vector((s_ * body[0] * 0.8, -0.02, bz + body[2] * 0.35))
            hand = sh + Vector((s_ * (0.1 + 0.04 * (1 - a)), -0.06, -0.08 + 0.26 * a + 0.02 * math.sin(t * 3 + s_)))
            m.chain([sh, hand], 0.06, 0.055)
            m.e(tuple(hand), 0.065, (0.062, 0.06, 0.062))
    if legs == "sit":
        for s_ in (-1, 1):
            m.chain([(s_ * 0.09, -0.03, bz - body[2] * 0.6), (s_ * 0.11, -0.17, bz - body[2] * 0.75)], 0.07, 0.065)
            m.e((s_ * 0.11, -0.2, bz - body[2] * 0.72), 0.075, (0.07, 0.08, 0.065))
    elif legs == "stand":
        for s_ in (-1, 1):
            m.chain([(s_ * 0.09, 0, bz - body[2] * 0.5), (s_ * 0.1, -0.01, 0.06)], 0.07, 0.065)
            m.e((s_ * 0.1, -0.03, 0.04), 0.075, (0.072, 0.09, 0.05))
    return m


def fairy_girl(P, name, skin, dress, hair, t, style="buns", arms=(0.3, 0.7), fly=False, dress_kind="bell"):
    """Cute fairy girl: chibi-ish head, full dress, real arms and legs, big hair."""
    hz, hr = 0.92, 0.2
    sk = _mb(P, name + "_skin", skin)
    sk.e((0, 0, hz), hr, (hr, hr * 0.93, hr * 0.97))
    sk.chain([(0, 0, 0.76), (0, 0, 0.7)], 0.045, 0.05)
    for s_, a in ((-1, arms[0]), (1, arms[1])):
        sh = Vector((s_ * 0.085, 0, 0.67))
        el = sh + Vector((s_ * 0.07, -0.02, -0.08 + 0.14 * a))
        hd = el + Vector((s_ * (0.06 - 0.03 * a), -0.04, -0.06 + 0.2 * a + 0.02 * math.sin(t * 2.5 + s_)))
        sk.chain([sh, el, hd], 0.052, 0.046)
        sk.e(tuple(hd), 0.055, (0.052, 0.048, 0.055))
    for s_ in (-1, 1):
        if fly:
            kick = 0.08 * math.sin(t * 2.2 + s_)
            pts = [(s_ * 0.06, 0, 0.42), (s_ * 0.07, 0.06, 0.28), (s_ * 0.075, 0.14 + kick, 0.17)]
        else:
            pts = [(s_ * 0.06, 0, 0.42), (s_ * 0.065, -0.01, 0.26), (s_ * 0.07, -0.02, 0.17)]
        sk.chain(pts, 0.065, 0.058)
    dr = _mb(P, name + "_dress", dress)
    dr.e((0, 0, 0.64), 0.1, (0.095, 0.08, 0.1))
    if dress_kind == "bell":
        dr.e((0, 0, 0.52), 0.15, (0.15, 0.13, 0.1))
        dr.e((0, 0, 0.43), 0.21, (0.21, 0.18, 0.07))
        for k in range(8):
            a = k / 8 * 2 * math.pi
            dr.e((math.cos(a) * 0.19, math.sin(a) * 0.16, 0.4 + 0.015 * math.sin(t * 3 + k)), 0.07, (0.07, 0.07, 0.05))
    else:   # petal / leaf skirt handled by caller, keep a short base
        dr.e((0, 0, 0.5), 0.13, (0.13, 0.11, 0.09))
    for s_ in (-1, 1):
        shoe = soft("shoe_" + dress.name, tuple(c for c in dress.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value[:3]), alpha=1.0, emit=0.3, rim=1.0)
        end = (s_ * 0.075, 0.14 + 0.08 * math.sin(t * 2.2 + s_), 0.15) if fly else (s_ * 0.07, -0.04, 0.14)
        _mesh(f"{name}_shoe{s_}", _ell(0.07, 0.085, 0.05, 16), shoe, P, end)
    hm = _mb(P, name + "_hair", hair)
    hm.e((0, 0.075, hz + 0.05), hr * 1.08, (hr * 1.08, hr * 0.95, hr * 0.98))      # hair cap
    for k in range(3):                                                         # bangs
        hm.e(((k - 1) * 0.08, -0.13, hz + 0.12 - 0.02 * abs(k - 1)), 0.07, (0.07, 0.05, 0.06))
    if style == "buns":
        for s_ in (-1, 1):
            hm.e((s_ * 0.15, 0.03, hz + 0.17), 0.085, (0.085, 0.085, 0.085))
    elif style == "bun":
        hm.e((0, 0.07, hz + 0.24), 0.1, (0.1, 0.1, 0.1))
    elif style == "long":
        for k in range(7):
            u = (k + 1) / 7
            for s_ in (-1, 1):
                hm.e((s_ * (0.12 + 0.03 * u) + 0.02 * math.sin(t * 2 + u * 3), 0.08 + 0.05 * u, hz - 0.02 - u * 0.36), 0.08,
                     (0.08 - 0.03 * u, 0.07 - 0.02 * u, 0.08))
    elif style == "fluffy":
        for k in range(9):
            a = k / 9 * 2 * math.pi
            hm.e((math.cos(a) * 0.19, 0.04 + math.sin(a) * 0.12, hz + 0.08 + 0.1 * math.sin(a * 2)), 0.1, (0.1, 0.1, 0.1))
    elif style == "pony":
        hm.e((0, 0.1, hz + 0.18), 0.08, (0.08, 0.08, 0.08))
        hm.chain([(0, 0.15, hz + 0.18), (0.08, 0.25, hz + 0.05), (0.12 + 0.03 * math.sin(t * 2), 0.28, hz - 0.15)], 0.07, 0.04)
    dcol = tuple(dress.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value[:3])
    fm = fade_mat(dress.name, tuple(min(1, c * 0.7 + 0.35) for c in dcol))
    for k in range(12):
        a = k / 12 * 2 * math.pi + 0.2
        L = 0.14 + 0.06 * ((k * 0.61) % 1)
        bm = _ell(0.045, 0.012, L, 16)
        for v in bm.verts:
            v.co.x += 0.03 * math.sin(v.co.z * 12 + t * 3 + k)
        o = _mesh(f"{name}_wisp{k}", bm, fm, P, (math.cos(a) * 0.17, math.sin(a) * 0.14, 0.4 - L * 0.7))
        o.rotation_euler = (math.sin(a) * -0.45, math.cos(a) * 0.45, a)
    dust(P, dcol, 40, 0.38, t)
    face(P, hz, hr, eye_k=0.27, brows=True)
    return hz, hr


def skin_mat(key="skin", col=(1.0, 0.8, 0.7)):
    return soft(key, col, alpha=1.0, emit=0.55, rim=1.0, sss=0.3)


# ------------------------------------------------------------------ props
def star_mesh(r_out, r_in, depth, n=5):
    bm = bmesh.new()
    vs_top, vs_bot = [], []
    for k in range(n * 2):
        a = k / (n * 2) * 2 * math.pi + math.pi / 2
        r = r_out if k % 2 == 0 else r_in
        vs_top.append(bm.verts.new((math.cos(a) * r, -depth / 2, math.sin(a) * r)))
        vs_bot.append(bm.verts.new((math.cos(a) * r, depth / 2, math.sin(a) * r)))
    ct = bm.verts.new((0, -depth, 0))
    cb = bm.verts.new((0, depth, 0))
    for k in range(n * 2):
        j = (k + 1) % (n * 2)
        bm.faces.new((ct, vs_top[k], vs_top[j]))
        bm.faces.new((cb, vs_bot[j], vs_bot[k]))
        bm.faces.new((vs_top[k], vs_bot[k], vs_bot[j], vs_top[j]))
    return bm


def crescent(r, th):
    bm = bmesh.new()
    pts_o, pts_i = [], []
    for k in range(25):
        a = math.radians(-140 + k * 280 / 24)
        pts_o.append((math.cos(a) * r, math.sin(a) * r))
        pts_i.append((math.cos(a) * r * 0.72 + r * 0.28, math.sin(a) * r * 0.78))
    vf, vb = [], []
    for (x, z) in pts_o + pts_i[::-1]:
        vf.append(bm.verts.new((x, -th, z)))
        vb.append(bm.verts.new((x, th, z)))
    n = len(vf)
    bm.faces.new(vf)
    bm.faces.new(vb[::-1])
    for k in range(n):
        j = (k + 1) % n
        bm.faces.new((vf[k], vb[k], vb[j], vf[j]))
    return bm


def note_mesh():
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=12, v_segments=8, radius=0.035, matrix=Matrix.Diagonal((1.25, 0.6, 0.9, 1)))
    bmesh.ops.create_cone(bm, cap_ends=True, segments=6, radius1=0.006, radius2=0.006, depth=0.12, matrix=Matrix.Translation((0.04, 0, 0.06)))
    bmesh.ops.create_cube(bm, size=1, matrix=Matrix.Translation((0.06, 0, 0.11)) @ Matrix.Diagonal((0.045, 0.01, 0.015, 1)))
    return bm


def flower_crown(parent, z, r, cols):
    for k in range(7):
        a = k / 7 * 2 * math.pi
        c = cols[k % len(cols)]
        bm = bmesh.new()
        for p in range(5):
            b = p / 5 * 2 * math.pi
            bmesh.ops.create_uvsphere(bm, u_segments=8, v_segments=5, radius=1.0,
                                      matrix=Matrix.Translation((math.cos(b) * 0.022, 0, math.sin(b) * 0.022)) @ Matrix.Diagonal((0.02, 0.006, 0.02, 1)))
        o = _mesh(f"{parent.name}_cr{k}", bm, soft("petal" + str(k % len(cols)), c, alpha=1.0, emit=0.4, rim=1.0), parent,
                  (math.cos(a) * r, math.sin(a) * r * 0.9, z + 0.01 * math.sin(a * 3)))
        o.rotation_euler = (0, 0, a + math.pi / 2)


# ------------------------------------------------------------------ the spirits
def elem(kind, t, name=None):
    name = name or ("el_" + kind)
    _CUR["iris"] = IRIS.get(kind, (0.5, 0.3, 0.9))
    root = bpy.data.objects.new(name, None)
    bpy.context.scene.collection.objects.link(root)
    root["kind"] = "elem"
    P = bpy.data.objects.new(name + "_bob", None)
    bpy.context.scene.collection.objects.link(P)
    P.parent = root
    P.location.z = 0.04 * math.sin(t * 2.2)
    P["kind"] = "elem"

    if kind == "fire":            # chibi flame buddy with a crown of flames (ref: flame spirit)
        mat = fire_mat()
        mat.node_tree.nodes["scroll"].inputs["Location"].default_value = (0, 0, -t * 1.6)
        m = chibi_body(P, name + "_b", mat, t, arm=(0.0, 0.9))
        fc = _mb(P, name + "_crown", soft("flame_crown", (1.0, 0.5, 0.12), alpha=0.95, emit=2.6, rim=2.5))
        for k in range(7):
            a = -1.05 + k * 0.35
            L = 0.16 + 0.12 * (1 - abs(a)) + 0.03 * math.sin(t * 8 + k * 1.9)
            base = Vector((math.sin(a) * 0.22, 0.02, 0.62 + math.cos(a) * 0.2))
            tip = base + Vector((math.sin(a) * 0.08 + 0.03 * math.sin(t * 6 + k), 0.0, L))
            fc.chain([base, tip], 0.07, 0.025)
        sparkles(P, 6, 0.45, 0.2, 1.1, t, (1.0, 0.75, 0.3))
        face(P, 0.62, 0.3, mouth="open")
    elif kind == "water":         # chibi water buddy, droplet hair and a mermaid tail (ref: water spirit)
        mat = glass_mat("water2", (0.2, 0.6, 1.0), emit=1.0)
        mat.node_tree.nodes["Principled BSDF"].inputs["Transmission Weight"].default_value = 0.6
        m = chibi_body(P, name + "_b", mat, t, legs=None, arm=(0.2, 0.6))
        m.chain([(0, 0.05, 0.88), (0.12, 0.2, 0.86), (0.3, 0.24, 0.7), (0.34, 0.2, 0.5 + 0.03 * math.sin(t * 2))], 0.12, 0.05)
        m.chain([(-0.15, 0.08, 0.82), (-0.3, 0.12, 0.66), (-0.33, 0.1, 0.5)], 0.09, 0.04)
        m.e((0.35, 0.18, 0.44), 0.05, (0.05, 0.05, 0.06))
        tail = [Vector((0, 0.0, 0.17)), Vector((0.08, -0.06, 0.08)), Vector((0.22, -0.04, 0.05)), Vector((0.32, 0.02, 0.1 + 0.03 * math.sin(t * 2.5)))]
        m.chain(tail, 0.13, 0.05)
        for s_ in (-1, 1):
            m.e((0.4, 0.04 + s_ * 0.07, 0.14), 0.08, (0.08, 0.05, 0.03), rot=Quaternion((1, 0, 0), s_ * 0.5))
        for k in range(5):
            ph = (t * 0.35 + k / 5) % 1
            r_ = 0.025 + 0.012 * (k % 3)
            _mesh(f"{name}_d{k}", _ell(r_, r_, r_ * 1.2, 16), mat, P, (-0.4 + 0.2 * k, -0.05, 0.2 + ph * 0.9))
        face(P, 0.62, 0.3)
    elif kind == "wind":          # swirl spirit: curl on top, tail of wind, little wings (ref: swirl spirit)
        mat = soft("wind2", (0.12, 0.95, 0.62), alpha=0.9, emit=0.7, rim=2.5)
        m = chibi_body(P, name + "_b", mat, t, legs=None, body=(0.19, 0.16, 0.16), bz=0.33, arm=(0.4, 0.4))
        sw = [Vector((math.cos(u * 5.5 + t) * 0.13 * (1 - u * 0.7), 0.05 + math.sin(u * 5.5 + t) * 0.05, 0.9 + u * 0.2)) for u in [k / 8 for k in range(9)]]
        m.chain(sw, 0.07, 0.03)
        tl = [Vector((0.25 * u * math.cos(u * 6 + t * 2), 0.1 * u, 0.22 - 0.2 * u)) for u in [k / 10 for k in range(11)]]
        m.chain(tl, 0.12, 0.03)
        wings(P, ((0.8, 1.0, 0.85), (0.1, 0.85, 0.6)), "small", t, z=0.45, size=1.1, speed=3.5)
        sparkles(P, 6, 0.45, 0.2, 1.1, t, (0.8, 1.0, 0.8))
        face(P, 0.62, 0.3, happy=True)
    elif kind == "star":          # plump star with a face (ref: star spirit)  — chubby
        mat = soft("star2", (1.0, 0.75, 0.08), alpha=1.0, emit=1.0, rim=2.0, sss=0.6)
        m = _mb(P, name + "_b", mat)
        m.e((0, 0, 0.5), 0.3, (0.3, 0.2, 0.3))
        for k in range(5):
            a = k / 5 * 2 * math.pi + math.pi / 2 + 0.06 * math.sin(t * 2 + k)
            m.e((math.cos(a) * 0.3, 0, 0.5 + math.sin(a) * 0.3), 0.18, (0.13, 0.13, 0.13))
            m.e((math.cos(a) * 0.43, 0, 0.5 + math.sin(a) * 0.43), 0.11, (0.08, 0.08, 0.08))
        sparkles(P, 8, 0.6, 0.1, 1.0, t, (1.0, 0.95, 0.6))
        face(P, 0.52, 0.26, depth=0.2, mouth="open")
    elif kind == "earth":         # mossy stone buddy (ref: earth golem) — chubby
        rock, moss = earth_mats()
        m = _mb(P, name + "_b", rock)
        m.e((0, 0, 0.6), 0.26, (0.27, 0.23, 0.22))
        m.e((0.1, -0.05, 0.72), 0.12, (0.12, 0.1, 0.08))
        m.e((0, 0, 0.27), 0.27, (0.25, 0.21, 0.2))
        for s_ in (-1, 1):
            m.e((s_ * 0.3, -0.04, 0.3 + 0.04 * math.sin(t * 2 + s_)), 0.1, (0.09, 0.09, 0.12))
            m.e((s_ * 0.12, -0.14, 0.07), 0.1, (0.09, 0.11, 0.07))
        for (x, y, z, sx, sz) in [(0.0, 0.0, 0.84, 0.22, 0.05), (0.2, -0.05, 0.47, 0.08, 0.04), (-0.18, -0.1, 0.36, 0.07, 0.04), (0.26, 0.0, 0.4, 0.06, 0.05)]:
            _mesh(f"{name}_moss{x:.2f}", _ell(sx, sx * 0.9, sz, 20), moss, P, (x, y, z))
        fern = soft("fern", (0.3, 0.7, 0.15), alpha=1.0, emit=0.2, rim=0.8)
        for k in range(5):
            a = -0.8 + k * 0.4
            o = _mesh(f"{name}_fern{k}", _ell(0.025, 0.008, 0.13, 10), fern, P, (0.22 + math.sin(a) * 0.08, 0.02, 0.88 + math.cos(a) * 0.05))
            o.rotation_euler.y = a
        _mesh(name + "_stem", _ell(0.012, 0.012, 0.06, 8), fern, P, (-0.05, 0, 0.92))
        for s_ in (-1, 1):
            o = _mesh(f"{name}_lf{s_}", _ell(0.05, 0.01, 0.025, 12), fern, P, (-0.05 + s_ * 0.045, 0, 0.98))
            o.rotation_euler.y = -s_ * 0.5 + 0.15 * math.sin(t * 2)
        face(P, 0.6, 0.26, depth=0.23)
    elif kind == "moon":          # sleepy little moon sprite sitting in a crescent, with a night cap
        mat = soft("moon2", (0.55, 0.45, 1.0), alpha=0.95, emit=0.7, rim=2.2)
        o = _mesh(name + "_moon", crescent(0.5, 0.06), emit("moonglow2", (1.0, 0.93, 0.7), 4.0), P, (0.05, 0.08, 0.45), smooth=False)
        o.rotation_euler.y = 0.0
        sub = bpy.data.objects.new(name + "_rider", None)
        bpy.context.scene.collection.objects.link(sub)
        sub.parent = P
        sub["kind"] = "elem"
        sub.location = (0.08, -0.02, 0.05)
        sub.scale = (0.85, 0.85, 0.85)
        m = chibi_body(sub, name + "_b", mat, t, arm=(0.1, 0.1))
        cap = soft("nightcap", (0.35, 0.3, 0.85), alpha=1.0, emit=0.3, rim=1.0)
        bm = bmesh.new()
        bmesh.ops.create_cone(bm, cap_ends=True, segments=24, radius1=0.26, radius2=0.03, depth=0.36)
        o = _mesh(name + "_cap", bm, cap, sub, (0.05, 0.03, 0.9))
        o.rotation_euler.y = 0.6
        _mesh(name + "_pom", _ell(0.06, 0.06, 0.06, 16), emit("pom", (1.0, 0.95, 0.75), 6.0), sub, (0.2, 0.03, 1.04))
        sparkles(P, 7, 0.55, 0.1, 1.1, t, (0.85, 0.85, 1.0))
        face(sub, 0.62, 0.3, happy=True)
    elif kind == "thunder":       # zappy chibi with lightning-bolt hair, sitting on a tiny cloud
        mat = soft("thunder2", (1.0, 0.78, 0.08), alpha=1.0, emit=0.9, rim=2.2)
        cl = cloud_mat()
        c = _mb(P, name + "_cloud", cl)
        for (x, z, r) in [(0, 0.08, 0.16), (-0.16, 0.06, 0.12), (0.17, 0.06, 0.12), (-0.07, 0.15, 0.11), (0.08, 0.15, 0.11)]:
            c.e((x, 0.02, z), r, (r, r * 0.85, r * 0.8))
        sub = bpy.data.objects.new(name + "_rider", None)
        bpy.context.scene.collection.objects.link(sub)
        sub.parent = P
        sub["kind"] = "elem"
        sub.location = (0, 0, 0.12)
        sub.scale = (0.9, 0.9, 0.9)
        m = chibi_body(sub, name + "_b", mat, t, arm=(0.95, 0.2))
        zap = emit("zap2", (0.75, 0.5, 1.0), 9.0)
        for k, a in enumerate((-0.6, 0.0, 0.6)):
            pts = [Vector((math.sin(a) * 0.2, 0.0, 0.85)), Vector((math.sin(a) * 0.28 + 0.06, 0, 0.98)),
                   Vector((math.sin(a) * 0.26 - 0.04, 0, 1.03)), Vector((math.sin(a) * 0.34 + 0.04, 0, 1.16))]
            m.chain(pts, 0.05, 0.02)
        for k in range(4):
            if math.sin(t * 9 + k * 2.3) > -0.2:
                o = _mesh(f"{name}_sp{k}", star_mesh(0.05, 0.012, 0.01, 4), zap, P, (0.42 * math.cos(k * 1.7), -0.1, 0.4 + 0.25 * k), smooth=False)
        face(sub, 0.62, 0.3, mouth="open")
    elif kind == "crystal":       # crystal chibi with gem hair and faceted wings
        mat = soft("crystal2", (0.1, 0.82, 1.0), alpha=0.95, emit=0.8, rim=2.8)
        m = chibi_body(P, name + "_b", mat, t, legs="stand", arm=(0.7, 0.1))
        cm = glass_mat("crys_shard2", (0.5, 0.95, 1.0), emit=1.6)
        for k in range(5):
            a = -0.7 + k * 0.35
            bm = bmesh.new()
            bmesh.ops.create_cone(bm, cap_ends=True, segments=6, radius1=0.06, radius2=0.0, depth=0.22 + 0.06 * (k == 2))
            o = _mesh(f"{name}_sh{k}", bm, cm, P, (math.sin(a) * 0.2, 0.03, 0.85 + math.cos(a) * 0.06), smooth=False)
            o.rotation_euler.y = a * 0.8
        bm = bmesh.new()
        bmesh.ops.create_icosphere(bm, subdivisions=1, radius=0.06)
        _mesh(name + "_gem", bm, cm, P, (0, -0.19, 0.32), smooth=False)
        wings(P, ((0.8, 1.0, 1.0), (0.0, 0.7, 1.0)), "crystal", t, z=0.42, size=0.9, speed=2.2)
        sparkles(P, 6, 0.5, 0.1, 1.1, t, (0.7, 1.0, 1.0))
        face(P, 0.62, 0.3)
    elif kind == "bubble":        # rainbow bubble buddy with tiny wings — chubby
        mat = glass_mat("bubble", (0.85, 0.95, 1.0), emit=0.9, rough=0.0, thin=550.0)
        _mesh(name + "_body", _ell(0.34, 0.32, 0.33, 48), mat, P, (0, 0, 0.44))
        _mesh(name + "_shine", _ell(0.06, 0.02, 0.1, 16), emit("shine", (1, 1, 1), 8.0), P, (-0.16, -0.27, 0.6))
        for k in range(5):
            a = t * 0.8 + k * 1.25
            r_ = 0.04 + 0.02 * (k % 3)
            _mesh(f"{name}_o{k}", _ell(r_, r_, r_, 16), mat, P, (math.cos(a) * 0.48, math.sin(a) * 0.2, 0.44 + 0.25 * math.sin(a * 1.7)))
        wings(P, ((0.9, 0.95, 1.0), (0.6, 0.5, 1.0)), "small", t, z=0.55, size=1.0, speed=4, y=0.2)
        face(P, 0.46, 0.33, depth=0.31, mouth="open")
    elif kind == "cloud":         # fluffy pink-white cloud puff — chubby
        cm = cloud_mat()
        cm.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (1.0, 0.86, 0.92, 1)
        m = _mb(P, name + "_puff", cm)
        for (x, y, z, r) in [(0, 0, 0.42, 0.3), (-0.26, 0.02, 0.34, 0.21), (0.27, 0.02, 0.35, 0.22), (-0.13, 0.05, 0.62, 0.2),
                             (0.14, 0.04, 0.64, 0.2), (0, 0.06, 0.72, 0.16), (-0.4, 0.04, 0.28, 0.13), (0.41, 0.04, 0.29, 0.13)]:
            m.e((x, y, z + 0.02 * math.sin(t * 2 + x * 5)), r, (r, r * 0.9, r * 0.85))
        face(P, 0.45, 0.28, depth=0.3)
    elif kind in ("flower", "music", "leaf", "ice", "light"):
        cfg = {
            "flower": dict(skin=skin_mat(), dress=soft("fl_dress", (1.0, 0.25, 0.55), alpha=1.0, emit=0.8, rim=1.6),
                           hair=soft("fl_hair", (1.0, 0.45, 0.72), alpha=1.0, emit=0.7, rim=1.6), style="fluffy",
                           wing=((1.0, 0.75, 0.4), (1.0, 0.3, 0.7)), wk="butterfly", arms=(0.3, 0.8)),
            "music": dict(skin=skin_mat(), dress=soft("mu_dress", (1.0, 0.68, 0.05), alpha=1.0, emit=0.8, rim=1.6),
                          hair=soft("mu_hair", (0.95, 0.48, 0.18), alpha=1.0, emit=0.35, rim=1.4), style="buns",
                          wing=((1.0, 0.95, 0.6), (1.0, 0.55, 0.05)), wk="butterfly", arms=(0.9, 0.9)),
            "leaf": dict(skin=skin_mat(), dress=soft("lf_dress", (0.25, 0.82, 0.12), alpha=1.0, emit=0.6, rim=1.2),
                         hair=soft("lf_hair", (0.45, 0.27, 0.13), alpha=1.0, emit=0.15, rim=1.0), style="pony",
                         wing=((0.85, 1.0, 0.4), (0.2, 0.8, 0.15)), wk="leaf", arms=(0.2, 0.75)),
            "ice": dict(skin=skin_mat("skin_ice", (0.88, 0.93, 1.0)), dress=soft("ic_dress", (0.25, 0.62, 1.0), alpha=1.0, emit=0.8, rim=2.0),
                        hair=soft("ic_hair", (0.82, 0.93, 1.0), alpha=1.0, emit=0.6, rim=1.8), style="long",
                        wing=((0.85, 0.95, 1.0), (0.3, 0.55, 1.0)), wk="crystal", arms=(0.25, 0.55)),
            "light": dict(skin=skin_mat("skin_light", (1.0, 0.95, 0.88)), dress=soft("li_dress", (1.0, 0.96, 0.85), alpha=1.0, emit=1.0, rim=2.5),
                          hair=soft("li_hair", (1.0, 0.86, 0.5), alpha=1.0, emit=1.0, rim=2.0), style="long",
                          wing=((1.0, 1.0, 0.9), (1.0, 0.8, 0.4)), wk="butterfly", arms=(0.6, 0.6)),
        }[kind]
        hz, hr = fairy_girl(P, name, cfg["skin"], cfg["dress"], cfg["hair"], t, style=cfg["style"], arms=cfg["arms"],
                            dress_kind="bell" if kind not in ("flower", "leaf") else "petal")
        if kind in ("flower", "leaf"):
            pm = cfg["dress"]
            for k in range(10):
                a = k / 10 * 2 * math.pi
                o = _mesh(f"{name}_pet{k}", _ell(0.08, 0.03, 0.13 if kind == "flower" else 0.15, 16), pm, P,
                          (math.cos(a) * 0.14, math.sin(a) * 0.12, 0.42))
                o.rotation_euler = (math.sin(a) * -0.55, math.cos(a) * 0.55, 0)
        if kind == "flower":
            flower_crown(P, hz + 0.13, 0.15, [(1.0, 0.35, 0.55), (1.0, 0.85, 0.3), (1.0, 1.0, 1.0)])
        if kind == "leaf":
            tw = soft("twig", (0.4, 0.25, 0.12), alpha=1.0, emit=0.1, rim=0.6)
            for s_ in (-1, 1):
                pts = [Vector((s_ * 0.1, 0, hz + 0.15)), Vector((s_ * 0.16, 0, hz + 0.3)), Vector((s_ * 0.22, 0, hz + 0.36))]
                tm_ = _mb(P, f"{name}_twig{s_}", tw)
                tm_.chain(pts, 0.022, 0.015)
                tm_.chain([pts[1], pts[1] + Vector((-s_ * 0.05, 0, 0.09))], 0.016, 0.012)
        if kind == "music":
            nm = emit("note", (1.0, 0.9, 0.5), 10.0)
            for k in range(4):
                a = t * 1.2 + k * 1.57
                _mesh(f"{name}_n{k}", note_mesh(), nm, P, (math.cos(a) * 0.42, math.sin(a) * 0.15 - 0.05, 0.95 + 0.15 * math.sin(a * 2)))
        if kind == "ice":
            cm = glass_mat("icecrown2", (0.75, 0.95, 1.0), emit=1.6)
            o = _mesh(name + "_flake", star_mesh(0.08, 0.025, 0.012, 6), cm, P, (0.0, -0.06, hz + 0.22), smooth=False)
        if kind == "light":
            bm = bmesh.new()
            bmesh.ops.create_cone(bm, cap_ends=False, segments=48, radius1=0.17, radius2=0.17, depth=0.02)
            o = _mesh(name + "_halo", bm, emit("halo", (1.0, 0.88, 0.5), 12.0), P, (0, 0.03, hz + 0.27))
            o.rotation_euler.x = 0.3
        wings(P, cfg["wing"], cfg["wk"], t, z=0.68, size=1.25 if kind != "light" else 1.45, speed=2.5)
        sparkles(P, 6, 0.55, 0.2, 1.2, t)
    elif kind == "team":          # four little fairy girls for the long-video crew
        cols = [((0.6, 0.3, 1.0), (0.45, 0.28, 0.15), "buns"), ((0.3, 0.5, 1.0), (0.95, 0.75, 0.4), "long"),
                ((1.0, 0.3, 0.7), (0.2, 0.12, 0.08), "pony"), ((0.45, 0.25, 1.0), (0.85, 0.45, 0.2), "bun")]
        for k, (dc, hc, st) in enumerate(cols):
            sub = bpy.data.objects.new(f"{name}_f{k}", None)
            bpy.context.scene.collection.objects.link(sub)
            sub.parent = P
            sub["kind"] = "elem"
            sub.location = ((k % 2 - 0.5) * 0.46, 0.06 * k, 0.02 + (k // 2) * 0.55 + 0.04 * math.sin(t * 2 + k))
            sub.scale = (0.55, 0.55, 0.55)
            fairy_girl(sub, f"{name}{k}", skin_mat(), soft(f"tm_dress{k}", dc, alpha=1.0, emit=0.5, rim=1.6),
                       soft(f"tm_hair{k}", hc, alpha=1.0, emit=0.3, rim=1.2), t + k, style=st, arms=(0.3 + 0.2 * k % 1, 0.8), fly=True)
            wings(sub, ((1.0, 0.9, 1.0), dc), "butterfly", t + k * 0.3, z=0.68, size=1.2)
    return root
