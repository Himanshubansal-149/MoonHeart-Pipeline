# Moonlit look for town3d (exec'd with town3d's namespace when --look moon).
# Deep blue-violet sky with twinkling stars, a big glowing moon, cool moonlight from the moon's side,
# soft blue ambient so colours stay readable, light blue haze. Windows, lamps, lanterns and holograms keep glowing.

MOON_DIR = Vector((-0.485, 0.84, 0.25)).normalized()     # up and to the left, behind the town

w = bpy.data.worlds.new("moon_sky")
w.use_nodes = True
nt = w.node_tree
for n_ in list(nt.nodes):
    nt.nodes.remove(n_)
out_w = nt.nodes.new("ShaderNodeOutputWorld")
tc = nt.nodes.new("ShaderNodeTexCoord")
sep = nt.nodes.new("ShaderNodeSeparateXYZ")
nt.links.new(tc.outputs["Generated"], sep.inputs[0])
# sky gradient: horizon violet-teal glow -> deep indigo at the top
grad = nt.nodes.new("ShaderNodeMapRange")
grad.inputs[1].default_value, grad.inputs[2].default_value = -0.05, 0.75
nt.links.new(sep.outputs[2], grad.inputs[0])
ramp = nt.nodes.new("ShaderNodeValToRGB")
cr = ramp.color_ramp
cr.elements[0].position, cr.elements[0].color = 0.0, (0.3, 0.2, 0.5, 1)
cr.elements[1].position, cr.elements[1].color = 1.0, (0.006, 0.012, 0.06, 1)
e = cr.elements.new(0.22)
e.color = (0.05, 0.08, 0.26, 1)
e = cr.elements.new(0.08)
e.color = (0.22, 0.16, 0.45, 1)
nt.links.new(grad.outputs[0], ramp.inputs[0])
# stars: tiny bright voronoi points, more of them higher up
vor = nt.nodes.new("ShaderNodeTexVoronoi")
vor.feature = "F1"
vor.inputs["Scale"].default_value = 160.0
nt.links.new(tc.outputs["Generated"], vor.inputs["Vector"])
st = nt.nodes.new("ShaderNodeMapRange")
st.inputs[1].default_value, st.inputs[2].default_value = 0.075, 0.0
nt.links.new(vor.outputs["Distance"], st.inputs[0])
pw = nt.nodes.new("ShaderNodeMath")
pw.operation = "POWER"
pw.inputs[1].default_value = 6.0
nt.links.new(st.outputs[0], pw.inputs[0])
rnd = nt.nodes.new("ShaderNodeMath")                     # only some cells get a star
rnd.operation = "GREATER_THAN"
rnd.inputs[1].default_value = 0.45
sepc = nt.nodes.new("ShaderNodeSeparateColor")
nt.links.new(vor.outputs["Color"], sepc.inputs[0])
nt.links.new(sepc.outputs[0], rnd.inputs[0])
hm_ = nt.nodes.new("ShaderNodeMapRange")
hm_.inputs[1].default_value, hm_.inputs[2].default_value = 0.03, 0.2
nt.links.new(sep.outputs[2], hm_.inputs[0])
s1 = nt.nodes.new("ShaderNodeMath")
s1.operation = "MULTIPLY"
nt.links.new(pw.outputs[0], s1.inputs[0])
nt.links.new(rnd.outputs[0], s1.inputs[1])
s2 = nt.nodes.new("ShaderNodeMath")
s2.operation = "MULTIPLY"
nt.links.new(s1.outputs[0], s2.inputs[0])
nt.links.new(hm_.outputs[0], s2.inputs[1])
s3 = nt.nodes.new("ShaderNodeMath")
s3.operation = "MULTIPLY"
s3.inputs[1].default_value = 14.0
nt.links.new(s2.outputs[0], s3.inputs[0])
addc = nt.nodes.new("ShaderNodeMix")
addc.data_type = "RGBA"
addc.blend_type = "ADD"
addc.inputs["Factor"].default_value = 1.0
nt.links.new(ramp.outputs[0], addc.inputs["A"])
nt.links.new(s3.outputs[0], addc.inputs["B"])
# soft glow around the moon in the sky
dot = nt.nodes.new("ShaderNodeVectorMath")
dot.operation = "DOT_PRODUCT"
dot.inputs[1].default_value = MOON_DIR
nt.links.new(tc.outputs["Generated"], dot.inputs[0])
halo = nt.nodes.new("ShaderNodeMapRange")
halo.inputs[1].default_value, halo.inputs[2].default_value = 0.93, 1.0
halo.inputs[3].default_value, halo.inputs[4].default_value = 0.0, 0.9
nt.links.new(dot.outputs["Value"], halo.inputs[0])
hp = nt.nodes.new("ShaderNodeMath")
hp.operation = "POWER"
hp.inputs[1].default_value = 2.2
nt.links.new(halo.outputs[0], hp.inputs[0])
addh = nt.nodes.new("ShaderNodeMix")
addh.data_type = "RGBA"
addh.blend_type = "ADD"
nt.links.new(hp.outputs[0], addh.inputs["Factor"])
nt.links.new(addc.outputs[2], addh.inputs["A"])
addh.inputs["B"].default_value = (0.55, 0.65, 1.0, 1)
cam_bg = nt.nodes.new("ShaderNodeBackground")
cam_bg.inputs[1].default_value = 1.0
nt.links.new(addh.outputs[2], cam_bg.inputs[0])
# lighting seen by the scene: soft blue-violet ambient (brighter than the dark sky, keeps colours readable)
amb = nt.nodes.new("ShaderNodeBackground")
amb.inputs[0].default_value = (0.36, 0.42, 0.78, 1)
amb.inputs[1].default_value = 0.45
lp = nt.nodes.new("ShaderNodeLightPath")
ms_ = nt.nodes.new("ShaderNodeMixShader")
nt.links.new(lp.outputs["Is Camera Ray"], ms_.inputs[0])
nt.links.new(amb.outputs[0], ms_.inputs[1])
nt.links.new(cam_bg.outputs[0], ms_.inputs[2])
nt.links.new(ms_.outputs[0], out_w.inputs["Surface"])
sc.world = w

# moonlight: cool, gentle, from the moon's direction
sun.data.energy = 3.0
sun.data.color = (0.72, 0.8, 1.0)
sun.data.angle = math.radians(2.0)
sun.rotation_euler = (-MOON_DIR).to_track_quat("-Z", "Y").to_euler()

# the moon itself: big glowing disc with craters far away, plus a soft corona
moon_m = bpy.data.materials.new("moon")
moon_m.use_nodes = True
mt = moon_m.node_tree
for n_ in list(mt.nodes):
    mt.nodes.remove(n_)
mo = mt.nodes.new("ShaderNodeOutputMaterial")
em = mt.nodes.new("ShaderNodeEmission")
nz = mt.nodes.new("ShaderNodeTexNoise")
nz.inputs["Scale"].default_value = 3.0
nz.inputs["Detail"].default_value = 6.0
mr = mt.nodes.new("ShaderNodeMapRange")
mr.inputs[3].default_value, mr.inputs[4].default_value = 0.72, 1.0
mt.links.new(nz.outputs["Fac"], mr.inputs[0])
mc = mt.nodes.new("ShaderNodeMix")
mc.data_type = "RGBA"
mc.inputs["A"].default_value = (0.75, 0.8, 0.95, 1)
mc.inputs["B"].default_value = (1.0, 0.98, 0.9, 1)
mt.links.new(mr.outputs[0], mc.inputs["Factor"])
mt.links.new(mc.outputs[2], em.inputs["Color"])
em.inputs["Strength"].default_value = 9.0
mt.links.new(em.outputs[0], mo.inputs[0])
bpy.ops.mesh.primitive_uv_sphere_add(segments=48, ring_count=24, radius=90.0, location=tuple(MOON_DIR * 2400))
moon = bpy.context.active_object
moon.name = "moon"
moon.data.materials.append(moon_m)
for f_ in moon.data.polygons:
    f_.use_smooth = True

# haze: light blue moon mist, thin
haze_m = bpy.data.objects["haze"].active_material
for n_ in haze_m.node_tree.nodes:
    if n_.type == "PRINCIPLED_VOLUME":
        n_.inputs["Color"].default_value = (0.35, 0.45, 1.0, 1)
        n_.inputs["Density"].default_value = W.HAZE_DENS * 0.25

# brighter town lights so the night glows
for m_ in bpy.data.materials:
    if not m_.use_nodes:
        continue
    for n_ in m_.node_tree.nodes:
        if n_.type == "EMISSION" and m_.name.startswith(("lamp", "glow", "flame", "torch")):
            n_.inputs["Strength"].default_value *= 1.6
        if n_.type == "BSDF_PRINCIPLED" and m_.name.startswith("window"):
            n_.inputs["Emission Strength"].default_value *= 1.8
for o_ in bpy.data.objects:
    if o_.type == "LIGHT" and o_.data.type == "POINT":
        o_.data.energy *= 1.5
