"""Blender scenes for "This thing spins 716 times a second": Earth (night lights), Jupiter, a neutron star with
its beams, a pulsar with magnetic field loops. Frames 1-362 (0-12.05 s); the black hole and the quasar after
that are drawn by compose_spinners.py from our own black hole renderer (bh_trace.py).

Run with Blender:  blender -b --factory-startup --python blender/spinners.py -- <out_dir> [frames|a-b|all]
"""
import math
import os
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import bpy  # noqa: E402
from mathutils import Matrix, Vector  # noqa: E402

_here = Path(__file__).parent
_src = (_here / "spacetime.py").read_text(encoding="utf-8").rsplit("\nrender()", 1)[0]
_g = {"__file__": str(_here / "spacetime.py"), "__name__": "spacetime"}
exec(compile(_src, "spacetime.py", "exec"), _g)
for _k in ("FPS", "H", "TEX", "SSS", "emission", "link", "look_at", "planet_mat", "points_object", "reset",
           "sphere", "smooth", "sun_mat", "corona_card", "clouds_mat", "stars", "glass", "neon_pair", "set_pair"):
    globals()[_k] = _g[_k]

from blib import material  # noqa: E402
ARGS = sys.argv[sys.argv.index("--") + 1:]
OUT = Path(ARGS[0])
FRAMES = 559
if len(ARGS) < 2 or ARGS[1] == "all":
    ONLY, RANGE = None, False
elif "-" in ARGS[1]:
    _a, _b = map(int, ARGS[1].split("-"))
    ONLY, RANGE = list(range(_a, _b + 1)), True
else:
    ONLY, RANGE = [int(x) for x in ARGS[1].split(",")], False

EROT = float(os.environ.get("EROT", "5.0"))
SCENES = [("sun", 0.0, 3.0), ("earth", 3.0, 6.2), ("jupiter", 6.2, 9.4), ("wd", 9.4, 12.4), ("neutron", 12.4, 15.2),
          ("pulsar", 15.2, 18.65)]


def scene_at(t):
    for name, a, b in SCENES:
        if t < b:
            return name, t - a, b - a
    return SCENES[-1][0], t - SCENES[-1][1], SCENES[-1][2] - SCENES[-1][1]


def earth_mat():
    """Day map lit by the Sun, city lights on the night side ('sundir' node)."""
    def b(nt):
        n = nt.nodes
        day = n.new("ShaderNodeTexImage")
        day.image = bpy.data.images.load(str(TEX / SSS / "2k_earth_daymap.jpg"))
        night = n.new("ShaderNodeTexImage")
        night.image = bpy.data.images.load(str(TEX / SSS / "2k_earth_nightmap.jpg"))
        geo = n.new("ShaderNodeNewGeometry")
        sd = n.new("ShaderNodeCombineXYZ")
        sd.name = "sundir"
        dot = n.new("ShaderNodeVectorMath")
        dot.operation = "DOT_PRODUCT"
        nt.links.new(geo.outputs["Normal"], dot.inputs[0])
        nt.links.new(sd.outputs[0], dot.inputs[1])
        lt = n.new("ShaderNodeMapRange")
        lt.inputs["From Min"].default_value, lt.inputs["From Max"].default_value = -0.05, 0.45
        nt.links.new(dot.outputs["Value"], lt.inputs["Value"])
        dl = n.new("ShaderNodeMix")
        dl.data_type, dl.blend_type = "RGBA", "MULTIPLY"
        dl.inputs["Factor"].default_value = 1.0
        nt.links.new(day.outputs[0], dl.inputs[6])
        c = n.new("ShaderNodeCombineColor")
        for k in range(3):
            nt.links.new(lt.outputs["Result"], c.inputs[k])
        nt.links.new(c.outputs[0], dl.inputs[7])
        warm = n.new("ShaderNodeMix")                       # city lights: warm orange, only in the dark
        warm.data_type, warm.blend_type = "RGBA", "MULTIPLY"
        warm.inputs["Factor"].default_value = 1.0
        nt.links.new(night.outputs[0], warm.inputs[6])
        warm.inputs[7].default_value = (1.0, 0.62, 0.25, 1)
        inv = n.new("ShaderNodeMath")
        inv.operation = "SUBTRACT"
        inv.inputs[0].default_value = 1.0
        nt.links.new(lt.outputs["Result"], inv.inputs[1])
        k3 = n.new("ShaderNodeMath")
        k3.operation = "MULTIPLY"
        k3.inputs[1].default_value = 13.0
        nt.links.new(inv.outputs[0], k3.inputs[0])
        nl = n.new("ShaderNodeMix")
        nl.data_type, nl.blend_type = "RGBA", "MULTIPLY"
        nl.inputs["Factor"].default_value = 1.0
        nt.links.new(warm.outputs[2], nl.inputs[6])
        c2 = n.new("ShaderNodeCombineColor")
        for k in range(3):
            nt.links.new(k3.outputs[0], c2.inputs[k])
        nt.links.new(c2.outputs[0], nl.inputs[7])
        dark = n.new("ShaderNodeMix")                       # a little deep-blue on the night side
        dark.data_type, dark.blend_type = "RGBA", "ADD"
        dark.inputs["Factor"].default_value = 1.0
        nt.links.new(dl.outputs[2], dark.inputs[6])
        nt.links.new(nl.outputs[2], dark.inputs[7])
        bl = n.new("ShaderNodeMix")
        bl.data_type, bl.blend_type = "RGBA", "ADD"
        bl.inputs["Factor"].default_value = 1.0
        nt.links.new(dark.outputs[2], bl.inputs[6])
        bl.inputs[7].default_value = (0.002, 0.005, 0.014, 1)
        e = n.new("ShaderNodeEmission")
        e.inputs[1].default_value = 1.25
        nt.links.new(bl.outputs[2], e.inputs[0])
        return e.outputs[0]
    return material("earth_night_m", b)


def surface_mat(name, c1, c2, strength, scale):
    """A glowing star surface: two colours mixed by noise, brighter at the centre of the disk."""
    def b(nt):
        n = nt.nodes
        tc = n.new("ShaderNodeTexCoord")
        no = n.new("ShaderNodeTexNoise")
        no.inputs["Scale"].default_value = scale
        no.inputs["Detail"].default_value = 6.0
        nt.links.new(tc.outputs["Object"], no.inputs["Vector"])
        mx = n.new("ShaderNodeMix")
        mx.data_type = "RGBA"
        nt.links.new(no.outputs["Fac"], mx.inputs[0])
        mx.inputs[6].default_value = (*c1, 1)
        mx.inputs[7].default_value = (*c2, 1)
        e = n.new("ShaderNodeEmission")
        e.inputs[1].default_value = strength
        nt.links.new(mx.outputs[2], e.inputs[0])
        return e.outputs[0]
    return material(name, b)


def world_haze():
    """Background: black, or a soft coloured haze (node 'haze' = colour, 'amt' = amount)."""
    w = bpy.context.scene.world
    nt = w.node_tree
    for x in list(nt.nodes):
        nt.nodes.remove(x)
    out = nt.nodes.new("ShaderNodeOutputWorld")
    tc = nt.nodes.new("ShaderNodeTexCoord")
    no = nt.nodes.new("ShaderNodeTexNoise")
    no.inputs["Scale"].default_value = 1.6
    no.inputs["Detail"].default_value = 6.0
    no.inputs["Roughness"].default_value = 0.62
    nt.links.new(tc.outputs["Generated"], no.inputs["Vector"])
    mr = nt.nodes.new("ShaderNodeMapRange")
    mr.inputs["From Min"].default_value, mr.inputs["From Max"].default_value = 0.35, 0.8
    nt.links.new(no.outputs["Fac"], mr.inputs["Value"])
    amt = nt.nodes.new("ShaderNodeValue")
    amt.name = "amt"
    mul = nt.nodes.new("ShaderNodeMath")
    mul.operation = "MULTIPLY"
    nt.links.new(mr.outputs["Result"], mul.inputs[0])
    nt.links.new(amt.outputs[0], mul.inputs[1])
    col = nt.nodes.new("ShaderNodeRGB")
    col.name = "haze"
    mx = nt.nodes.new("ShaderNodeMix")
    mx.data_type = "RGBA"
    nt.links.new(mul.outputs[0], mx.inputs[0])
    mx.inputs[6].default_value = (0, 0, 0, 1)
    nt.links.new(col.outputs[0], mx.inputs[7])
    bg = nt.nodes.new("ShaderNodeBackground")
    nt.links.new(mx.outputs[2], bg.inputs[0])
    nt.links.new(bg.outputs[0], out.inputs[0])
    return amt.outputs[0], col.outputs[0]


def beam(name, length, r0, r1, color, strength):
    """A soft cone of light from the origin along +Z (see-through, brightest on its axis)."""
    me = bpy.data.meshes.new(name)
    import bmesh
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=False, segments=48, radius1=r0, radius2=r1, depth=length)
    bmesh.ops.translate(bm, verts=bm.verts, vec=(0, 0, length / 2))
    bm.to_mesh(me)
    bm.free()
    for p in me.polygons:
        p.use_smooth = True
    ob = link(bpy.data.objects.new(name, me))
    m = glass(name + "_m", color, strength, power=3.0, edge=False)
    m.surface_render_method = "BLENDED"
    ob.data.materials.append(m)
    return ob


def ring_mat():
    def b(nt):
        n = nt.nodes
        tc = n.new("ShaderNodeTexCoord")
        ln = n.new("ShaderNodeVectorMath")
        ln.operation = "LENGTH"
        nt.links.new(tc.outputs["Object"], ln.inputs[0])
        mr = n.new("ShaderNodeMapRange")
        mr.interpolation_type = "SMOOTHSTEP"
        mr.inputs["From Min"].default_value, mr.inputs["From Max"].default_value = 1.6, 2.6
        nt.links.new(ln.outputs["Value"], mr.inputs["Value"])
        mo = n.new("ShaderNodeMapRange")
        mo.interpolation_type = "SMOOTHSTEP"
        mo.inputs["From Min"].default_value, mo.inputs["From Max"].default_value = 4.2, 2.8
        nt.links.new(ln.outputs["Value"], mo.inputs["Value"])
        no = n.new("ShaderNodeTexNoise")
        no.inputs["Scale"].default_value = 3.0
        nt.links.new(tc.outputs["Object"], no.inputs["Vector"])
        m1 = n.new("ShaderNodeMath")
        m1.operation = "MULTIPLY"
        nt.links.new(mr.outputs["Result"], m1.inputs[0])
        nt.links.new(mo.outputs["Result"], m1.inputs[1])
        m2 = n.new("ShaderNodeMath")
        m2.operation = "MULTIPLY"
        nt.links.new(m1.outputs[0], m2.inputs[0])
        nt.links.new(no.outputs["Fac"], m2.inputs[1])
        m3 = n.new("ShaderNodeMath")
        m3.operation = "MULTIPLY"
        m3.inputs[1].default_value = 0.55
        nt.links.new(m2.outputs[0], m3.inputs[0])
        e = n.new("ShaderNodeEmission")
        e.inputs[0].default_value = (0.75, 0.55, 1.0, 1)
        nt.links.new(m3.outputs[0], e.inputs[1])
        tr = n.new("ShaderNodeBsdfTransparent")
        add = n.new("ShaderNodeAddShader")
        nt.links.new(e.outputs[0], add.inputs[0])
        nt.links.new(tr.outputs[0], add.inputs[1])
        return add.outputs[0]
    m = material("wd_ring_m", b)
    m.surface_render_method = "BLENDED"
    return m


def build():
    reset()
    sc = bpy.context.scene
    sc.eevee.taa_render_samples = 32
    sc.view_settings.look = "Medium High Contrast"
    amt, haze = world_haze()
    st = stars(2600, 3000, (0.9, 0.92, 1.0), 2.6, 11, big=3.5)
    groups = {k: [] for k, _, _ in SCENES}
    # Earth
    earth = sphere("earth", 1.0, earth_mat(), seg=192)
    cl = sphere("clouds", 1.006, clouds_mat(), seg=192)
    atm = sphere("atm", 1.03, glass("atm_m", (0.25, 0.55, 1.0), 2.2, power=4.0, edge=True), seg=128)
    atm.data.materials[0].surface_render_method = "BLENDED"
    groups["earth"] += [earth, cl, atm]
    # the Sun
    sun = sphere("sun", 1.0, sun_mat(), seg=192)
    s_halo, s_halom = corona_card("s_halo", 3.0 * 1.0 / 1.3, False)
    s_fl, s_flm = corona_card("s_flames", 2.0 * 1.0 / 1.3, True)
    groups["sun"] += [sun, s_halo, s_fl]
    # white dwarf: small, white-hot, a soft glow and a faint ring of gas
    wd = sphere("wd", 1.0, surface_mat("wd_m", (0.45, 0.58, 0.95), (0.92, 0.95, 1.0), 0.62, 12.0), seg=128)
    wd_halo = sphere("wd_halo", 1.35, glass("wd_halo_m", (0.75, 0.8, 1.0), 0.18, power=4.0, edge=True), seg=96)
    wd_halo.data.materials[0].surface_render_method = "BLENDED"
    import bmesh
    rme = bpy.data.meshes.new("wd_ring")
    bm = bmesh.new()
    bmesh.ops.create_circle(bm, cap_ends=True, segments=128, radius=4.2)
    bm.to_mesh(rme)
    bm.free()
    wd_ring = link(bpy.data.objects.new("wd_ring", rme))
    wd_ring.data.materials.append(ring_mat())
    groups["wd"] += [wd, wd_halo, wd_ring]
    # Jupiter
    jup = sphere("jupiter", 1.0, planet_mat("jup_m", "jupiter.jpg", (0.8, 0.7, 0.6), None), seg=192)
    groups["jupiter"] += [jup]
    # neutron star: blue, two thin beams
    ns = sphere("ns", 1.0, surface_mat("ns_m", (0.12, 0.3, 0.75), (0.45, 0.65, 0.95), 0.75, 7.0), seg=128)
    ns_halo = sphere("ns_halo", 1.25, glass("ns_halo_m", (0.3, 0.55, 1.0), 0.3, power=3.0, edge=True), seg=96)
    ns_halo.data.materials[0].surface_render_method = "BLENDED"
    nb = [beam(f"nsb{k}", 40, 0.08, 1.8, (0.45, 0.65, 1.0), 0.22) for k in range(2)]
    nbc = [beam(f"nsbc{k}", 40, 0.02, 0.12, (0.85, 0.92, 1.0), 0.9) for k in range(2)]
    groups["neutron"] += [ns, ns_halo] + nb + nbc
    # pulsar: hot white star, magnetic field loops, wide pink beams
    ps = sphere("ps", 0.8, surface_mat("ps_m", (0.85, 0.55, 0.4), (1.0, 0.85, 0.72), 0.85, 9.0), seg=128)
    ps_halo = sphere("ps_halo", 1.0, glass("ps_halo_m", (1.0, 0.75, 0.6), 0.5, power=3.0, edge=True), seg=96)
    ps_halo.data.materials[0].surface_render_method = "BLENDED"
    pb = [beam(f"psb{k}", 45, 0.3, 4.5, (1.0, 0.2, 0.85), 0.45) for k in range(2)]
    pbc = [beam(f"psbc{k}", 45, 0.05, 0.6, (1.0, 0.6, 1.0), 0.9) for k in range(2)]
    loops = neon_pair("loops", (0.55, 0.78, 1.0), (0.12, 0.3, 1.0), 0.7)
    groups["pulsar"] += [ps, ps_halo] + pb + pbc + loops
    rnd = random.Random(4)
    dust = points_object("dust", [Vector((rnd.uniform(-6, 6), rnd.uniform(-6, 6), rnd.uniform(-8, 8))) for _ in range(500)],
                         [rnd.uniform(0.008, 0.03) for _ in range(500)], emission("dust_m", (0.75, 0.85, 1.0), 3.0))
    groups["neutron"].append(dust)
    cam = link(bpy.data.objects.new("cam", bpy.data.cameras.new("cam")))
    cam.data.clip_start, cam.data.clip_end = 0.01, 20000
    sc.camera = cam
    field = []                                              # dipole field lines r = L sin^2(theta), magnetic frame
    for L in (1.8, 2.8, 4.2, 6.5):
        th0 = math.asin(math.sqrt(0.8 / L))
        for k in range(6):
            ph = 2 * math.pi * k / 6 + L
            pts = []
            for i in range(140):
                th = th0 + (math.pi - 2 * th0) * i / 139
                r = L * math.sin(th) ** 2
                pts.append(Vector((r * math.sin(th) * math.cos(ph), r * math.sin(th) * math.sin(ph), r * math.cos(th))))
            field.append((L, pts))

    def show(name):
        for k, obs in groups.items():
            for ob in obs:
                ob.hide_render = k != name

    def axis_frame(tilt, spin):
        """Magnetic axis: tilted from the spin axis (z), turning with the star."""
        return Matrix.Rotation(spin, 4, "Z") @ Matrix.Rotation(tilt, 4, "X")

    def at(f):
        t = f / FPS
        sc.frame_set(f + 1)
        name, u, dur = scene_at(t)
        show(name)
        if name == "sun":
            dist = 7.4 - 1.0 * u / dur
            eye, tgt, lens = Vector((0, -dist, 0.3)), Vector((0, 0, 0.1)), 40.0
            sun.rotation_euler = (math.radians(7), 0, u * 0.12)
            to_cam = (eye - sun.location).normalized()
            for card, m, gain in ((s_halo, s_halom, 0.22), (s_fl, s_flm, 1.6)):
                card.location = sun.location - to_cam * 0.02
                card.scale = (0.55, 0.55, 0.55)
                card.rotation_quaternion = to_cam.to_track_quat("Z", "Y")
                m.node_tree.nodes["time"].outputs[0].default_value = u * 0.18
                m.node_tree.nodes["gain"].inputs[1].default_value = gain
            sun.data.materials[0].node_tree.nodes["time"].outputs[0].default_value = u * 0.08
            amt.default_value = 0.0
        elif name == "wd":
            dist = 9.0 - 1.6 * smooth(0, dur, u)
            eye, tgt, lens = Vector((0, -dist, 1.6)), Vector((0, 0, 0.2)), 40.0
            wd.rotation_euler = (math.radians(15), 0, u * 2 * math.pi / 2.5)
            wd_ring.rotation_euler = (math.radians(13), math.radians(-14), u * 0.6)
            wd_ring.scale = (0.62, 0.62, 0.62)
            amt.default_value = 0.45
            haze.default_value = (0.14, 0.05, 0.22, 1)
        elif name == "earth":
            zoom = 1 - (1 - smooth(0.0, 0.45, u)) ** 2
            dist = 7.0 - 4.55 * zoom + 0.0 * u
            eye = Vector((0.15, -dist, 0.35))
            tgt = Vector((0.42 - 0.1 * u / dur, 0, 0.05))
            lens = 38.0
            sdir = Vector((0.95, 0.55, 0.3)).normalized()
            earth.rotation_euler = (math.radians(90 - 23), 0, EROT + u * 0.16)
            cl.rotation_euler = (math.radians(90 - 23), 0, EROT + u * 0.19)
            for ob in (earth, cl):
                sd = ob.data.materials[0].node_tree.nodes["sundir"]
                for k, v in enumerate(sdir):
                    sd.inputs[k].default_value = v
            amt.default_value = 0.0
        elif name == "jupiter":
            dist = 6.6 - 0.8 * u / dur
            eye, tgt, lens = Vector((0, -dist, 0.4)), Vector((0, 0, 0.35)), 40.0
            jup.rotation_euler = (math.radians(3), 0, u * 1.1)
            sd = jup.data.materials[0].node_tree.nodes["sundir"]
            for k, v in enumerate(Vector((-1.0, -0.45, 0.3)).normalized()):
                sd.inputs[k].default_value = v
            amt.default_value = 0.0
        elif name == "neutron":
            dist = 8.5 - 1.2 * u / dur
            eye, tgt, lens = Vector((0, -dist, 0.6)), Vector((0, 0, 0.2)), 40.0
            M = axis_frame(math.radians(28), u * 2 * math.pi * 0.9) @ Matrix.Rotation(math.radians(-20), 4, "Y")
            for k, (b1, b2) in enumerate(zip(nb, nbc)):
                R = M @ (Matrix.Rotation(math.pi, 4, "X") if k else Matrix())
                for ob in (b1, b2):
                    ob.matrix_world = R
            ns.rotation_euler = (0, 0, u * 6)
            dust.location = Vector((0, 0.4 * u, 0))
            amt.default_value = 1.0
            haze.default_value = (0.03, 0.09, 0.26, 1)
        else:  # pulsar
            dist = 9.5 - 2.0 * smooth(0, dur, u)
            eye, tgt, lens = Vector((0.4, -dist, 1.2)), Vector((0, 0, 0.1)), 42.0
            M = axis_frame(math.radians(65), u * 2 * math.pi * 0.55)
            for k, (b1, b2) in enumerate(zip(pb, pbc)):
                R = M @ Matrix.Rotation(math.radians(90), 4, "Y") @ (Matrix.Rotation(math.pi, 4, "X") if k else Matrix())
                for ob in (b1, b2):
                    ob.matrix_world = R
            ps.rotation_euler = (0, 0, u * 5)
            lines = []
            Mb = M @ Matrix.Rotation(math.radians(90), 4, "Y")
            for L, pts in field:
                wp = [Mb @ p for p in pts]
                fades = [0.35 + 0.65 * (1 - min(1.0, (L - 1.7) / 7)) for _ in wp]
                lines.append((wp, fades))
            set_pair(loops, lines, eye, 1.7)
            amt.default_value = 0.0
        look_at(cam, eye, tgt, Vector((0, 0, 1)))
        cam.data.angle = math.radians(lens)
        st.location = eye

    return at


def render():
    at = build()
    sc = bpy.context.scene
    if os.environ.get("PREVIEW"):
        sc.render.resolution_percentage, sc.eevee.taa_render_samples = 35, 8
    OUT.mkdir(parents=True, exist_ok=True)
    for f in (ONLY or range(1, FRAMES + 1)):
        out = OUT / f"f{f:04d}.png"
        if (ONLY and not RANGE) or not out.exists():
            at(f - 1)
            bpy.context.view_layer.update()
            sc.render.filepath = str(out)
            bpy.ops.render.render(write_still=True)
        print(f"rendered {f}/{FRAMES}", flush=True)


render()
