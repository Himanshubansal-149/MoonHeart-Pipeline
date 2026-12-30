"""Shared Blender building blocks for MoonHeart animations (taken unchanged from sun_galaxy.py, the approved Short).

Import from a scene script run by Blender:
    sys.path.insert(0, str(Path(__file__).parent)); from blib import *
"""
import math
import random
from pathlib import Path

import bmesh
import bpy
from mathutils import Matrix, Vector

TEX = Path("D:/ytp-media/tools/textures")
FPS, W, H = 30, 1080, 1920


def reset():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    sc.render.engine = "BLENDER_EEVEE"
    sc.render.resolution_x, sc.render.resolution_y, sc.render.resolution_percentage = W, H, 100
    sc.render.fps = FPS
    sc.render.image_settings.file_format = "PNG"
    sc.eevee.taa_render_samples = 32
    sc.view_settings.view_transform = "Standard"
    sc.view_settings.look = "Medium High Contrast"
    world = bpy.data.worlds.new("space")
    world.use_nodes = True
    world.node_tree.nodes["Background"].inputs[0].default_value = (0, 0, 0, 1)
    sc.world = world


def material(name, build):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    for n in list(nt.nodes):
        nt.nodes.remove(n)
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    nt.links.new(build(nt), out.inputs[0])
    return m


def emission(name, color, strength):
    def b(nt):
        e = nt.nodes.new("ShaderNodeEmission")
        e.inputs[0].default_value = (*color, 1)
        e.inputs[1].default_value = strength
        return e.outputs[0]
    return material(name, b)


def glass(name, color, strength, power=2.0, edge=True, base=0.0):
    """See-through glow. edge=True: brightest at the outline (a bubble seen side on); False: brightest face-on."""
    def b(nt):
        lw = nt.nodes.new("ShaderNodeLayerWeight")
        lw.inputs["Blend"].default_value = 0.3
        inv = nt.nodes.new("ShaderNodeMath")
        inv.operation = "ADD" if edge else "SUBTRACT"
        inv.inputs[0].default_value = 0.0 if edge else 1.0
        nt.links.new(lw.outputs["Facing"], inv.inputs[1])
        pw = nt.nodes.new("ShaderNodeMath")
        pw.operation = "POWER"
        pw.inputs[1].default_value = power
        nt.links.new(inv.outputs[0], pw.inputs[0])
        add = nt.nodes.new("ShaderNodeMath")
        add.operation = "ADD"
        add.use_clamp = True
        add.inputs[1].default_value = base
        nt.links.new(pw.outputs[0], add.inputs[0])
        e = nt.nodes.new("ShaderNodeEmission")
        e.inputs[0].default_value = (*color, 1)
        e.inputs[1].default_value = strength
        tr = nt.nodes.new("ShaderNodeBsdfTransparent")
        mix = nt.nodes.new("ShaderNodeMixShader")
        nt.links.new(add.outputs[0], mix.inputs[0])
        nt.links.new(tr.outputs[0], mix.inputs[1])
        nt.links.new(e.outputs[0], mix.inputs[2])
        return mix.outputs[0]
    return material(name, b)


def faded(name, color, strength, see_through=False):
    """Emission scaled by the per-vertex attribute 'fade' (trails, the black hole's ring)."""
    def b(nt):
        a = nt.nodes.new("ShaderNodeAttribute")
        a.attribute_name = "fade"
        m = nt.nodes.new("ShaderNodeMath")
        m.operation = "MULTIPLY"
        m.inputs[1].default_value = strength
        nt.links.new(a.outputs["Fac"], m.inputs[0])
        e = nt.nodes.new("ShaderNodeEmission")
        e.inputs[0].default_value = (*color, 1)
        nt.links.new(m.outputs[0], e.inputs[1])
        if not see_through:
            return e.outputs[0]
        tr = nt.nodes.new("ShaderNodeBsdfTransparent")
        mix = nt.nodes.new("ShaderNodeMixShader")
        nt.links.new(a.outputs["Fac"], mix.inputs[0])
        nt.links.new(tr.outputs[0], mix.inputs[1])
        nt.links.new(e.outputs[0], mix.inputs[2])
        return mix.outputs[0]
    return material(name, b)


def near_fade(name, color, strength, near, far):
    """Plain glow that fades out close to the camera (bubble grid lines when flying through)."""
    def b(nt):
        cd = nt.nodes.new("ShaderNodeCameraData")
        mr = nt.nodes.new("ShaderNodeMapRange")
        mr.inputs["From Min"].default_value, mr.inputs["From Max"].default_value = near, far
        nt.links.new(cd.outputs["View Distance"], mr.inputs["Value"])
        e = nt.nodes.new("ShaderNodeEmission")
        e.inputs[0].default_value = (*color, 1)
        e.inputs[1].default_value = strength
        tr = nt.nodes.new("ShaderNodeBsdfTransparent")
        mix = nt.nodes.new("ShaderNodeMixShader")
        nt.links.new(mr.outputs["Result"], mix.inputs[0])
        nt.links.new(tr.outputs[0], mix.inputs[1])
        nt.links.new(e.outputs[0], mix.inputs[2])
        return mix.outputs[0]
    return material(name, b)


def link(ob):
    bpy.context.collection.objects.link(ob)
    return ob


def sphere(name, radius, mat, seg=64):
    mesh = bpy.data.meshes.new(name)
    bm = bmesh.new()
    bm.loops.layers.uv.new("UVMap")         # without this layer Blender 5 writes no UVs and maps show one colour
    bmesh.ops.create_uvsphere(bm, u_segments=seg, v_segments=seg // 2, radius=radius, calc_uvs=True)
    bm.to_mesh(mesh)
    bm.free()
    for p in mesh.polygons:
        p.use_smooth = True
    ob = link(bpy.data.objects.new(name, mesh))
    ob.data.materials.append(mat)
    return ob


def points_object(name, coords, radii, mat, colors=None):
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata([tuple(c) for c in coords], [], [])
    mesh.attributes.new("rad", "FLOAT", "POINT").data.foreach_set("value", radii)
    if colors:
        mesh.attributes.new("col", "FLOAT_COLOR", "POINT").data.foreach_set(
            "color", [c for rgb in colors for c in (*rgb, 1.0)])
    ob = link(bpy.data.objects.new(name, mesh))
    ng = bpy.data.node_groups.new(name + "_pts", "GeometryNodeTree")
    ng.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    ng.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    gi, go = ng.nodes.new("NodeGroupInput"), ng.nodes.new("NodeGroupOutput")
    m2p = ng.nodes.new("GeometryNodeMeshToPoints")
    attr = ng.nodes.new("GeometryNodeInputNamedAttribute")
    attr.data_type = "FLOAT"
    attr.inputs["Name"].default_value = "rad"
    setm = ng.nodes.new("GeometryNodeSetMaterial")
    setm.inputs["Material"].default_value = mat
    ng.links.new(gi.outputs[0], m2p.inputs["Mesh"])
    ng.links.new(attr.outputs[0], m2p.inputs["Radius"])
    ng.links.new(m2p.outputs[0], setm.inputs["Geometry"])
    ng.links.new(setm.outputs[0], go.inputs[0])
    ob.modifiers.new("pts", "NODES").node_group = ng
    return ob


def look_at(cam, eye, target, up):
    f = (target - eye).normalized()
    r = f.cross(up)
    if r.length < 1e-6:
        r = f.cross(Vector((0, 0, 1)))
    r.normalize()
    u = r.cross(f)
    cam.matrix_world = Matrix(((r.x, u.x, -f.x, eye.x), (r.y, u.y, -f.y, eye.y),
                               (r.z, u.z, -f.z, eye.z), (0, 0, 0, 1)))


def ribbon(name, color, strength):
    ob = link(bpy.data.objects.new(name, bpy.data.meshes.new(name)))
    ob.data.materials.append(faded(name + "_m", color, strength))
    return ob


def set_ribbon(ob, pts, eye, px, fade_pow=1.3, fade_max=1.0):
    """A camera-facing strip whose width follows the distance, so it keeps ~px pixels on screen."""
    n = len(pts)
    k = px * 2 * math.tan(bpy.context.scene.camera.data.angle / 2) / H
    verts, faces, fade = [], [], []
    for i, p in enumerate(pts):
        d = pts[min(i + 1, n - 1)] - pts[max(i - 1, 0)]
        to_cam = eye - p
        side = d.cross(to_cam)
        if side.length < 1e-12:
            side = Vector((0, 0, 1))
        side = side.normalized() * (k * to_cam.length / 2)
        f = fade_max * (i / (n - 1)) ** fade_pow
        verts += [p - side, p + side]
        fade += [f, f]
        if i:
            j = 2 * i
            faces.append((j - 2, j - 1, j + 1, j))
    me = ob.data
    me.clear_geometry()
    me.from_pydata(verts, [], faces)
    me.attributes.new("fade", "FLOAT", "POINT").data.foreach_set("value", fade)


def planet_mat(name, image, color, bands):
    """Planet surface lit by the Sun: a day side and a night side, from a Sun direction set every frame
    (node 'sundir'). Real lights do not work at this tiny scale, so the shading is done in the material."""
    def b(nt):
        if image and (TEX / image).exists():
            tex = nt.nodes.new("ShaderNodeTexImage")
            tex.image = bpy.data.images.load(str(TEX / image))
            hs = nt.nodes.new("ShaderNodeHueSaturation")      # the Cassini Jupiter map is very pale
            hs.inputs["Saturation"].default_value = 2.2 if "jupiter" in name else 1.15
            nt.links.new(tex.outputs[0], hs.inputs["Color"])
            base = hs.outputs[0]
        elif bands:
            tc = nt.nodes.new("ShaderNodeTexCoord")
            wave = nt.nodes.new("ShaderNodeTexWave")
            wave.wave_type, wave.bands_direction = "BANDS", "Z"
            wave.inputs["Scale"].default_value = bands[2]
            wave.inputs["Distortion"].default_value = 2.0
            wave.inputs["Detail"].default_value = 3.0
            nt.links.new(tc.outputs["Object"], wave.inputs["Vector"])
            ramp = nt.nodes.new("ShaderNodeValToRGB")
            ramp.color_ramp.elements[0].color = (*bands[0], 1)
            ramp.color_ramp.elements[1].color = (*bands[1], 1)
            nt.links.new(wave.outputs["Fac"], ramp.inputs[0])
            base = ramp.outputs[0]
        else:
            rgb = nt.nodes.new("ShaderNodeRGB")
            rgb.outputs[0].default_value = (*color, 1)
            base = rgb.outputs[0]
        geo = nt.nodes.new("ShaderNodeNewGeometry")
        sd = nt.nodes.new("ShaderNodeCombineXYZ")
        sd.name = "sundir"
        dot = nt.nodes.new("ShaderNodeVectorMath")
        dot.operation = "DOT_PRODUCT"
        nt.links.new(geo.outputs["Normal"], dot.inputs[0])
        nt.links.new(sd.outputs[0], dot.inputs[1])
        light = nt.nodes.new("ShaderNodeMapRange")          # -0.15..1 -> 0.04..1.4: a soft terminator
        light.inputs["From Min"].default_value, light.inputs["From Max"].default_value = -0.15, 1.0
        light.inputs["To Min"].default_value, light.inputs["To Max"].default_value = 0.04, 1.4
        nt.links.new(dot.outputs["Value"], light.inputs["Value"])
        mul = nt.nodes.new("ShaderNodeMix")
        mul.data_type, mul.blend_type = "RGBA", "MULTIPLY"
        mul.inputs["Factor"].default_value = 1.0
        nt.links.new(base, mul.inputs[6])
        comb = nt.nodes.new("ShaderNodeCombineColor")
        for k in range(3):
            nt.links.new(light.outputs["Result"], comb.inputs[k])
        nt.links.new(comb.outputs[0], mul.inputs[7])
        e = nt.nodes.new("ShaderNodeEmission")
        nt.links.new(mul.outputs[2], e.inputs[0])
        return e.outputs[0]
    return material(name, b)


def sun_surface(nt):
    tc = nt.nodes.new("ShaderNodeTexCoord")
    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 6.0
    noise.inputs["Detail"].default_value = 8.0
    nt.links.new(tc.outputs["Object"], noise.inputs["Vector"])
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].color = (1.0, 0.45, 0.08, 1)
    ramp.color_ramp.elements[1].color = (1.0, 0.9, 0.55, 1)
    nt.links.new(noise.outputs["Fac"], ramp.inputs[0])
    e = nt.nodes.new("ShaderNodeEmission")
    e.inputs[1].default_value = 5.0
    nt.links.new(ramp.outputs[0], e.inputs[0])
    return e.outputs[0]


def saturn_ring(size):
    inner, outer, seg = size * 1.35, size * 2.3, 128
    verts, faces = [], []
    for i in range(seg):
        a = 2 * math.pi * i / seg
        verts += [(inner * math.cos(a), inner * math.sin(a), 0), (outer * math.cos(a), outer * math.sin(a), 0)]
        j, k = 2 * i, 2 * ((i + 1) % seg)
        faces.append((j, j + 1, k + 1, k))
    me = bpy.data.meshes.new("ring")
    me.from_pydata(verts, [], faces)
    ob = link(bpy.data.objects.new("ring", me))

    def b(nt):
        tc = nt.nodes.new("ShaderNodeTexCoord")
        wave = nt.nodes.new("ShaderNodeTexWave")
        wave.wave_type, wave.rings_direction = "RINGS", "SPHERICAL"
        wave.inputs["Scale"].default_value = 9.0
        nt.links.new(tc.outputs["Object"], wave.inputs["Vector"])
        bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
        bsdf.inputs["Base Color"].default_value = (0.9, 0.8, 0.6, 1)
        bsdf.inputs["Roughness"].default_value = 0.9
        nt.links.new(wave.outputs["Fac"], bsdf.inputs["Alpha"])
        return bsdf.outputs[0]
    ob.data.materials.append(material("ring_m", b))
    return ob


def glow_ring(name, inner, outer, color, strength):
    """A flat ring, brightest at its inner edge and fading outwards: the light round the black hole."""
    seg, steps = 128, 12
    verts, faces, fade = [], [], []
    for s in range(steps + 1):
        r = inner + (outer - inner) * (s / steps) ** 1.6
        for i in range(seg):
            a = 2 * math.pi * i / seg
            verts.append((r * math.cos(a), r * math.sin(a), 0))
            fade.append((1 - s / steps) ** 2.2)
    for s in range(steps):
        for i in range(seg):
            j, k = s * seg + i, s * seg + (i + 1) % seg
            faces.append((j, k, k + seg, j + seg))
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [], faces)
    me.attributes.new("fade", "FLOAT", "POINT").data.foreach_set("value", fade)
    ob = link(bpy.data.objects.new(name, me))
    ob.data.materials.append(faded(name + "_m", color, strength, see_through=True))
    return ob


def starfield(radius, n, strength):
    pts = [Vector((random.gauss(0, 1), random.gauss(0, 1), random.gauss(0, 1))).normalized() * radius
           for _ in range(n)]
    rads = [radius * 0.0007 * (0.5 + random.random() ** 8 * 2.5) for _ in range(n)]
    return points_object("stars", pts, rads, emission("star", (0.92, 0.94, 1.0), strength))
