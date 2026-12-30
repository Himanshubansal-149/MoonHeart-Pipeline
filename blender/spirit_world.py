"""MoonSpirit Garden: a daytime 3D world for the long video (AI agents team).

Style (owner's pict/ references): sunny blue sky with clouds, green river valley, mountains,
cities reclaimed by nature (garden towers), glass crystal spires on a floating island,
flying saucers, cute glossy white robots with black visors and cyan eyes, glowing
see-through spirit animals and fairies.

Run:  blender -b --factory-startup --python spirit_world.py -- <shot> <out_dir> [t ...] [--pct N]
"""
import math
import os
import random
import sys
from pathlib import Path

import bmesh
import bpy
from mathutils import Vector, noise, Matrix, Euler

R = random.Random(7)


# ---------------------------------------------------------------- helpers
def ss(a, b, x):
    t = min(1.0, max(0.0, (x - a) / (b - a)))
    return t * t * (3 - 2 * t)


def link(ob, coll=None):
    (coll or bpy.context.scene.collection).objects.link(ob)
    return ob


def mesh_obj(name, verts, faces, mat=None, smooth=True, coll=None):
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [], faces)
    me.validate()
    if smooth:
        for p in me.polygons:
            p.use_smooth = True
    ob = link(bpy.data.objects.new(name, me), coll)
    if mat:
        me.materials.append(mat)
    return ob


def bm_obj(name, bm, mat=None, smooth=True, coll=None):
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    if smooth:
        for p in me.polygons:
            p.use_smooth = True
    ob = link(bpy.data.objects.new(name, me), coll)
    if mat:
        me.materials.append(mat) if not isinstance(mat, list) else [me.materials.append(m) for m in mat]
    return ob


def new_mat(name):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    for n in list(nt.nodes):
        nt.nodes.remove(n)
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    return m, nt, out


def pbr(name, col, rough=0.5, metal=0.0, coat=0.0, emit=None, emit_str=0.0, spec=0.5):
    m, nt, out = new_mat(name)
    p = nt.nodes.new("ShaderNodeBsdfPrincipled")
    p.inputs["Base Color"].default_value = (*col, 1)
    p.inputs["Roughness"].default_value = rough
    p.inputs["Metallic"].default_value = metal
    p.inputs["Coat Weight"].default_value = coat
    p.inputs["Coat Roughness"].default_value = 0.06
    p.inputs["Specular IOR Level"].default_value = spec
    if emit:
        p.inputs["Emission Color"].default_value = (*emit, 1)
        p.inputs["Emission Strength"].default_value = emit_str
    nt.links.new(p.outputs[0], out.inputs[0])
    return m


def emit_mat(name, col, strength):
    m, nt, out = new_mat(name)
    e = nt.nodes.new("ShaderNodeEmission")
    e.inputs[0].default_value = (*col, 1)
    e.inputs[1].default_value = strength
    nt.links.new(e.outputs[0], out.inputs[0])
    return m


def node(nt, kind, **kw):
    n = nt.nodes.new(kind)
    for k, v in kw.items():
        setattr(n, k, v)
    return n


def math_n(nt, op, a, b=None, clamp=False):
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


def hologram(name, col, strength=4.0, core=0.12, alpha_edge=0.95):
    """Glowing see-through spirit: bright rim, faint body, inner shimmer."""
    m, nt, out = new_mat(name)
    m.surface_render_method = "BLENDED"
    m.use_transparency_overlap = False
    lw = nt.nodes.new("ShaderNodeLayerWeight")
    lw.inputs["Blend"].default_value = 0.45
    fres = lw.outputs["Facing"]
    rim = math_n(nt, "POWER", fres, 1.6)
    tc = nt.nodes.new("ShaderNodeTexCoord")
    nz = nt.nodes.new("ShaderNodeTexNoise")
    nz.inputs["Scale"].default_value = 3.0
    nz.inputs["Detail"].default_value = 3.0
    nt.links.new(tc.outputs["Object"], nz.inputs["Vector"])
    shim = math_n(nt, "MULTIPLY", nz.outputs["Fac"], 0.35)
    body = math_n(nt, "ADD", rim, core)
    body = math_n(nt, "ADD", body, shim)
    em = nt.nodes.new("ShaderNodeEmission")
    em.inputs[0].default_value = (*col, 1)
    nt.links.new(math_n(nt, "MULTIPLY", body, strength), em.inputs[1])
    tr = nt.nodes.new("ShaderNodeBsdfTransparent")
    add = nt.nodes.new("ShaderNodeAddShader")
    nt.links.new(em.outputs[0], add.inputs[0])
    nt.links.new(tr.outputs[0], add.inputs[1])
    nt.links.new(add.outputs[0], out.inputs[0])
    return m


def instancer(name, pts, coll, idx, scales, rots, coll_parent=None):
    """GN instancer: pts (list of xyz), per point instance index, uniform scale, z rotation."""
    me = bpy.data.meshes.new(name)
    me.from_pydata([tuple(p) for p in pts], [], [])
    me.attributes.new("ix", "INT", "POINT").data.foreach_set("value", idx)
    me.attributes.new("sc", "FLOAT", "POINT").data.foreach_set("value", scales)
    me.attributes.new("rz", "FLOAT", "POINT").data.foreach_set("value", rots)
    ob = link(bpy.data.objects.new(name, me), coll_parent)
    ng = bpy.data.node_groups.new(name + "_gn", "GeometryNodeTree")
    ng.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    ng.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    gi, go = ng.nodes.new("NodeGroupInput"), ng.nodes.new("NodeGroupOutput")
    ci = ng.nodes.new("GeometryNodeCollectionInfo")
    ci.inputs["Collection"].default_value = coll
    ci.inputs["Separate Children"].default_value = True
    ci.inputs["Reset Children"].default_value = True
    iop = ng.nodes.new("GeometryNodeInstanceOnPoints")
    iop.inputs["Pick Instance"].default_value = True

    def attr(n, t):
        a = ng.nodes.new("GeometryNodeInputNamedAttribute")
        a.data_type = t
        a.inputs["Name"].default_value = n
        return a.outputs["Attribute"]
    comb = ng.nodes.new("ShaderNodeCombineXYZ")
    ng.links.new(attr("rz", "FLOAT"), comb.inputs[2])
    e2r = ng.nodes.new("FunctionNodeEulerToRotation")
    ng.links.new(comb.outputs[0], e2r.inputs[0])
    ng.links.new(gi.outputs[0], iop.inputs["Points"])
    ng.links.new(ci.outputs[0], iop.inputs["Instance"])
    ng.links.new(attr("ix", "INT"), iop.inputs["Instance Index"])
    ng.links.new(e2r.outputs[0], iop.inputs["Rotation"])
    ng.links.new(attr("sc", "FLOAT"), iop.inputs["Scale"])
    ng.links.new(iop.outputs[0], go.inputs[0])
    ob.modifiers.new("inst", "NODES").node_group = ng
    return ob


def src_coll(name):
    c = bpy.data.collections.new(name)        # not linked to the scene: only used as instance source
    return c


# ---------------------------------------------------------------- world settings
def setup(pct, samples):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    sc.render.engine = "BLENDER_EEVEE"
    sc.render.resolution_x, sc.render.resolution_y = 1920, 1080
    sc.render.resolution_percentage = pct
    sc.render.fps = 30
    sc.render.image_settings.file_format = "PNG"
    ee = sc.eevee
    ee.taa_render_samples = samples
    ee.use_raytracing = True
    ee.ray_tracing_options.resolution_scale = "2"
    ee.use_shadows = True
    ee.shadow_ray_count = 2
    ee.shadow_step_count = 8
    ee.use_volumetric_shadows = True
    ee.volumetric_tile_size = "8"
    ee.volumetric_samples = 48
    ee.volumetric_start, ee.volumetric_end = 2.0, 9000.0
    ee.volumetric_sample_distribution = 0.95
    ee.fast_gi_method = "GLOBAL_ILLUMINATION"
    if os.environ.get("ANIM_FAST"):          # animation speed mode: coarser haze and shadows, same look
        ee.volumetric_tile_size = "16"
        ee.volumetric_samples = 24
        ee.use_volumetric_shadows = False
        ee.shadow_ray_count = 1
        ee.shadow_step_count = 4
    sc.view_settings.view_transform = "AgX"
    sc.view_settings.look = "AgX - Punchy"
    sc.view_settings.exposure = 0.0
    return sc


HAZE = True
CLOUD_COL = (1.25, 1.27, 1.32)
HAZE_COL = (0.62, 0.78, 1.0)
HAZE_DENS = 0.00022
SUN_DISC = False
SKY_STR = 0.2
SUN_EL, SUN_ROT = math.radians(38), math.radians(205)


def sky_world(sc):
    w = bpy.data.worlds.new("sky")
    w.use_nodes = True
    nt = w.node_tree
    for n in list(nt.nodes):
        nt.nodes.remove(n)
    out = nt.nodes.new("ShaderNodeOutputWorld")
    sky = nt.nodes.new("ShaderNodeTexSky")
    sky.sky_type = "MULTIPLE_SCATTERING"
    sky.sun_disc = SUN_DISC
    sky.sun_elevation, sky.sun_rotation = SUN_EL, SUN_ROT
    sky.altitude = 300
    sky.air_density, sky.aerosol_density = 1.0, 0.45
    # clouds painted on a high plane in view-direction space
    tc = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(tc.outputs["Generated"], sep.inputs[0])
    dz = math_n(nt, "MAXIMUM", sep.outputs[2], 0.0)
    inv = math_n(nt, "DIVIDE", 1.0, math_n(nt, "ADD", dz, 0.06))
    u = math_n(nt, "MULTIPLY", sep.outputs[0], inv)
    v = math_n(nt, "MULTIPLY", sep.outputs[1], inv)
    comb = nt.nodes.new("ShaderNodeCombineXYZ")
    nt.links.new(u, comb.inputs[0])
    nt.links.new(v, comb.inputs[1])
    nz = nt.nodes.new("ShaderNodeTexNoise")
    nz.noise_dimensions = "2D"
    nz.inputs["Scale"].default_value = 0.85
    nz.inputs["Detail"].default_value = 9.0
    nz.inputs["Roughness"].default_value = 0.58
    nz.inputs["Distortion"].default_value = 0.25
    nt.links.new(comb.outputs[0], nz.inputs["Vector"])
    cov = nt.nodes.new("ShaderNodeMapRange")
    cov.inputs[1].default_value, cov.inputs[2].default_value = 0.50, 0.62
    nt.links.new(nz.outputs["Fac"], cov.inputs[0])
    horizon = nt.nodes.new("ShaderNodeMapRange")
    horizon.inputs[1].default_value, horizon.inputs[2].default_value = 0.01, 0.16
    nt.links.new(sep.outputs[2], horizon.inputs[0])
    cloud = math_n(nt, "MULTIPLY", cov.outputs[0], horizon.outputs[0])
    # cloud shading: darker bellies where the noise is thick
    shade = nt.nodes.new("ShaderNodeMapRange")
    shade.inputs[1].default_value, shade.inputs[2].default_value = 0.60, 0.85
    shade.inputs[3].default_value, shade.inputs[4].default_value = 1.0, 0.72
    nt.links.new(nz.outputs["Fac"], shade.inputs[0])
    ccol = nt.nodes.new("ShaderNodeCombineColor")
    for i in range(3):
        nt.links.new(math_n(nt, "MULTIPLY", shade.outputs[0], CLOUD_COL[i]), ccol.inputs[i])
    mix = nt.nodes.new("ShaderNodeMix")
    mix.data_type = "RGBA"
    nt.links.new(cloud, mix.inputs["Factor"])
    skyb = nt.nodes.new("ShaderNodeBackground")
    skyb.inputs[1].default_value = SKY_STR
    nt.links.new(sky.outputs[0], skyb.inputs[0])
    # put the cloud colour through a background too, then mix shaders (keeps sky physically lit)
    cb = nt.nodes.new("ShaderNodeBackground")
    nt.links.new(ccol.outputs[0], cb.inputs[0])
    cb.inputs[1].default_value = 1.0
    ms = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(cloud, ms.inputs[0])
    nt.links.new(skyb.outputs[0], ms.inputs[1])
    nt.links.new(cb.outputs[0], ms.inputs[2])
    nt.links.new(ms.outputs[0], out.inputs["Surface"])
    # aerial haze: distant hills turn soft blue, like the references
    vol = nt.nodes.new("ShaderNodeVolumePrincipled")
    vol.inputs["Color"].default_value = (0.55, 0.72, 1.0, 1)
    vol.inputs["Density"].default_value = 0.00022
    vol.inputs["Absorption Color"].default_value = (1, 1, 1, 1)
    vol.inputs["Anisotropy"].default_value = 0.3
    if HAZE:   # a world volume blacks out EEVEE's world light, so the haze lives in a big box instead
        hm, hnt, hout = new_mat("haze")
        hv = hnt.nodes.new("ShaderNodeVolumePrincipled")
        hv.inputs["Color"].default_value = (*HAZE_COL, 1)
        hv.inputs["Density"].default_value = HAZE_DENS
        hv.inputs["Absorption Color"].default_value = (1, 1, 1, 1)
        hv.inputs["Anisotropy"].default_value = 0.35
        hnt.links.new(hv.outputs[0], hout.inputs["Volume"])
        bm = bmesh.new()
        bmesh.ops.create_cube(bm, size=1.0)
        hb = bm_obj("haze", bm, hm, smooth=False)
        hb.scale = (14000, 14000, 2600)
        hb.location = (0, 2000, 1000)
    sc.world = w

    sun = bpy.data.lights.new("sun", "SUN")
    sun.energy = 4.2
    sun.color = (1.0, 0.95, 0.86)
    sun.angle = math.radians(1.2)
    so = link(bpy.data.objects.new("sun", sun))
    d = Vector((math.cos(SUN_EL) * math.sin(SUN_ROT), math.cos(SUN_EL) * math.cos(SUN_ROT), math.sin(SUN_EL)))
    # sky_rotation 0 = sun toward +Y; match the lamp to the sky
    d = Vector((-math.sin(SUN_ROT) * math.cos(SUN_EL), math.cos(SUN_ROT) * math.cos(SUN_EL), math.sin(SUN_EL)))
    so.rotation_euler = (-d).to_track_quat("-Z", "Y").to_euler()
    return so


# ---------------------------------------------------------------- terrain
def rx(y):
    return 170 * math.sin(y / 560) + 55 * math.sin(y / 215 + 1.3)


CITY_Y = (550.0, 1750.0)
KNOLL = None   # set per shot (x, y, radius, height)


def city_mask(x, y):
    d = abs(x - rx(y))
    my = ss(CITY_Y[0] - 150, CITY_Y[0] + 50, y) * (1 - ss(CITY_Y[1] - 50, CITY_Y[1] + 200, y))
    return my * (1 - ss(520, 700, d))


def H(x, y):
    d = abs(x - rx(y))
    p = Vector((x / 900, y / 900, 0.3))
    n1 = noise.fractal(p, 1.0, 2.0, 5)
    n2 = noise.fractal(Vector((x / 350, y / 350, 2.1)), 1.0, 2.0, 4)
    bank = 5.5 * ss(26, 110, d)
    hills = (30 + 38 * n1 + 12 * n2) * ss(260, 1000, d)
    hills = max(hills, 0.0)
    mtn = ss(2400, 4800, y) * (650 + 520 * noise.fractal(Vector((x / 1500, y / 1500, 5.0)), 0.9, 2.1, 6))
    side = ss(1400, 3600, abs(x)) * (380 + 320 * noise.fractal(Vector((x / 1100, y / 1100, 9.0)), 0.9, 2.1, 6))
    h = bank + hills + max(mtn, 0) + max(side, 0) + 1.2 * n2
    cm = city_mask(x, y)
    h = h * (1 - cm) + (bank + 0.6 * n2) * cm
    if KNOLL:
        kx, ky, kr, kh = KNOLL
        dk = math.hypot(x - kx, y - ky)
        h += kh * math.exp(-(dk / kr) ** 2) * (1 - cm)
    if d < 30:
        h = min(h, -3.0 + 3.0 * (d / 30) ** 2)
    return h


def terrain_mat():
    m, nt, out = new_mat("terrain")
    p = nt.nodes.new("ShaderNodeBsdfPrincipled")
    p.inputs["Roughness"].default_value = 0.85
    p.inputs["Specular IOR Level"].default_value = 0.25
    geo = nt.nodes.new("ShaderNodeNewGeometry")
    sep_n = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(geo.outputs["Normal"], sep_n.inputs[0])
    sep_p = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(geo.outputs["Position"], sep_p.inputs[0])
    nz = nt.nodes.new("ShaderNodeTexNoise")
    nz.inputs["Scale"].default_value = 0.012
    nz.inputs["Detail"].default_value = 8
    nt.links.new(geo.outputs["Position"], nz.inputs["Vector"])
    nz2 = nt.nodes.new("ShaderNodeTexNoise")
    nz2.inputs["Scale"].default_value = 0.25
    nz2.inputs["Detail"].default_value = 6
    nt.links.new(geo.outputs["Position"], nz2.inputs["Vector"])
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    cr = ramp.color_ramp
    cr.elements[0].position, cr.elements[0].color = 0.35, (0.045, 0.16, 0.018, 1)
    cr.elements[1].position, cr.elements[1].color = 0.65, (0.16, 0.33, 0.04, 1)
    e = cr.elements.new(0.5)
    e.color = (0.08, 0.25, 0.03, 1)
    fine = math_n(nt, "ADD", math_n(nt, "MULTIPLY", nz.outputs["Fac"], 0.7), math_n(nt, "MULTIPLY", nz2.outputs["Fac"], 0.3))
    nt.links.new(fine, ramp.inputs[0])
    # rock on steep slopes and high peaks, snow on top
    rock = nt.nodes.new("ShaderNodeMapRange")
    rock.inputs[1].default_value, rock.inputs[2].default_value = 0.66, 0.5
    nt.links.new(sep_n.outputs[2], rock.inputs[0])
    high = nt.nodes.new("ShaderNodeMapRange")
    high.inputs[1].default_value, high.inputs[2].default_value = 900, 1150
    nt.links.new(sep_p.outputs[2], high.inputs[0])
    rockf = math_n(nt, "MAXIMUM", rock.outputs[0], math_n(nt, "MULTIPLY", high.outputs[0], 0.85))
    mix1 = nt.nodes.new("ShaderNodeMix")
    mix1.data_type = "RGBA"
    nt.links.new(rockf, mix1.inputs["Factor"])
    nt.links.new(ramp.outputs[0], mix1.inputs[6])
    mix1.inputs[7].default_value = (0.24, 0.23, 0.22, 1)
    snow = nt.nodes.new("ShaderNodeMapRange")
    snow.inputs[1].default_value, snow.inputs[2].default_value = 1050, 1200
    nt.links.new(math_n(nt, "ADD", sep_p.outputs[2], math_n(nt, "MULTIPLY", nz.outputs["Fac"], 160)), snow.inputs[0])
    snowf = math_n(nt, "MULTIPLY", snow.outputs[0], math_n(nt, "SUBTRACT", 1.0, math_n(nt, "MULTIPLY", rock.outputs[0], 0.6)))
    mix2 = nt.nodes.new("ShaderNodeMix")
    mix2.data_type = "RGBA"
    nt.links.new(snowf, mix2.inputs["Factor"])
    nt.links.new(mix1.outputs[2], mix2.inputs[6])
    mix2.inputs[7].default_value = (0.9, 0.92, 0.95, 1)
    nt.links.new(mix2.outputs[2], p.inputs["Base Color"])
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.35
    nt.links.new(nz2.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs[0], p.inputs["Normal"])
    nt.links.new(p.outputs[0], out.inputs[0])
    return m


def grid(name, x0, x1, y0, y1, nx, ny, mat, lift=0.0, warp=1.0, cx=0.0, cy=0.0):
    verts, faces = [], []
    for j in range(ny + 1):
        t = j / ny
        y = y0 + (y1 - y0) * t ** warp
        for i in range(nx + 1):
            x = x0 + (x1 - x0) * i / nx
            verts.append((x, y, H(x, y) + lift))
    for j in range(ny):
        for i in range(nx):
            a = j * (nx + 1) + i
            faces.append((a, a + 1, a + nx + 2, a + nx + 1))
    return mesh_obj(name, verts, faces, mat)


def water_mat():
    m, nt, out = new_mat("water")
    p = nt.nodes.new("ShaderNodeBsdfPrincipled")
    p.inputs["Base Color"].default_value = (0.02, 0.09, 0.11, 1)
    p.inputs["Roughness"].default_value = 0.04
    p.inputs["Specular IOR Level"].default_value = 0.6
    geo = nt.nodes.new("ShaderNodeNewGeometry")
    nz = nt.nodes.new("ShaderNodeTexNoise")
    nz.inputs["Scale"].default_value = 0.35
    nz.inputs["Detail"].default_value = 6
    nt.links.new(geo.outputs["Position"], nz.inputs["Vector"])
    b = nt.nodes.new("ShaderNodeBump")
    b.inputs["Strength"].default_value = 0.08
    nt.links.new(nz.outputs["Fac"], b.inputs["Height"])
    nt.links.new(b.outputs[0], p.inputs["Normal"])
    nt.links.new(p.outputs[0], out.inputs[0])
    return m


def river():
    verts, faces = [], []
    ys = [-900 + i * 6.0 for i in range(int((5200 + 900) / 6))]
    for j, y in enumerate(ys):
        c = rx(y)
        wdt = 34 if y < 2600 else 34 * (1 - ss(2600, 3600, y)) + 6
        verts += [(c - wdt, y, -0.4), (c + wdt, y, -0.4)]
        if j:
            a = 2 * (j - 1)
            faces.append((a, a + 1, a + 3, a + 2))
    return mesh_obj("river", verts, faces, water_mat(), smooth=False)


# ---------------------------------------------------------------- trees
def blob(bm, center, r, seed, sub=2, rough=0.28):
    m = bmesh.ops.create_icosphere(bm, subdivisions=sub, radius=r, matrix=Matrix.Translation(center))
    for v in m["verts"]:
        d = v.co - center
        k = 1 + rough * noise.noise(d * (2.2 / r) + Vector((seed, seed * 1.7, 0)))
        v.co = center + d * k
    return m


def tree_sources():
    coll = src_coll("trees")
    bark = pbr("bark", (0.09, 0.06, 0.04), 0.9)
    greens = [(0.05, 0.19, 0.02), (0.09, 0.26, 0.03), (0.04, 0.15, 0.03), (0.13, 0.29, 0.05), (0.06, 0.21, 0.07)]
    leaf_m = []
    for i, g in enumerate(greens):
        m, nt, out = new_mat(f"leaf{i}")
        p = nt.nodes.new("ShaderNodeBsdfPrincipled")
        p.inputs["Roughness"].default_value = 0.7
        p.inputs["Specular IOR Level"].default_value = 0.3
        p.inputs["Subsurface Weight"].default_value = 0.15
        tc = nt.nodes.new("ShaderNodeTexCoord")
        vo = nt.nodes.new("ShaderNodeTexVoronoi")
        vo.inputs["Scale"].default_value = 2.2
        nt.links.new(tc.outputs["Object"], vo.inputs["Vector"])
        oi = nt.nodes.new("ShaderNodeObjectInfo")
        ramp = nt.nodes.new("ShaderNodeValToRGB")
        ramp.color_ramp.elements[0].color = (g[0] * 0.55, g[1] * 0.55, g[2] * 0.55, 1)
        ramp.color_ramp.elements[1].color = (g[0] * 1.5, g[1] * 1.35, g[2] * 1.2, 1)
        nt.links.new(math_n(nt, "ADD", math_n(nt, "MULTIPLY", vo.outputs["Distance"], 0.8), math_n(nt, "MULTIPLY", oi.outputs["Random"], 0.35)), ramp.inputs[0])
        nt.links.new(ramp.outputs[0], p.inputs["Base Color"])
        bump = nt.nodes.new("ShaderNodeBump")
        bump.inputs["Strength"].default_value = 0.9
        nt.links.new(vo.outputs["Distance"], bump.inputs["Height"])
        nt.links.new(bump.outputs[0], p.inputs["Normal"])
        nt.links.new(p.outputs[0], out.inputs[0])
        leaf_m.append(m)
    objs = []
    # 0-2 broadleaf, 3 conifer, 4 poplar, 5 bush
    for k in range(3):
        bm = bmesh.new()
        bmesh.ops.create_cone(bm, cap_ends=True, segments=8, radius1=0.45, radius2=0.25, depth=5,
                              matrix=Matrix.Translation((0, 0, 2.5)))
        for f in bm.faces:
            f.material_index = 0
        n0 = len(bm.faces)
        rr = random.Random(k)
        for b in range(5 + k):
            c = Vector((rr.uniform(-1.6, 1.6), rr.uniform(-1.6, 1.6), 6.2 + rr.uniform(-1.0, 2.2)))
            blob(bm, c, rr.uniform(1.8, 2.8), b + 10 * k)
        for f in bm.faces[n0:] if hasattr(bm.faces, "__getitem__") else []:
            pass
        bm.faces.ensure_lookup_table()
        for f in bm.faces[n0:]:
            f.material_index = 1
        ob = bm_obj(f"tree{k}", bm, [bark, leaf_m[k]], coll=coll)
        objs.append(ob)
    # conifer
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=8, radius1=0.35, radius2=0.2, depth=3, matrix=Matrix.Translation((0, 0, 1.5)))
    n0 = len(bm.faces)
    for i in range(5):
        z = 2.2 + i * 2.0
        r = 3.0 * (1 - i / 5.6)
        m = bmesh.ops.create_cone(bm, cap_ends=True, segments=12, radius1=r, radius2=0.1, depth=3.4, matrix=Matrix.Translation((0, 0, z + 1.7)))
        for v in m["verts"]:
            v.co.x += 0.25 * noise.noise(v.co * 1.3)
            v.co.y += 0.25 * noise.noise(v.co * 1.3 + Vector((5, 0, 0)))
    bm.faces.ensure_lookup_table()
    for f in bm.faces[n0:]:
        f.material_index = 1
    objs.append(bm_obj("conifer", bm, [bark, leaf_m[2]], coll=coll))
    # poplar
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=8, radius1=0.35, radius2=0.2, depth=3, matrix=Matrix.Translation((0, 0, 1.5)))
    n0 = len(bm.faces)
    m = blob(bm, Vector((0, 0, 0)), 1.0, 33, sub=3, rough=0.18)
    for v in m["verts"]:
        v.co = Vector((v.co.x * 1.9, v.co.y * 1.9, v.co.z * 6.0 + 8.0))
    bm.faces.ensure_lookup_table()
    for f in bm.faces[n0:]:
        f.material_index = 1
    objs.append(bm_obj("poplar", bm, [bark, leaf_m[3]], coll=coll))
    # bush
    bm = bmesh.new()
    for b in range(4):
        blob(bm, Vector((R.uniform(-1, 1), R.uniform(-1, 1), 0.9 + R.uniform(0, 0.5))), R.uniform(1.0, 1.5), b + 50)
    objs.append(bm_obj("bush", bm, leaf_m[4], coll=coll))
    return coll, leaf_m


# ---------------------------------------------------------------- city
def window_mat(name, glass_col, frame_col, wscale=(0.33, 0.25)):
    m, nt, out = new_mat(name)
    p = nt.nodes.new("ShaderNodeBsdfPrincipled")
    tc = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(tc.outputs["Object"], sep.inputs[0])
    comb = nt.nodes.new("ShaderNodeCombineXYZ")
    nt.links.new(math_n(nt, "ADD", sep.outputs[0], sep.outputs[1]), comb.inputs[0])
    nt.links.new(sep.outputs[2], comb.inputs[1])
    br = nt.nodes.new("ShaderNodeTexBrick")
    br.offset = 0.0
    br.inputs["Scale"].default_value = 1.0
    br.inputs["Mortar Size"].default_value = 0.05
    br.inputs["Brick Width"].default_value = 3.0
    br.inputs["Row Height"].default_value = 3.6
    br.inputs["Color1"].default_value = (1, 1, 1, 1)
    br.inputs["Color2"].default_value = (0.7, 0.7, 0.7, 1)
    br.inputs["Mortar"].default_value = (0, 0, 0, 1)
    nt.links.new(comb.outputs[0], br.inputs["Vector"])
    fac = br.outputs["Fac"]             # 1 on mortar (frame), 0 on glass
    mix = nt.nodes.new("ShaderNodeMix")
    mix.data_type = "RGBA"
    nt.links.new(fac, mix.inputs["Factor"])
    mix.inputs[6].default_value = (*glass_col, 1)
    mix.inputs[7].default_value = (*frame_col, 1)
    nt.links.new(mix.outputs[2], p.inputs["Base Color"])
    rough = math_n(nt, "ADD", math_n(nt, "MULTIPLY", fac, 0.55), 0.05)
    nt.links.new(rough, p.inputs["Roughness"])
    met = math_n(nt, "MULTIPLY", math_n(nt, "SUBTRACT", 1.0, fac), 0.6)
    nt.links.new(met, p.inputs["Metallic"])
    nt.links.new(p.outputs[0], out.inputs[0])
    return m


def box(bm, c, sx, sy, sz, mi=0):
    m = bmesh.ops.create_cube(bm, size=1.0, matrix=Matrix.Translation(c) @ Matrix.Diagonal((sx, sy, sz, 1)))
    for f in {f for v in m["verts"] for f in v.link_faces}:
        f.material_index = mi
    return m


def tower_bm(w, d, h, style, rr):
    """Garden tower: glass block with planted ledges every few floors and green spills."""
    bm = bmesh.new()
    box(bm, Vector((0, 0, h / 2)), w, d, h, 0)
    step = rr.choice([10.8, 14.4, 18.0])
    z = step
    while z < h - 4:
        lw = w + 3.2
        ld = d + 3.2
        box(bm, Vector((0, 0, z)), lw, ld, 0.6, 1)               # concrete ledge
        box(bm, Vector((0, 0, z + 0.9)), lw - 0.4, ld - 0.4, 1.2, 2)  # hedge ring
        z += step
    box(bm, Vector((0, 0, h + 0.4)), w + 0.6, d + 0.6, 0.8, 1)
    return bm


def twist_bm(r, h, rr):
    bm = bmesh.new()
    floors = int(h / 3.6)
    for i in range(floors):
        a = math.radians(i * 2.6)
        mat = Matrix.Translation((0, 0, i * 3.6 + 1.6)) @ Matrix.Rotation(a, 4, "Z")
        m = bmesh.ops.create_cube(bm, size=1.0, matrix=mat @ Matrix.Diagonal((r * 2.1, r * 1.4, 0.5, 1)))
        for f in {f for v in m["verts"] for f in v.link_faces}:
            f.material_index = 1
        if i % 4 == 2:
            m = bmesh.ops.create_cube(bm, size=1.0, matrix=mat @ Matrix.Translation((0, 0, 0.7)) @ Matrix.Diagonal((r * 2.0, r * 1.3, 0.9, 1)))
            for f in {f for v in m["verts"] for f in v.link_faces}:
                f.material_index = 2
    m = bmesh.ops.create_cone(bm, cap_ends=True, segments=24, radius1=r * 0.62, radius2=r * 0.62, depth=floors * 3.6, matrix=Matrix.Translation((0, 0, floors * 1.8)))
    for f in {f for v in m["verts"] for f in v.link_faces}:
        f.material_index = 0
    return bm


def build_city(tree_coll):
    coll = bpy.data.collections.new("city")
    bpy.context.scene.collection.children.link(coll)
    glass = [window_mat("glassA", (0.18, 0.30, 0.38), (0.82, 0.84, 0.82)),
             window_mat("glassB", (0.25, 0.34, 0.36), (0.62, 0.60, 0.55)),
             window_mat("glassC", (0.12, 0.22, 0.30), (0.9, 0.9, 0.88))]
    concrete = pbr("concrete", (0.62, 0.6, 0.56), 0.8)
    hedge = bpy.data.materials["leaf1"]
    rr = random.Random(11)
    roof_pts, roof_idx, roof_sc, roof_rz = [], [], [], []
    spill_pts, spill_idx, spill_sc, spill_rz = [], [], [], []
    taken = []
    for gy in range(int(CITY_Y[0]), int(CITY_Y[1]), 52):
        for side in (-1, 1):
            for k in range(7):
                y = gy + rr.uniform(-10, 10)
                off = 75 + k * 58 + rr.uniform(-12, 12)
                x = rx(y) + side * off
                if rr.random() < 0.18:
                    continue
                centre = 1 - abs((y - 1150) / 650)
                hmax = 40 + 170 * centre ** 1.3 * (1 - k / 9)
                h = rr.uniform(0.45, 1.0) * hmax + 18
                w, d = rr.uniform(18, 30), rr.uniform(18, 30)
                if any(math.hypot(x - a, y - b) < 34 for a, b in taken):
                    continue
                taken.append((x, y))
                if h > 120 and rr.random() < 0.35:
                    bm = twist_bm(rr.uniform(11, 14), h, rr)
                else:
                    bm = tower_bm(w, d, h, 0, rr)
                ob = bm_obj("tower", bm, [rr.choice(glass), concrete, hedge], smooth=False, coll=coll)
                ob.location = (x, y, H(x, y) - 0.5)
                ob.rotation_euler.z = rr.choice([0, math.radians(rr.uniform(-12, 12))])
                # trees on the roof
                for _ in range(int(w * d / 140)):
                    roof_pts.append((x + rr.uniform(-w / 2.6, w / 2.6), y + rr.uniform(-d / 2.6, d / 2.6), ob.location.z + h + 0.6))
                    roof_idx.append(rr.choice([0, 1, 2, 5]))
                    roof_sc.append(rr.uniform(0.45, 0.8))
                    roof_rz.append(rr.uniform(0, 6.3))
                # nature reclaiming: green spills down the facades
                for _ in range(int(h / 9)):
                    fz = ob.location.z + rr.uniform(3, h * 0.95)
                    face = rr.randrange(4)
                    fx = x + (w / 2 + 0.5) * (1 if face == 0 else -1 if face == 1 else 0) + (rr.uniform(-w / 2, w / 2) if face > 1 else 0)
                    fy = y + (d / 2 + 0.5) * (1 if face == 2 else -1 if face == 3 else 0) + (rr.uniform(-d / 2, d / 2) if face < 2 else 0)
                    spill_pts.append((fx, fy, fz))
                    spill_idx.append(5)
                    spill_sc.append(rr.uniform(0.9, 2.2))
                    spill_rz.append(rr.uniform(0, 6.3))
    instancer("roof_trees", roof_pts, tree_coll, roof_idx, roof_sc, roof_rz, coll)
    instancer("facade_green", spill_pts, tree_coll, spill_idx, spill_sc, spill_rz, coll)
    return taken


def crystal_mat():
    m, nt, out = new_mat("crystal")
    p = nt.nodes.new("ShaderNodeBsdfPrincipled")
    p.inputs["Base Color"].default_value = (0.55, 0.9, 1.0, 1)
    p.inputs["Roughness"].default_value = 0.03
    p.inputs["Metallic"].default_value = 0.2
    p.inputs["Transmission Weight"].default_value = 0.65
    p.inputs["IOR"].default_value = 1.45
    lw = nt.nodes.new("ShaderNodeLayerWeight")
    lw.inputs["Blend"].default_value = 0.35
    p.inputs["Emission Color"].default_value = (0.35, 0.85, 1.0, 1)
    nt.links.new(math_n(nt, "MULTIPLY", lw.outputs["Fresnel"], 3.5), p.inputs["Emission Strength"])
    nt.links.new(p.outputs[0], out.inputs[0])
    return m


def spire(bm, c, r, h, mi=0):
    m = bmesh.ops.create_cone(bm, cap_ends=True, segments=6, radius1=r, radius2=r, depth=h, matrix=Matrix.Translation(c + Vector((0, 0, h / 2))))
    m2 = bmesh.ops.create_cone(bm, cap_ends=True, segments=6, radius1=r, radius2=0.0, depth=r * 3.2, matrix=Matrix.Translation(c + Vector((0, 0, h + r * 1.6))))
    for f in {f for v in m["verts"] + m2["verts"] for f in v.link_faces}:
        f.material_index = mi


ISLE = Vector((0, 0, 0))


def floating_isle(tree_coll, centre):
    global ISLE
    ISLE = centre
    coll = bpy.data.collections.new("isle")
    bpy.context.scene.collection.children.link(coll)
    rock = pbr("isle_rock", (0.30, 0.25, 0.21), 0.9)
    grass = bpy.data.materials["terrain"]
    bm = bmesh.new()
    m = bmesh.ops.create_cone(bm, cap_ends=True, segments=48, radius1=150, radius2=5, depth=210,
                              matrix=Matrix.Translation((0, 0, -105)) @ Matrix.Rotation(math.pi, 4, "X"))
    bmesh.ops.subdivide_edges(bm, edges=bm.edges[:], cuts=6, use_grid_fill=True)
    for v in bm.verts:
        if v.co.z < -1:
            k = 1 + 0.35 * noise.noise(v.co / 40) + 0.12 * noise.noise(v.co / 12)
            v.co.x *= k
            v.co.y *= k
            v.co.z *= 1 + 0.25 * noise.noise(v.co / 30 + Vector((3, 3, 3)))
    isle = bm_obj("isle", bm, rock, coll=coll)
    bm = bmesh.new()
    bmesh.ops.create_circle(bm, cap_ends=True, segments=48, radius=152)
    for v in bm.verts:
        v.co.z = 0.6 + 2.0 * noise.noise(v.co / 30)
    top = bm_obj("isle_top", bm, pbr("isle_grass", (0.08, 0.25, 0.03), 0.85), coll=coll)
    for o in (isle, top):
        o.location = centre
    # crystal citadel
    bm = bmesh.new()
    rr = random.Random(5)
    spire(bm, Vector((0, 0, 0)), 11, 210)
    for i in range(16):
        a = i / 16 * 6.283 + rr.uniform(-0.1, 0.1)
        rad = rr.uniform(18, 70)
        spire(bm, Vector((math.cos(a) * rad, math.sin(a) * rad, 0)), rr.uniform(4, 8), rr.uniform(40, 160) * (1 - rad / 110))
    cr = bm_obj("crystals", bm, crystal_mat(), smooth=False, coll=coll)
    cr.location = centre
    # light falls from the island like a waterfall
    beam_m = hologram("beam", (0.4, 0.9, 1.0), 1.6, core=0.05)
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=False, segments=32, radius1=10, radius2=30, depth=centre.z, matrix=Matrix.Translation((0, 0, -centre.z / 2)))
    beam = bm_obj("beam", bm, beam_m, coll=coll)
    beam.location = centre
    # trees around the rim
    pts, ix, sc_, rz = [], [], [], []
    for i in range(140):
        a = rr.uniform(0, 6.283)
        rad = rr.uniform(80, 145)
        pts.append((centre.x + math.cos(a) * rad, centre.y + math.sin(a) * rad, centre.z + 0.5))
        ix.append(rr.choice([0, 1, 2, 3, 4, 5]))
        sc_.append(rr.uniform(0.8, 1.4))
        rz.append(rr.uniform(0, 6.3))
    instancer("isle_trees", pts, tree_coll, ix, sc_, rz, coll)
    return coll


def scatter_trees(tree_coll, taken, n, region, near=None):
    pts, ix, sc_, rz = [], [], [], []
    x0, x1, y0, y1 = region
    rr = random.Random(23)
    tries = 0
    while len(pts) < n and tries < n * 6:
        tries += 1
        x, y = rr.uniform(x0, x1), rr.uniform(y0, y1)
        d = abs(x - rx(y))
        if d < 42:
            continue
        h = H(x, y)
        if h > 720:
            continue
        cm = city_mask(x, y)
        if cm > 0.3 and rr.random() < 0.85:
            continue
        if near and math.hypot(x - near[0], y - near[1]) < near[2]:
            continue
        # forests come in patches
        f = noise.noise(Vector((x / 260, y / 260, 4.0)))
        if f < -0.15 and rr.random() < 0.85:
            continue
        pts.append((x, y, h - 0.3))
        k = rr.random()
        ix.append(0 if k < 0.25 else 1 if k < 0.45 else 2 if k < 0.6 else 3 if k < 0.78 else 4 if k < 0.88 else 5)
        sc_.append(rr.uniform(0.8, 1.6) * (1.4 if d < 120 else 1.0))
        rz.append(rr.uniform(0, 6.3))
    return instancer("forest", pts, tree_coll, ix, sc_, rz)


# ---------------------------------------------------------------- saucers
def saucer(name, accent):
    coll = bpy.data.collections.new(name)
    bpy.context.scene.collection.children.link(coll)
    hull = pbr("hull", (0.85, 0.87, 0.9), 0.18, metal=0.9, coat=0.6)
    dome = pbr("dome", (0.5, 0.85, 1.0), 0.05, metal=0.1, emit=(0.4, 0.85, 1.0), emit_str=0.8)
    glow = emit_mat("ring_" + name, accent, 14.0)
    bm = bmesh.new()
    m = bmesh.ops.create_uvsphere(bm, u_segments=48, v_segments=16, radius=1.0)
    for v in m["verts"]:
        v.co = Vector((v.co.x * 9, v.co.y * 9, v.co.z * 1.7))
    hb = bm_obj(name + "_hull", bm, hull, coll=coll)
    bm = bmesh.new()
    m = bmesh.ops.create_uvsphere(bm, u_segments=32, v_segments=12, radius=3.4)
    db = bm_obj(name + "_dome", bm, dome, coll=coll)
    db.location.z = 0.9
    bm = bmesh.new()
    bmesh.ops.create_circle(bm, cap_ends=True, segments=48, radius=4.2)
    rg = bm_obj(name + "_glow", bm, glow, coll=coll)
    rg.location.z = -1.72
    bm = bmesh.new()
    for i in range(12):
        a = i / 12 * 6.283
        bmesh.ops.create_uvsphere(bm, u_segments=8, v_segments=6, radius=0.35, matrix=Matrix.Translation((math.cos(a) * 8.0, math.sin(a) * 8.0, -0.3)))
    lt = bm_obj(name + "_lights", bm, glow, coll=coll)
    root = link(bpy.data.objects.new(name, None), coll)
    for o in (hb, db, rg, lt):
        o.parent = root
    return root


# ---------------------------------------------------------------- robots
def robot(name, accent, coll=None):
    """Cute glossy robot like the owner's refs: big round head, black visor, cyan eyes and smile."""
    if coll is None:
        coll = bpy.data.collections.new(name)
        bpy.context.scene.collection.children.link(coll)
    white = bpy.data.materials.get("bot_white") or pbr("bot_white", (0.92, 0.93, 0.95), 0.22, coat=1.0)
    visor = bpy.data.materials.get("bot_visor") or pbr("bot_visor", (0.01, 0.012, 0.02), 0.08, coat=1.0, spec=0.8)
    eye = bpy.data.materials.get("bot_eye") or emit_mat("bot_eye", (0.25, 0.95, 1.0), 9.0)
    acc = pbr("acc_" + name, accent, 0.25, coat=0.8, emit=accent, emit_str=1.6)
    joint = bpy.data.materials.get("bot_joint") or pbr("bot_joint", (0.25, 0.27, 0.3), 0.4, metal=0.7)

    def part(nm, bm, mat, parent, loc=(0, 0, 0)):
        o = bm_obj(name + "_" + nm, bm, mat, coll=coll)
        o.parent = parent
        o.location = loc
        return o

    def ellip(rx_, ry_, rz_, seg=40):
        bm = bmesh.new()
        m = bmesh.ops.create_uvsphere(bm, u_segments=seg, v_segments=seg // 2, radius=1.0)
        for v in m["verts"]:
            v.co = Vector((v.co.x * rx_, v.co.y * ry_, v.co.z * rz_))
        return bm

    root = link(bpy.data.objects.new(name, None), coll)
    hips = link(bpy.data.objects.new(name + "_hips", None), coll)
    hips.parent = root
    hips.location = (0, 0, 0.42)
    body = part("body", ellip(0.27, 0.23, 0.30), white, hips, (0, 0, 0.22))
    part("belly", ellip(0.13, 0.05, 0.10, 24), acc, body, (0, -0.205, 0.02))
    head = link(bpy.data.objects.new(name + "_headpivot", None), coll)
    head.parent = body
    head.location = (0, 0, 0.30)
    part("head", ellip(0.42, 0.37, 0.35, 56), white, head, (0, 0, 0.30))
    # visor sits in front of the head
    bm = ellip(0.355, 0.30, 0.265, 48)
    part("visor", bm, visor, head, (0, -0.085, 0.29))
    for sx in (-1, 1):
        e = part(f"eye{sx}", ellip(0.055, 0.03, 0.075, 20), eye, head, (sx * 0.12, -0.375, 0.32))
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=20, radius1=0.035, radius2=0.035, depth=0.012)
    sm = bmesh.new()
    # smile: small arc of beads
    for i in range(9):
        a = math.radians(-50 + i * 12.5)
        bmesh.ops.create_uvsphere(sm, u_segments=8, v_segments=6, radius=0.017,
                                  matrix=Matrix.Translation((math.sin(a) * 0.09, 0, -math.cos(a) * 0.05)))
    bm.free()
    part("smile", sm, eye, head, (0, -0.39, 0.22))
    for sx in (-1, 1):
        bm = bmesh.new()
        bmesh.ops.create_cone(bm, cap_ends=True, segments=32, radius1=0.12, radius2=0.12, depth=0.09,
                              matrix=Matrix.Rotation(math.pi / 2, 4, "Y"))
        part(f"ear{sx}", bm, white, head, (sx * 0.42, 0, 0.30))
        bm = bmesh.new()
        bmesh.ops.create_cone(bm, cap_ends=True, segments=32, radius1=0.075, radius2=0.075, depth=0.1,
                              matrix=Matrix.Rotation(math.pi / 2, 4, "Y"))
        part(f"earglow{sx}", bm, acc, head, (sx * 0.445, 0, 0.30))
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=10, radius1=0.012, radius2=0.012, depth=0.16, matrix=Matrix.Translation((0, 0, 0.08)))
    part("antenna", bm, joint, head, (0, 0, 0.64))
    part("antip", ellip(0.035, 0.035, 0.035, 16), acc, head, (0, 0, 0.73))
    arms = []
    for sx in (-1, 1):
        sh = link(bpy.data.objects.new(f"{name}_sh{sx}", None), coll)
        sh.parent = body
        sh.location = (sx * 0.27, 0, 0.12)
        part(f"arm{sx}", ellip(0.065, 0.065, 0.17, 20), white, sh, (sx * 0.03, 0, -0.14))
        part(f"hand{sx}", ellip(0.06, 0.06, 0.06, 16), acc, sh, (sx * 0.035, 0, -0.32))
        arms.append(sh)
    legs = []
    for sx in (-1, 1):
        lg = link(bpy.data.objects.new(f"{name}_leg{sx}", None), coll)
        lg.parent = hips
        lg.location = (sx * 0.12, 0, 0.0)
        part(f"thigh{sx}", ellip(0.07, 0.07, 0.14, 20), joint, lg, (0, 0, -0.12))
        part(f"foot{sx}", ellip(0.1, 0.13, 0.07, 20), white, lg, (0, -0.02, -0.33))
        legs.append(lg)
    root["parts"] = 1
    return dict(root=root, hips=hips, body=body, head=head, arms=arms, legs=legs)


def pose_robot(rb, t, walk=0.0, wave=0.0, look=0.0, seed=0.0):
    ph = t * 2 * math.pi * 1.6 + seed
    rb["hips"].location.z = 0.42 + abs(math.sin(ph)) * 0.035 * walk + 0.012 * math.sin(t * 2.1 + seed) * (1 - walk)
    for i, lg in enumerate(rb["legs"]):
        lg.rotation_euler.x = math.sin(ph + i * math.pi) * 0.55 * walk
    for i, sh in enumerate(rb["arms"]):
        sh.rotation_euler.x = -math.sin(ph + i * math.pi) * 0.5 * walk
        sh.rotation_euler.y = (-1 if i == 0 else 1) * 0.12
    if wave:
        sh = rb["arms"][1]
        sh.rotation_euler.y = 2.5 * wave
        sh.rotation_euler.x = 0.0
        sh.rotation_euler.z = 0.35 * math.sin(t * 9) * wave
    rb["head"].rotation_euler.z = look + 0.08 * math.sin(t * 1.3 + seed)
    rb["head"].rotation_euler.x = 0.06 * math.sin(t * 1.7 + seed)
    rb["body"].rotation_euler.y = 0.05 * math.sin(ph) * walk


# ---------------------------------------------------------------- spirits (metaballs)
def meta_spirit(name, kind, col, t=0.0):
    mb = bpy.data.metaballs.new(name)
    mb.resolution = 0.06
    mb.render_resolution = 0.03
    mb.threshold = 0.6
    ob = link(bpy.data.objects.new(name, mb))
    mb.materials.append(hologram("holo_" + name, col, 4.5))

    def el(x, y, z, r, sx=1, sy=1, sz=1, neg=False):
        e = mb.elements.new()
        e.type = "ELLIPSOID"
        e.co = (x, y, z)
        e.radius = r
        e.size_x, e.size_y, e.size_z = sx, sy, sz
        if neg:
            e.use_negative = True
        return e

    w = math.sin(t * 2.4)
    if kind == "whale":
        for i in range(9):
            u = i / 8
            el(0, -2.2 + u * 5.0, 0.15 * math.sin(u * 3 + t * 2) * u, 1.0, 1.0 * (1 - u * 0.75) + 0.1, 0.9, 0.8 * (1 - u * 0.7) + 0.12)
        el(0, -2.6, -0.1, 0.9, 0.8, 0.8, 0.6)
        for s in (-1, 1):
            el(s * 1.6, -0.9, -0.5, 0.6, 1.3, 0.45, 0.12)
            el(s * 0.9, 3.2, 0.5 * w, 0.6, 1.1, 0.55, 0.1)
    elif kind == "fox":
        el(0, 0, 0.9, 0.9, 0.55, 1.1, 0.5)
        el(0, -1.05, 1.35, 0.55, 0.65, 0.65, 0.6)
        el(0, -1.55, 1.2, 0.35, 0.4, 0.8, 0.35)
        for s in (-1, 1):
            el(s * 0.3, -1.0, 1.95, 0.32, 0.25, 0.15, 0.55)
        for i in range(5):
            u = i / 4
            el(0.12 * math.sin(t * 3 + u * 2), 1.0 + u * 1.3, 1.0 + 0.6 * u, 0.55 - 0.05 * i, 0.6 + 0.3 * math.sin(u * 3.1), 0.8, 0.6)
        for s in (-1, 1):
            for f in (-0.6, 0.6):
                sw = 0.25 * math.sin(t * 6 + (0 if s * f > 0 else math.pi))
                el(s * 0.28, f + sw, 0.35, 0.22, 0.4, 0.4, 1.4)
    elif kind in ("bird", "phoenix", "owl", "hawk"):
        el(0, 0, 0, 0.7, 0.55, 1.2, 0.55)
        el(0, -0.95, 0.35, 0.5, 0.6, 0.6, 0.6)
        el(0, -1.4, 0.3, 0.2, 0.2, 0.6, 0.2)
        for s in (-1, 1):
            for i in range(4):
                u = (i + 1) / 4
                el(s * (0.4 + u * 1.9), 0.1 + u * 0.4, w * 1.1 * u, 0.5, 1.0, 0.75 - 0.1 * i, 0.12)
        for i in range(3 if kind != "phoenix" else 6):
            u = (i + 1) / 3
            el(0, 1.0 + u * (0.9 if kind != "phoenix" else 1.7), -0.1 - 0.1 * u, 0.4, 0.45 + 0.2 * u, 0.6, 0.1)
    ob["kind"] = kind
    return ob


# ---------------------------------------------------------------- fairies
def fairy(name, col):
    coll = bpy.data.collections.new(name)
    bpy.context.scene.collection.children.link(coll)
    core = emit_mat("fcore_" + name, (1.0, 0.95, 0.8), 25.0)
    wing = hologram("fwing_" + name, col, 3.5, core=0.2)
    root = link(bpy.data.objects.new(name, None), coll)
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=16, v_segments=8, radius=0.06)
    b = bm_obj(name + "_core", bm, core, coll=coll)
    b.parent = root
    wings = []
    for s in (-1, 1):
        for up, sz in ((1, 0.22), (-1, 0.15)):
            bm = bmesh.new()
            m = bmesh.ops.create_uvsphere(bm, u_segments=20, v_segments=10, radius=1.0)
            for v in m["verts"]:
                v.co = Vector((v.co.x * sz * 0.55 + s * sz * 0.55, v.co.y * 0.01, v.co.z * sz * 0.85 + up * sz * 0.45))
            wo = bm_obj(f"{name}_w{s}{up}", bm, wing, coll=coll)
            wo.parent = root
            wings.append((wo, s))
    return dict(root=root, wings=wings)


def pose_fairy(fy, t, pos, seed):
    fy["root"].location = pos
    flap = math.sin(t * 40 + seed) * 0.9
    for wo, s in fy["wings"]:
        wo.rotation_euler.z = s * flap * 0.6


def sparkle_trail(name, pts, col):
    """Small glowing points left behind (instanced tiny spheres)."""
    coll = src_coll(name + "_src")
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=1, radius=1.0)
    s = bm_obj(name + "_dot", bm, emit_mat(name + "_m", col, 18.0), coll=coll)
    return instancer(name, [p for p, _ in pts], coll, [0] * len(pts), [r for _, r in pts], [0.0] * len(pts))


# ---------------------------------------------------------------- path
def path_mesh(name, pts, width, mat, edge_mat):
    verts, faces, ev, ef = [], [], [], []
    for i, p in enumerate(pts):
        a = pts[max(i - 1, 0)]
        b = pts[min(i + 1, len(pts) - 1)]
        tng = (Vector(b) - Vector(a)).normalized()
        nrm = Vector((-tng.y, tng.x, 0)).normalized()
        P = Vector(p)
        verts += [tuple(P - nrm * width / 2), tuple(P + nrm * width / 2)]
        ev += [tuple(P - nrm * (width / 2 + 0.12) + Vector((0, 0, 0.04))), tuple(P - nrm * (width / 2) + Vector((0, 0, 0.04))),
               tuple(P + nrm * (width / 2) + Vector((0, 0, 0.04))), tuple(P + nrm * (width / 2 + 0.12) + Vector((0, 0, 0.04)))]
        if i:
            k = 2 * (i - 1)
            faces.append((k, k + 1, k + 3, k + 2))
            k = 4 * (i - 1)
            ef += [(k, k + 1, k + 5, k + 4), (k + 2, k + 3, k + 7, k + 6)]
    mesh_obj(name, verts, faces, mat, smooth=False)
    mesh_obj(name + "_edge", ev, ef, edge_mat, smooth=False)


# ---------------------------------------------------------------- shots
def cam_obj(eye, target, lens=24):
    cd = bpy.data.cameras.new("cam")
    cd.lens = lens
    cd.clip_start, cd.clip_end = 0.1, 30000
    cam = link(bpy.data.objects.new("cam", cd))
    cam.location = eye
    cam.rotation_euler = (Vector(target) - Vector(eye)).to_track_quat("-Z", "Y").to_euler()
    bpy.context.scene.camera = cam
    return cam


def build_establish(t_list, out, pct, samples):
    global KNOLL
    sc = setup(pct, samples)
    ky = -240.0
    kx = rx(ky) - 300.0
    KNOLL = (kx, ky, 190.0, 34.0)
    sky_world(sc)
    tm = terrain_mat()
    tree_coll, leaf_m = tree_sources()
    # big terrain with fine foreground patch
    grid("terrain", -5200, 5200, -1400, 7200, 420, 420, tm, lift=-0.25)
    grid("knoll", kx - 170, kx + 170, ky - 120, ky + 220, 240, 240, tm)
    river()
    taken = build_city(tree_coll)
    isle_c = Vector((rx(1250) + 40, 1250, 330))
    floating_isle(tree_coll, isle_c)
    scatter_trees(tree_coll, taken, 26000, (-3200, 3200, -700, 3600), near=(kx, ky + 30, 70))
    # knoll path with glowing tech edges
    pts = []
    for i in range(120):
        u = i / 119
        y = ky - 60 + u * 230
        x = kx - 30 + 22 * math.sin(u * 3.2) + u * 60
        pts.append((x, y, H(x, y) + 0.06))
    path_mesh("path", pts, 2.6, pbr("stone", (0.72, 0.70, 0.64), 0.6), emit_mat("path_glow", (0.3, 0.9, 1.0), 6.0))
    # flowers and grass tufts on the knoll
    fl_coll = src_coll("flowers")
    for i, c in enumerate([(1.0, 0.85, 0.2), (1.0, 0.45, 0.6), (0.7, 0.55, 1.0), (1.0, 1.0, 1.0)]):
        bm = bmesh.new()
        for k in range(5):
            bmesh.ops.create_uvsphere(bm, u_segments=8, v_segments=6, radius=0.09,
                                      matrix=Matrix.Translation((R.uniform(-0.25, 0.25), R.uniform(-0.25, 0.25), 0.35 + R.uniform(0, 0.2))))
        bm_obj(f"flower{i}", bm, pbr(f"petal{i}", c, 0.5, emit=c, emit_str=0.15), coll=fl_coll)
    bm = bmesh.new()
    for k in range(14):
        a = k / 14 * 6.283
        bmesh.ops.create_cone(bm, cap_ends=False, segments=3, radius1=0.035, radius2=0.0, depth=0.55,
                              matrix=Matrix.Translation((math.cos(a) * 0.12, math.sin(a) * 0.12, 0.27)) @ Matrix.Rotation(0.3, 4, Vector((-math.sin(a), math.cos(a), 0))))
    bm_obj("tuft", bm, bpy.data.materials["leaf3"], coll=fl_coll)
    fp, fi, fs, fr = [], [], [], []
    rr = random.Random(3)
    for _ in range(60000):
        x, y = rr.uniform(kx - 160, kx + 160), rr.uniform(ky - 110, ky + 210)
        if math.hypot(x - kx, (y - ky) * 0.8) > 165:
            continue
        fp.append((x, y, H(x, y)))
        fi.append(4 if rr.random() < 0.8 else rr.randrange(4))
        fs.append(rr.uniform(0.8, 1.8))
        fr.append(rr.uniform(0, 6.3))
    instancer("meadow", fp, fl_coll, fi, fs, fr)
    # a few trees framing the knoll
    tp = [(kx - 60, ky + 40), (kx + 75, ky + 10), (kx - 95, ky + 110), (kx + 110, ky + 150), (kx - 40, ky + 175)]
    instancer("knoll_trees", [(x, y, H(x, y) - 0.2) for x, y in tp], tree_coll, [0, 2, 3, 1, 4], [1.5, 1.7, 1.4, 1.6, 1.3], [0.3, 1.2, 2.5, 4.0, 5.0])

    # robots walking the path
    bots = []
    accents = [(0.15, 0.75, 1.0), (1.0, 0.55, 0.15), (0.5, 1.0, 0.45), (1.0, 0.35, 0.6), (0.7, 0.5, 1.0)]
    for i, a in enumerate(accents):
        rb = robot(f"bot{i}", a)
        bots.append(rb)
    saucers = [saucer(f"ufo{i}", c) for i, c in enumerate([(0.3, 0.9, 1.0), (1.0, 0.6, 0.2), (0.5, 1.0, 0.6), (0.9, 0.5, 1.0), (0.3, 0.9, 1.0)])]
    fairies = [fairy(f"fairy{i}", c) for i, c in enumerate([(1.0, 0.6, 0.9), (0.5, 0.9, 1.0), (1.0, 0.9, 0.4), (0.7, 1.0, 0.6), (0.9, 0.6, 1.0), (0.5, 0.9, 1.0)])]

    eye = Vector((kx - 18, ky - 58, H(kx - 18, ky - 58) + 3.2))
    target = Vector((rx(1150) - 40, 1150, 110))
    cam = cam_obj(eye, target, lens=22)

    for t in t_list:
        # camera glides forward and rises slowly
        cam.location = eye + Vector((0.0, 1.2 * t, 0.25 * t))
        cam.rotation_euler = (target - cam.location).to_track_quat("-Z", "Y").to_euler()
        for i, rb in enumerate(bots):
            u = ((t * 0.9 + i * 6.5) % 60) / 230
            k = min(int(u * 119), 118)
            p, q = Vector(pts[k]), Vector(pts[k + 1])
            pos = p.lerp(q, u * 119 - k)
            dirv = (q - p).normalized()
            rb["root"].location = pos + Vector((((i % 2) - 0.5) * 0.9, 0, 0))
            rb["root"].rotation_euler.z = math.atan2(dirv.y, dirv.x) - math.pi / 2 + math.pi
            pose_robot(rb, t, walk=1.0, wave=(1.0 if i == 1 else 0.0), seed=i * 1.7)
            rb["root"].scale = (2.0, 2.0, 2.0)
        for i, s in enumerate(saucers):
            a = t * 0.05 + i * 1.25
            s.location = (rx(1200) + math.cos(a) * (500 + i * 120), 1300 + math.sin(a) * (400 + i * 90), 260 + i * 70 + 10 * math.sin(t + i))
            s.rotation_euler = (0.06 * math.sin(t + i), 0.08 * math.cos(t * 0.7 + i), t * 0.8)
        for i, fy in enumerate(fairies):
            base = eye + Vector((-6 + i * 2.6, 9 + 3 * (i % 3), -0.6 + 0.4 * (i % 2)))
            pos = base + Vector((1.5 * math.sin(t * 0.7 + i), 1.2 * math.sin(t * 0.5 + i * 2), 0.6 * math.sin(t * 1.3 + i)))
            pose_fairy(fy, t, pos, i)
            fy["root"].scale = (1.5, 1.5, 1.5)
        # spirits: a sky whale gliding over the valley, a fox trotting the knoll, a bird near the island
        for o in [o for o in bpy.data.objects if o.get("kind")]:
            bpy.data.objects.remove(o)
        wh = meta_spirit("whale", "whale", (0.45, 0.85, 1.0), t)
        wh.location = (rx(600) - 120 + 4 * t, 600 + 6 * t, 120)
        wh.rotation_euler.z = math.radians(-60)
        wh.scale = (14, 14, 14)
        fx = meta_spirit("fox", "fox", (1.0, 0.7, 0.35), t)
        fx.location = Vector(pts[60]) + Vector((5, 4, 0.0))
        fx.rotation_euler.z = math.radians(150)
        fx.scale = (1.4, 1.4, 1.4)
        bd = meta_spirit("phoenix", "phoenix", (1.0, 0.55, 0.25), t)
        bd.location = isle_c + Vector((-170 + 3 * t, -120, 120))
        bd.rotation_euler.z = math.radians(-100)
        bd.scale = (9, 9, 9)
        sc.render.filepath = str(Path(out) / f"establish_{t:05.1f}.png")
        bpy.ops.render.render(write_still=True)


def base_world(sc, tree_n=30000, near=None):
    sky_world(sc)
    tm = terrain_mat()
    tree_coll, _ = tree_sources()
    grid("terrain", -5200, 5200, -1400, 7200, 480, 480, tm, lift=-0.25)
    river()
    taken = build_city(tree_coll)
    isle_c = Vector((rx(1250) + 60, 1300, 360))
    floating_isle(tree_coll, isle_c)
    scatter_trees(tree_coll, taken, tree_n, (-3400, 3400, -900, 3800), near=near)
    return tree_coll, tm, isle_c


def build_aerial(t_list, out, pct, samples):
    sc = setup(pct, samples)
    tree_coll, tm, isle_c = base_world(sc, 42000)
    saucers = [saucer(f"ufo{i}", c) for i, c in enumerate([(0.3, 0.9, 1.0), (1.0, 0.6, 0.2), (0.5, 1.0, 0.6), (0.9, 0.5, 1.0), (0.3, 0.9, 1.0), (1.0, 0.8, 0.3)])]
    y0 = -420.0
    eye0 = Vector((rx(y0) - 160, y0, 165))
    target0 = Vector((rx(1150) - 10, 1150, 70))
    cam = cam_obj(eye0, target0, lens=27)
    for t in t_list:
        eye = eye0 + Vector((0.6 * t, 4.0 * t, -0.4 * t))
        cam.location = eye
        tgt = target0 + Vector((0, 2.0 * t, 0))
        cam.rotation_euler = (tgt - eye).to_track_quat("-Z", "Y").to_euler()
        paths = [  # (start, velocity) : saucers roam over the city and valley
            (Vector((rx(700) - 380, 700, 120)), Vector((9, 4, 0.3))),
            (Vector((rx(1000) + 300, 1000, 210)), Vector((-7, 3, 0))),
            (Vector((rx(1500) - 100, 1500, 300)), Vector((6, -2, 0.5))),
            (Vector((rx(300) + 120, 300, 95)), Vector((-4, 7, 0.2))),
            (Vector((rx(1900) + 400, 1900, 420)), Vector((-8, 0, 0))),
            (Vector((rx(-60) - 40, -60, 140)), Vector((5, 6, 0.6))),
        ]
        for i, s in enumerate(saucers):
            p, v = paths[i]
            s.location = p + v * t + Vector((0, 0, 3 * math.sin(t * 0.8 + i)))
            s.rotation_euler = (0.05 * math.sin(t + i), 0.06 * math.cos(t * 0.7 + i), t * 0.9 + i)
            s.scale = (1.5, 1.5, 1.5) if i == 5 else (1, 1, 1)
        for o in [o for o in bpy.data.objects if o.get("kind")]:
            bpy.data.objects.remove(o)
        wh = meta_spirit("whale", "whale", (0.5, 0.88, 1.0), t)
        wh.location = (rx(250) + 90 + 2.0 * t, 250 + 5 * t, 120)
        wh.rotation_euler.z = math.radians(-35)
        wh.scale = (11, 11, 11)
        bd = meta_spirit("phoenix", "phoenix", (1.0, 0.6, 0.25), t)
        bd.location = isle_c + Vector((-150 + 4 * t, -200, 90))
        bd.rotation_euler.z = math.radians(-100)
        bd.scale = (8, 8, 8)
        sc.render.filepath = str(Path(out) / f"aerial_{t:05.1f}.png")
        bpy.ops.render.render(write_still=True)


def build_robotcheck(t_list, out, pct, samples):
    """Close shot of one agent: robot, its spirit, fairies, the city behind."""
    global KNOLL
    sc = setup(pct, samples)
    gx, gy = rx(380) - 260, 380.0
    KNOLL = (gx, gy, 120.0, 6.0)
    tree_coll, tm, isle_c = base_world(sc, 22000, near=(gx, gy, 45))
    grid("patch", gx - 40, gx + 40, gy - 30, gy + 50, 160, 160, tm)
    fl_coll = src_coll("flowers")
    for i, c in enumerate([(1.0, 0.85, 0.2), (1.0, 0.45, 0.6), (0.75, 0.6, 1.0), (1.0, 1.0, 1.0)]):
        bm = bmesh.new()
        for k in range(6):
            a = k / 6 * 6.283
            bmesh.ops.create_uvsphere(bm, u_segments=8, v_segments=6, radius=0.025,
                                      matrix=Matrix.Translation((math.cos(a) * 0.03, math.sin(a) * 0.03, 0.22)))
        bmesh.ops.create_cone(bm, cap_ends=False, segments=4, radius1=0.006, radius2=0.004, depth=0.22, matrix=Matrix.Translation((0, 0, 0.11)))
        bm_obj(f"flower{i}", bm, pbr(f"petal{i}", c, 0.5), coll=fl_coll)
    bm = bmesh.new()
    rr = random.Random(9)
    for k in range(22):
        a = rr.uniform(0, 6.283)
        h = rr.uniform(0.12, 0.3)
        bmesh.ops.create_cone(bm, cap_ends=False, segments=3, radius1=0.012, radius2=0.0, depth=h,
                              matrix=Matrix.Translation((math.cos(a) * 0.05, math.sin(a) * 0.05, h / 2)) @ Matrix.Rotation(0.35, 4, Vector((-math.sin(a), math.cos(a), 0))))
    bm_obj("tuft", bm, bpy.data.materials["leaf3"], coll=fl_coll)
    fp, fi, fs, fr = [], [], [], []
    for _ in range(90000):
        x, y = rr.uniform(gx - 30, gx + 30), rr.uniform(gy - 25, gy + 40)
        fp.append((x, y, H(x, y)))
        fi.append(4 if rr.random() < 0.93 else rr.randrange(4))
        fs.append(rr.uniform(0.7, 1.4))
        fr.append(rr.uniform(0, 6.3))
    instancer("meadow", fp, fl_coll, fi, fs, fr)
    rb = robot("max", (0.15, 0.8, 1.0))
    eye = Vector((gx, gy - 4.2, H(gx, gy) + 1.1))
    pos = Vector((gx + 0.3, gy, H(gx, gy) + 0.02))
    cam = cam_obj(eye, pos + Vector((0.7, 0, 0.75)), lens=35)
    fairies = [fairy(f"fairy{i}", c) for i, c in enumerate([(1.0, 0.6, 0.9), (0.5, 0.9, 1.0), (1.0, 0.9, 0.4)])]
    for t in t_list:
        rb["root"].location = pos
        rb["root"].rotation_euler.z = math.radians(12)
        pose_robot(rb, t, walk=0.0, wave=1.0, seed=0.4)
        for i, fy in enumerate(fairies):
            p = pos + Vector((-1.0 + i * 1.3, 1.0 + 0.5 * i, 1.4 + 0.3 * math.sin(t * 1.4 + i))) + Vector((0.3 * math.sin(t + i), 0.2 * math.cos(t * 0.8 + i), 0))
            pose_fairy(fy, t, p, i)
            fy["root"].scale = (0.6, 0.6, 0.6)
        for o in [o for o in bpy.data.objects if o.get("kind")]:
            bpy.data.objects.remove(o)
        wh = meta_spirit("whale", "whale", (0.45, 0.88, 1.0), t)
        wh.location = pos + Vector((1.8, 3.2, 2.3))
        wh.rotation_euler.z = math.radians(-70)
        wh.scale = (0.75, 0.75, 0.75)
        sc.render.filepath = str(Path(out) / f"robot_{t:05.1f}.png")
        bpy.ops.render.render(write_still=True)


if __name__ == "__main__":
    argv = sys.argv[sys.argv.index("--") + 1:]
    pct = 50
    if "--pct" in argv:
        i = argv.index("--pct")
        pct = int(argv[i + 1])
        argv = argv[:i] + argv[i + 2:]
    samples = 32 if pct <= 50 else 64
    shot, out = argv[0], argv[1]
    ts = [float(x) for x in argv[2:]] or [0.0]
    Path(out).mkdir(parents=True, exist_ok=True)
    {"establish": build_establish, "aerial": build_aerial, "robot": build_robotcheck}[shot](ts, out, pct, samples)
