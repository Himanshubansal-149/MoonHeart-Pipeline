# Workplace scenes 8-22. Exec'd inside town3d.py (shares its namespace) when --shot starts with "w".
# Each workplace = the agent's town spot + its work props and holograms, framed from the scene-7 camera.

Z = Vector((0, 0, 1))


def basis(k):
    eye, tgt = SHOTS[k][0], SHOTS[k][1]
    f = (tgt - eye).normalized()
    r = f.cross(Z).normalized()
    return eye, tgt, f, r


def holo(name, img, pos, h, eye, strength=2.4):
    path = ASSET + img
    sz = bpy.data.images.load(path, check_existing=True).size
    w = h * sz[0] / sz[1]
    o = plane_img(name, img, Tm(pos) @ Rz(face_yaw(pos, eye)), w, h, strength, alpha=True, lit=False)
    return o


def card(name, img, pos, h, eye, strength=0.5):
    sz = bpy.data.images.load(ASSET + img, check_existing=True).size
    return plane_img(name, img, Tm(pos) @ Rz(face_yaw(pos, eye)), h * sz[0] / sz[1], h, strength, alpha=True, lit=True)


def glow_ball(name, c, r, col, es):
    m = W.emit_mat(name + "_m", col, es)
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=20, v_segments=12, radius=r)
    o = W.bm_obj(name, bm, m)
    o.location = c
    for f in o.data.polygons:
        f.use_smooth = True
    return o


def tube_ring(name, c, r, col, es, th=0.01):
    m = W.emit_mat(name + "_m", col, es)
    bpy.ops.mesh.primitive_torus_add(major_radius=r, minor_radius=th, major_segments=72, minor_segments=6, location=c)
    o = bpy.context.active_object
    o.name = name
    o.data.materials.append(m)
    return o


def sparkles(name, c, n, spread, col, seed=0):
    rq = random.Random(seed)
    m = W.emit_mat(name + "_m", col, 12.0)
    bm = bmesh.new()
    for _ in range(n):
        p = Vector((rq.uniform(-1, 1), rq.uniform(-1, 1), rq.uniform(-1, 1))) * spread
        bmesh.ops.create_icosphere(bm, subdivisions=1, radius=rq.uniform(0.012, 0.03), matrix=Tm(c + p))
    return W.bm_obj(name, bm, m)


def pull(k, fac=1.3, shift=0.0, lift=0.0, lens=None):
    eye, tgt, f, r = basis(k)
    e2 = tgt + (eye - tgt) * fac + r * shift + Z * lift
    t2 = tgt + r * shift + Z * lift * 0.5
    L = SHOTS[k]
    return (e2, t2, lens or L[2], L[3] + 1.0, [k])


SHOT_AGENT = {"w08": "max", "w09": "sid", "w10": "penny", "w11": "bruno", "w12": "remy", "w13": "nova", "w14": "finn",
              "w15": "blaze", "w16": "eddy", "w17": "rita", "w18": "felix", "w19": "paige", "w20": "percy", "w21": "ana", "w22": "four"}
SHOT_AGENT.update({"a27": "blaze", "a28b": "blaze"})
k = SHOT_AGENT.get(SHOT, "")
if k:
    base = "four" if k == "four" else k
    eye, tgt, f, r = basis(base)
    bot = BOTS["rosa" if k == "four" else k]["root"].location.copy()
gz = lambda p: Vector((p.x, p.y, hgt(p.x, p.y)))
chrome_m = M("wp_chrome", (0.9, 0.92, 0.95), 0.15, 0.3, metal=1.0)
wood_m = M("wp_wood", (0.55, 0.33, 0.18), 0.6, 0.2)
iron_m = M("wp_iron", (0.18, 0.18, 0.2), 0.35, 0.2, metal=0.9)

if k == "max":                                      # 8: trend charts float over the windmill hill
    holo("h_trend", "w_trend.png", bot + r * 1.7 + Z * 2.2, 1.7, eye)
    sparkles("sp_max", bot + r * 1.7 + Z * 2.2, 40, 1.3, (0.4, 1.0, 0.85), 8)
    SHOTS["w08"] = pull("max", 1.35, 0.9, 0.3)
elif k == "sid":                                    # 9: scouting cards in the air beside the telescope
    e0_, t0_ = rel("sid", 3.2, -3.8, 1.0), rel("sid", -0.2, 0.2, 0.8)
    f = (t0_ - e0_).normalized(); r = f.cross(Z).normalized(); eye = e0_
    holo("h_scout", "w_scout.png", bot + r * 1.6 + Z * 1.3 + f * 0.6, 1.5, eye)
    e0, t0 = rel("sid", 3.2, -3.8, 1.0), rel("sid", -0.2, 0.2, 0.8)
    f0 = (t0 - e0).normalized(); r0 = f0.cross(Z).normalized()
    SHOTS["w09"] = (t0 + (e0 - t0) * 1.3 + r0 * 0.8 + Z * 0.2, t0 + r0 * 0.8 + Z * 0.1, 32, 4.5, ["sid"])
elif k == "penny":                                  # 10: a little star tree; the one golden idea fruit
    tp = bot + f * 1.6 + r * 0.9
    tp.z = hgt(tp.x, tp.y)
    trunk = M("st_trunk", (0.5, 0.32, 0.2), 0.7, 0.1)
    cyl(trunk, tp + Z * 0.8, 0.09, 0.06, 1.6)
    leaf = M("st_leaf", (0.35, 0.62, 0.38), 0.6, 0.2)
    rq = random.Random(10)
    for q in range(7):
        sph(leaf, tp + Z * 2.1 + Vector((rq.uniform(-0.6, 0.6), rq.uniform(-0.6, 0.6), rq.uniform(-0.25, 0.35))), rq.uniform(0.45, 0.6))
    flush_kit()
    for q in range(9):
        a = q * 2.4
        glow_ball(f"fruit{q}", tp + Z * (1.75 + 0.25 * math.sin(q)) + Vector((math.cos(a), math.sin(a), 0)) * 0.75,
                  0.07, [(1.0, 0.5, 0.8), (0.7, 0.6, 1.0), (0.5, 0.85, 1.0)][q % 3], 4.0)
    gold = bot + r * 0.95 + Z * 0.75 - f * 0.35
    glow_ball("idea_fruit", gold, 0.14, (1.0, 0.82, 0.3), 9.0)
    sparkles("sp_idea", gold, 26, 0.3, (1.0, 0.9, 0.5), 10)
    holo("h_idea", "w_idea.png", gold + Z * 0.42 + r * 0.25, 0.42, eye, 3.2)
    SHOTS["w10"] = pull("penny", 1.05, 0.55, 0.25)
elif k == "bruno":                                  # 11: the video taken apart into floating film strips
    tb = bot - r * 1.7 + f * 0.3
    for q in range(3):
        o = holo(f"h_strip{q}", "w_strip.png", tb + Z * (0.75 + q * 0.5) + r * (q - 1) * 0.15, 0.4, eye, 1.6)
        o.rotation_euler.x += 0.1 * (q - 1)
    SHOTS["w11"] = pull("bruno", 1.25, -0.9, 0.3)
elif k == "remy":                                   # 12: rewriting the story on a glowing scroll
    holo("h_scroll", "w_scroll.png", bot - r * 0.95 + Z * 0.95 - f * 0.45, 1.1, eye, 1.6)
    sparkles("sp_remy", bot - r * 0.95 + Z * 0.95 - f * 0.45, 30, 0.6, (0.75, 0.55, 1.0), 12)
    SHOTS["w12"] = pull("remy", 1.3, -0.5, 0.15)
elif k == "nova":                                   # 13: singing, sound waves ripple over the fountain
    waves = []
    for q in range(3):
        o = holo(f"h_wave{q}", "w_wave.png", bot + Z * (1.75 + q * 0.3) + f * (0.1 + q * 0.25), 0.8 + q * 0.25, eye, 3.0 - q * 0.6)
        waves.append((o, o.location.copy(), o.scale.copy(), q))

    def _nova_waves(tt, W=waves):                   # the sound waves pulse outward like she is singing
        for o, p0, s0, q in W:
            k_ = 1.0 + 0.14 * math.sin(tt * 5.0 - q * 1.6) + 0.05 * math.sin(tt * 11.0 + q)
            o.scale = (s0.x * k_, s0.y, s0.z * (1.0 + 0.6 * (k_ - 1.0)))
            o.location = p0 + Z * (0.03 * math.sin(tt * 2.2 + q))
    AC.CUSTOM.append(_nova_waves)
    mic = bot + r * 0.45 + Z * 1.15 - f * 0.3
    cyl(iron_m, mic, 0.022, 0.03, 0.22)
    sph(chrome_m, mic + Z * 0.15, 0.06)
    flush_kit()
    SHOTS["w13"] = pull("nova", 1.0, 0.0, 0.6)
elif k == "finn":                                   # 14: a gallery of floating picture frames
    for q in range(6):
        u = (q - 2.5) / 2.5
        p = bot + f * 1.6 + r * (u * 2.2 - 0.3) + Z * (1.9 + 0.35 * math.cos(u * 2.2) + 0.15 * (q % 2))
        o = card(f"frame{q}", f"w_frame{q + 1}.png", p, 0.75, eye, 0.6)
        o.rotation_euler.y = 0.1 * math.sin(q * 1.7)
    SHOTS["w14"] = pull("finn", 1.45, -0.2, 0.9)
elif k == "blaze":                                  # 15: the forge; a hologram solar system over the anvil
    ap = bot + r * 1.15 - f * 0.1
    ap.z = hgt(ap.x, ap.y)
    yw = face_yaw(ap, eye) + math.pi / 2
    cube(iron_m, ap + Z * 0.25, (0.3, 0.3, 0.5), rz=yw)
    cube(iron_m, ap + Z * 0.58, (0.8, 0.3, 0.16), rz=yw)
    bmesh.ops.create_cone(kit(iron_m), cap_ends=True, segments=4, radius1=0.12, radius2=0.0, depth=0.35,
                          matrix=Tm(ap + Z * 0.58 + Rz(yw) @ Vector((0.55, 0, 0))) @ Rz(math.pi / 4) @ Matrix.Rotation(math.pi / 2, 4, "Y"))
    flush_kit()
    c = ap + Z * 1.45
    glow_ball("h_sun", c, 0.16, (1.0, 0.62, 0.15), 14.0)
    for q, (rad, col, pr) in enumerate(((0.34, (0.8, 0.8, 0.85), 0.03), (0.5, (1.0, 0.75, 0.4), 0.045),
                                         (0.68, (0.3, 0.6, 1.0), 0.05), (0.88, (1.0, 0.4, 0.25), 0.04))):
        o = tube_ring(f"orbit{q}", c, rad, (1.0, 0.6, 0.3), 3.0, 0.005)
        o.rotation_euler = (0.35, 0.1, 0)
        a = q * 1.9 + t
        p = c + Matrix.Rotation(0.35, 4, "X") @ Vector((math.cos(a) * rad, math.sin(a) * rad, 0))
        glow_ball(f"pl{q}", p, pr, col, 5.0)
    sparkles("sp_forge", ap + Z * 0.8, 40, 0.45, (1.0, 0.6, 0.2), 15)
    SHOTS["w15"] = pull("blaze", 1.2, 0.75, 0.3)
elif k == "eddy":                                   # 16: clips snapping together on a timeline hologram
    holo("h_timeline", "w_timeline.png", bot - r * 1.7 + Z * 1.3 + f * 0.4, 1.0, eye)
    SHOTS["w16"] = pull("eddy", 1.35, -1.0, 0.2)
elif k == "rita":                                   # 17: watching the Short, holding up a score card
    holo("h_screen", "w_screen.png", bot + r * 1.5 + f * 1.4 + Z * 1.9, 1.25, eye, 1.8)
    sc_ = card("scorecard", "w_score.png", Vector((0, 0, 0)), 0.32, eye, 0.6)
    bpy.context.view_layer.update()
    hp = BOTS["rita"]["arms"][1]["hand"].matrix_world.translation
    sc_.matrix_world = Tm(hp + Z * 0.22) @ Rz(face_yaw(hp, eye))
    SHOTS["w17"] = pull("rita", 1.2, 0.8, 0.5)
elif k == "felix":                                  # 18: floating tools fix a broken clip
    bc = bot - r * 1.35 + Z * 0.2 - f * 0.2
    holo("h_broken", "w_broken.png", bc, 1.25, eye, 1.8)
    for q in range(3):
        a = q * 2.1
        p = bc + r * math.cos(a) * 1.25 + Z * math.sin(a) * 0.75 - f * 0.3
        R_ = Tm(p) @ Matrix.Rotation(a, 4, f)
        O = (0, 0, 0)
        if q == 0:            # wrench
            cube(chrome_m, O, (0.05, 0.42, 0.03), Mw=R_)
            cube(chrome_m, (0, 0.24, 0), (0.16, 0.1, 0.03), Mw=R_)
        elif q == 1:          # hammer
            cube(wood_m, O, (0.04, 0.4, 0.04), Mw=R_)
            cube(iron_m, (0, 0.2, 0), (0.2, 0.07, 0.07), Mw=R_)
        else:                 # screwdriver
            cube(M("sd_h", (1.0, 0.55, 0.1), 0.4), O, (0.05, 0.16, 0.05), Mw=R_)
            cube(chrome_m, (0, 0.17, 0), (0.015, 0.18, 0.015), Mw=R_)
    flush_kit()
    sparkles("sp_fix", bc, 40, 0.5, (1.0, 0.7, 0.2), 18)
    SHOTS["w18"] = pull("felix", 1.3, -0.9, 0.0)
elif k == "paige":                                  # 19: wrapping the video with its title tag
    gp = bot + r * 0.7 - f * 0.55
    gp.z = hgt(gp.x, gp.y)
    yw = face_yaw(gp, eye)
    box_m = M("gift", (0.55, 0.95, 0.8), 0.45, 0.3)
    rib_m = M("ribbon", (1.0, 0.35, 0.6), 0.35, 0.4)
    cube(box_m, gp + Z * 0.25, (0.55, 0.55, 0.5), rz=yw)
    cube(rib_m, gp + Z * 0.25, (0.57, 0.1, 0.52), rz=yw)
    cube(rib_m, gp + Z * 0.25, (0.1, 0.57, 0.52), rz=yw)
    sph(rib_m, (0, 0, 0), 0.08, s=(1.6, 0.6, 0.8), Mw=Tm(gp + Z * 0.55) @ Rz(yw))
    flush_kit()
    holo("h_tag", "w_tag.png", bot + r * 1.6 + Z * 1.15, 0.95, eye, 1.5)
    SHOTS["w19"] = pull("paige", 1.3, 0.8, 0.2)
elif k == "percy":                                  # 20: the saucer carries the video up; waits for approval
    orb = bot - Z * 1.3
    glow_ball("parcel_orb", orb, 0.35, (0.85, 0.9, 1.0), 6.0)
    sparkles("sp_orb", orb, 50, 0.6, (0.8, 0.9, 1.0), 20)
    beam = W.emit_mat("beam_m", (0.75, 0.85, 1.0), 0.8)
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=False, segments=32, radius1=0.7, radius2=0.25, depth=1.3, matrix=Tm(bot - Z * 1.0))
    bo = W.bm_obj("beam", bm, beam)
    beam.surface_render_method = "BLENDED"
    holo("h_badge", "w_badge.png", bot - Z * 2.25 + r * 0.2, 0.42, eye, 2.0)
    SHOTS["w20"] = pull("percy", 0.62, 0.0, -0.8, lens=34)
elif k == "ana":                                    # 21: charts rise out of the lagoon
    holo("h_views", "w_views.png", bot - r * 1.9 + Z * 1.6 + f * 0.8, 1.15, eye)
    holo("h_watched", "w_watched.png", bot + r * 2.4 + Z * 1.4 + f * 1.0, 1.0, eye)
    for q in range(16):
        p = bot + f * 1.0 + r * random.Random(q).uniform(-3, 3)
        p.z = 0.25
        glow_ball(f"bub{q}", p + Z * random.Random(q + 50).uniform(0.0, 1.6), 0.025 + 0.02 * (q % 3), (0.5, 0.95, 1.0), 6.0)
    SHOTS["w21"] = pull("ana", 1.3, 0.2, 0.4)
elif k == "four":                                   # 22: the long-video team plans together
    mid = sum((BOTS[n]["root"].location for n in ("rosa", "will", "fiona", "tara")), Vector()) / 4
    tp = mid - f * 2.4
    tp.z = hgt(tp.x, tp.y)
    cyl(wood_m, tp + Z * 0.7, 0.75, 0.75, 0.06, seg=40)
    cyl(wood_m, tp + Z * 0.35, 0.08, 0.12, 0.7)
    flush_kit()
    holo("h_plan", "w_plan.png", tp + Z * 2.6 + f * 1.6, 1.3, eye, 1.8)
    sparkles("sp_plan", tp + Z * 1.6, 30, 0.8, (0.85, 0.7, 1.0), 22)
    SHOTS["w22"] = pull("four", 0.85, -0.2, 0.6)
    SHOTS["w22"] = SHOTS["w22"][:4] + (["rosa", "will", "fiona", "tara"],)
