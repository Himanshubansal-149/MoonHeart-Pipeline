# Scenes 23-32. Exec'd inside town3d.py after workplaces.py (shares both namespaces) when --shot starts with "a".
# Sets SHOTS[SHOT] and may fill EXTRA_LABELS = [(text, world_pos, rgb)] for the overlay.

def P(k):
    return BOTS[k]["root"].location.copy()


def glow_path(name, pts, col, es, r=0.22):
    cu = bpy.data.curves.new(name, "CURVE")
    cu.dimensions = "3D"
    cu.bevel_depth = r
    cu.bevel_resolution = 3
    sp = cu.splines.new("NURBS")
    sp.points.add(len(pts) - 1)
    for i, p in enumerate(pts):
        sp.points[i].co = (p.x, p.y, p.z, 1.0)
    sp.use_endpoint_u = True
    sp.order_u = 3
    cu.materials.append(W.emit_mat(name + "_m", col, es))
    o = bpy.data.objects.new(name, cu)
    W.link(o)
    return o


def arc(a, b, lift=None, n=14):
    lift = lift if lift is not None else 3.0 + (b - a).length * 0.18
    return [a.lerp(b, i / (n - 1)) + Z * lift * math.sin(math.pi * i / (n - 1)) for i in range(n)]


def on_arc(pts, u):
    x = u * (len(pts) - 1)
    i = min(int(x), len(pts) - 2)
    return pts[i].lerp(pts[i + 1], x - i)


EXTRA_LABELS = []
PULSES = []      # (glow ball, arc points, start position 0..1) - moved every frame for scenes 24+
BEATS = []
MOVERS = {}
ST = {"DISCOVER": (255, 220, 60), "DESIGN": (255, 110, 190), "CREATE": (255, 120, 50), "CHECK": (120, 110, 255),
      "SHIP": (90, 240, 190), "LEARN": (40, 230, 255)}
CHAIN = [("max", "DISCOVER"), ("sid", "DISCOVER"), ("penny", "DESIGN"), ("bruno", "DESIGN"), ("remy", "DESIGN"),
         ("nova", "CREATE"), ("finn", "CREATE"), ("blaze", "CREATE"), ("eddy", "CREATE"), ("rita", "CHECK"),
         ("felix", "CHECK"), ("paige", "SHIP"), ("percy", "SHIP")]


def c01(c):
    return tuple(v / 255 for v in c)


def build_paths(pulses=False):
    """The pipeline as light: arcs between the workplaces, coloured by stage; LEARN flows back from Ana."""
    arcs = []
    for i in range(len(CHAIN) - 1):
        (a, sa), (b, sb) = CHAIN[i], CHAIN[i + 1]
        pts = arc(P(a) + Z * 1.0, P(b) + Z * 1.0)
        glow_path(f"path{i}", pts, c01(ST[sb]), 3.0, 0.45)
        arcs.append((pts, ST[sb]))
    back = arc(P("percy"), P("ana") + Z * 1.0, 10.0)
    glow_path("path_out", back, c01(ST["SHIP"]), 3.0, 0.45)
    learn = arc(P("ana") + Z * 1.0, P("max") + Z * 1.0, 38.0, 24)
    glow_path("path_learn", learn, c01(ST["LEARN"]), 3.0, 0.55)
    arcs += [(back, ST["SHIP"]), (learn, ST["LEARN"])]
    for k, _ in CHAIN + [("ana", "")]:
        glow_ball(f"node_{k}", P(k) + Z * 1.0, 0.55, (1.0, 0.95, 0.85), 6.0)
    if pulses:
        for j, (pts, col) in enumerate(arcs):
            for u in (0.3, 0.7):
                o = glow_ball(f"pulse{j}_{u}", on_arc(pts, u), 0.45, c01(col), 16.0)
                PULSES.append((o, pts, u))
    return learn


def gate():
    stn = M("gate_stone", (0.78, 0.74, 0.68), 0.7, 0.1)
    for sx in (-1, 1):
        cube(stn, (sx * 4.4, -53.0, 2.6), (0.9, 0.9, 5.2))
        sph(gold, (sx * 4.4, -53.0, 5.5), 0.35)
    cube(stn, (0, -53.0, 5.4), (9.8, 0.7, 0.6))
    flush_kit()


if SHOT == "a23":                                     # the architecture as the world
    learn = build_paths()
    for st, k_ in (("DISCOVER", "sid"), ("DESIGN", "penny"), ("CREATE", "finn"), ("CHECK", "felix")):
        EXTRA_LABELS.append((st, P(k_) + Z * 7, ST[st]))
    EXTRA_LABELS.append(("SHIP · YOU APPROVE", P("percy") + Z * 5, ST["SHIP"]))
    EXTRA_LABELS.append(("LEARN", on_arc(learn, 0.5) + Z * 3, ST["LEARN"]))
    SHOTS["a23"] = (Vector((0, -95, 165)), Vector((-4, 6, 0)), 24, 9.0, [])
elif SHOT == "a24":                                   # Otto's heartbeat pulses light through the paths
    build_paths(pulses=True)
    top = Vector((0, 19.5, 15.6))
    for k, _ in CHAIN[::2] + [("ana", "")]:
        pts = arc(top, P(k) + Z * 1.0, 6.0)
        glow_path(f"beat_{k}", pts, (1.0, 0.95, 0.8), 2.5, 0.06)
        BEATS.append((glow_ball(f"beatp_{k}", on_arc(pts, 0.35), 0.22, (1.0, 0.95, 0.85), 10.0), pts))
    put("otto", 0.9, 16.75, face_yaw((0.9, 16.75), (3.6, 8.5)), z=14.25)
    B.float_pose(BOTS["otto"], t, seed=1, arms=[(2.6, 0.6), (2.6, 0.6)], look=(0.0, 0.15), height=0.3)
    SHOTS["a24"] = (Vector((3.6, 8.5, 16.3)), Vector((0.4, 17.5, 15.4)), 32, 6.0, ["otto"])
elif SHOT == "a25":                                   # one glowing video orb on its journey
    orb = Vector((0.3, -31.0, 2.6))
    MOVERS["orb"] = glow_ball("video_orb", orb, 0.42, (1.0, 0.9, 0.7), 12.0)
    MOVERS["orb_sp"] = sparkles("sp_orb", orb, 60, 0.7, (1.0, 0.85, 0.5), 25)
    start = Vector((-6.0, -21.5, 1.6))
    MOVERS["orb_path"] = (start, orb)
    MOVERS["trail"] = []
    for i in range(22):
        u = i / 21
        p = start.lerp(orb, u) + Z * 1.2 * math.sin(math.pi * u)
        MOVERS["trail"].append(glow_ball(f"trail{i}", p, 0.05 + 0.12 * u, (1.0, 0.8, 0.5), 3.0 + 9.0 * u))
    for k, (x, y) in (("folk_b", (-2.6, -35.5)), ("folk_c", (2.9, -36.5)), ("folk_d", (-1.0, -38.5))):
        put(k, x, y, face_yaw((x, y), (1.2, -47.0)) + 0.5)
        B.float_pose(BOTS[k], t, seed=hash(k) % 7, look=(0.25, 0.45), arms=[(2.2, 0.3), None], height=0.35)
    SHOTS["a25"] = (Vector((1.3, -46.5, 2.0)), Vector((0.0, -29.0, 2.8)), 28, 6.0, [])
elif SHOT == "a26":                                   # the real dashboard on a giant hologram over the lagoon
    a = P("ana")
    MOVERS["float"] = [holo("d_home", "d_home.png", a + Vector((8, 10, 6.0)), 10.0, a + Vector((-6, -7, 2.5)), 1.6),
                       holo("d_channel", "d_channel.png", a + Vector((15, -1, 5.5)), 8.5, a + Vector((-6, -7, 2.5)), 1.6)]
    for i, k in enumerate(("ana", "max", "sid", "folk_a", "folk_b", "penny")):
        x, y = 60.5 + i * 1.6, 30.0 + (0.6 if i % 2 else -0.6)
        put(k, x, y, face_yaw((x, y), (a.x + 10, a.y + 12)), z=0.45)
        B.float_pose(BOTS[k], t, seed=i, look=(0.0, 0.5), arms=[(2.6, 0.25), None] if i % 2 == 0 else [None, (2.4, 0.3)], height=0.35)
    SHOTS["a26"] = (Vector((55.0, 21.5, 3.6)), a + Vector((9.0, 8.0, 5.0)), 24, 8.0, ["ana"])
elif SHOT == "a27":                                   # Blaze's forge close-up: the Radcliffe Wave Short on the hologram
    e_, t_, f_, r_ = basis("blaze")
    b_ = P("blaze")
    MOVERS["float"] = [holo("rad_short", "w_frame4.png", b_ + r_ * 0.55 + f_ * 2.2 + Z * 1.55, 1.45, e_, 1.4)]
    SHOTS["a27"] = pull("blaze", 1.15, 0.7, 0.2)
elif SHOT == "a28":                                   # a red shield blocks a bad web request at the gate
    gate()
    MOVERS["shield"] = holo("shield", "blocked.png", Vector((0, -53.2, 2.7)), 3.4, Vector((1.4, -43.5, 2.1)), 2.6)
    MOVERS["bad"] = glow_ball("bad_req", Vector((0.2, -56.5, 2.6)), 0.45, (0.55, 0.03, 0.12), 4.0)
    MOVERS["bad_sp"] = sparkles("sp_bad", Vector((0.2, -56.5, 2.6)), 40, 0.7, (1.0, 0.2, 0.2), 28)
    put("felix", 3.4, -50.0, face_yaw((3.4, -50.0), (1.4, -43.5)) + 0.4)
    B.float_pose(BOTS["felix"], t, seed=11, arms=[(2.0, 0.6), None], look=(0.0, -0.05), height=0.4)
    SHOTS["a28"] = (Vector((1.4, -43.5, 2.1)), Vector((0.6, -53.0, 2.6)), 28, 6.0, ["felix"])
elif SHOT == "a28b":                                  # a render crash puffs smoke out of the forge
    e_, t_, f_, r_ = basis("blaze")
    b_ = P("blaze")
    sm = M("smoke", (0.5, 0.49, 0.5), 0.9, 0.0)
    pb = sm.node_tree.nodes["Principled BSDF"]
    pb.inputs["Alpha"].default_value = 0.55
    sm.surface_render_method = "BLENDED"
    rq = random.Random(4)
    c = b_ + r_ * 1.15 + Z * 1.0
    MOVERS["smoke"] = []
    for q in range(9):
        o = glow_ball(f"smoke{q}", c + Vector((rq.uniform(-0.4, 0.4), rq.uniform(-0.4, 0.4), q * 0.32)), 0.3 + q * 0.06, (0, 0, 0), 0)
        o.data.materials.clear()
        o.data.materials.append(sm)
        MOVERS["smoke"].append((o, c + Vector((rq.uniform(-0.4, 0.4), rq.uniform(-0.4, 0.4), 0)), q))
    B.float_pose(BOTS["blaze"], t, seed=2, arms=[(2.6, 0.9), (2.6, 0.9)], lean=(0.2, 0.0), look=(0.3, 0.1), height=0.55)
    SHOTS["a28b"] = pull("blaze", 1.2, 0.75, 0.6)
    SHOTS["a28b"] = SHOTS["a28b"][:4] + (["blaze"],)
elif SHOT == "a29":                                   # the safety rules as glowing stone tablets at the gate
    gate()
    eye_ = Vector((0.4, -41.0, 2.1))
    tab = M("tab_stone", (0.6, 0.57, 0.53), 0.75, 0.1)
    for i, (x, y) in enumerate(((3.4, -49.0), (1.15, -50.2), (-1.15, -50.2), (-3.4, -49.0))):
        p = Vector((x, y, 0.0))
        yw = face_yaw(p, eye_)
        cube(tab, (x, y, 1.05), (1.45, 0.3, 2.1), rz=yw)
        Mw = Tm((x, y, 1.1)) @ Rz(yw) @ Tm((0, -0.17, 0))
        plane_img(f"tabtxt{i}", f"tab_{i}.png", Mw, 1.2, 1.54, strength=0.55, lit=True)
    flush_kit()
    put("folk_b", 5.4, -47.0, face_yaw((5.4, -47.0), eye_) + 0.3)
    B.float_pose(BOTS["folk_b"], t, seed=3, arms=[None, (0.5, 0.2)], look=(0.0, -0.05), height=0.4)
    MOVERS["float"] = [holo("guard_shield", "blocked.png", Vector((6.1, -47.3, 1.4)), 0.6, eye_, 1.4)]
    SHOTS["a29"] = (eye_, Vector((0.3, -50.0, 1.55)), 30, 6.0, [])
elif SHOT == "a30":                                   # five lesson lanterns float up over the lagoon
    a = P("ana")
    eye_ = a + Vector((-7.0, -7.5, 1.6))
    paper = W.emit_mat("sky_lantern", (1.0, 0.55, 0.22), 5.0)
    tg_ = a + Vector((8.0, 8.0, 4.2))
    f_ = Vector(((tg_ - eye_).x, (tg_ - eye_).y, 0)).normalized()
    r_ = f_.cross(Z).normalized()
    for i in range(5):
        u = (i - 2) / 2
        p = eye_ + f_ * 6.2 + r_ * (u * 3.1 - 0.7) + Z * (0.15 + 0.5 * i)
        bm_ = bmesh.new()                         # its own object, so each lantern can rise on its own
        bmesh.ops.create_cone(bm_, cap_ends=True, segments=24, radius1=0.22, radius2=0.28, depth=0.42, matrix=Tm((0, 0, 0.21)))
        lo = W.bm_obj(f"lantern{i}", bm_, paper)
        lo.location = p
        MOVERS.setdefault("lanterns", []).append((i, [(lo, lo.location.copy()),
            (glow_ball(f"lan_glow{i}", p + Z * 0.1, 0.08, (1.0, 0.85, 0.5), 20.0), p + Z * 0.1),
            (holo(f"lesson{i}", f"lesson_{i}.png", p + Z * 0.62, 0.4, eye_, 1.8), p + Z * 0.62)]))
    flush_kit()
    B.float_pose(BOTS["ana"], t, seed=14, look=(0.2, 0.5), arms=[(2.4, 0.3), None], height=0.4)
    SHOTS["a30"] = (eye_, a + Vector((8.0, 8.0, 4.2)), 24, 8.0, [])
elif SHOT == "a31":                                   # the best Shorts on floating screens around the islands
    eye_ = Vector((0, -95, 26))
    for i, (x, y, z, h) in enumerate(((-30, -25, 30, 17), (-8, 5, 40, 20), (18, -5, 33, 18), (38, -32, 26, 15),
                                       (-50, 15, 22, 15), (50, 20, 40, 16))):
        MOVERS.setdefault("float", []).append(holo(f"montage{i}", f"w_frame{i + 1}.png", Vector((x, y, z)), h, eye_, 1.3))
    SHOTS["a31"] = (eye_, Vector((0, 80, 22)), 22, 8.0, [])
elif SHOT == "a32":                                   # everyone gathers, waves goodbye at sunset
    eye_ = Vector((0.3, -17.5, 2.5))
    tgt_ = Vector((0.0, -2.0, 2.5))
    f_ = (tgt_ - eye_).normalized()
    r_ = f_.cross(Z).normalized()
    ks = [k for k in AGENTS] + ["folk_a", "folk_b", "folk_c", "folk_d"]
    ks = [k for k in ks if k != "percy"]
    rq = random.Random(32)
    for i, k in enumerate(ks):
        row = i % 3
        n = len(ks)
        u = (i / (n - 1)) * 2 - 1
        d = 7.5 + row * 2.6 + rq.uniform(-0.5, 0.5)
        p = eye_ + f_ * d + r_ * u * d * 0.62
        put(k, p.x, p.y, face_yaw(p, eye_) + rq.uniform(-0.25, 0.25), z=hgt(p.x, p.y))
        wave = [(2.7, 0.35), None] if i % 2 else [None, (2.7, 0.35)]
        B.float_pose(BOTS[k], t, seed=i, arms=wave, look=(0.0, 0.08), tilt=rq.uniform(-0.15, 0.15), height=0.35 + row * 0.25)
    SHOTS["a32"] = (eye_, tgt_, 24, 7.0, [])


# ---------------------------------------------------------------- motion for scenes 24-32 (every frame, via AC.CUSTOM)
def _finale_motion(tt):
    s_ = tt - T                                     # seconds since the shot started
    beat = math.exp(-((s_ % 1.0) / 0.12))           # Otto's heartbeat: a flash once per second
    for o, pts, u0 in PULSES:                       # light pulses travel along every path
        o.location = on_arc(pts, (u0 + s_ * AC.fq(0.16 * 2 * math.pi) / (2 * math.pi)) % 1.0)
        k_ = 1.0 + 0.5 * beat
        o.scale = (k_, k_, k_)
    for o, pts in BEATS:                            # each beat runs from Otto's tower down a line
        o.location = on_arc(pts, (s_ % 1.0))
        k_ = 0.6 + 0.9 * beat
        o.scale = (k_, k_, k_)
    if "orb" in MOVERS:                             # the video orb drifts along its glowing trail and bobs
        a0, b0 = MOVERS["orb_path"]
        u = 0.55 + 0.45 * (0.5 - 0.5 * math.cos(s_ * AC.fq(0.35)))
        p = a0.lerp(b0, u) + Z * (1.2 * math.sin(math.pi * u) + 0.12 * math.sin(s_ * AC.fq(2.1)))
        MOVERS["orb"].location = p
        MOVERS["orb_sp"].location = p - b0
        for i, o in enumerate(MOVERS["trail"]):     # the trail twinkles in a wave running toward the orb
            k_ = 0.75 + 0.45 * max(0.0, math.sin(s_ * AC.fq(4.0) - i * 0.55))
            o.scale = (k_, k_, k_)
    for i, o in enumerate(MOVERS.get("float", [])):  # holograms and screens float gently
        if "b0" not in o:
            o["b0"] = tuple(o.location)
        o.location = Vector(o["b0"]) + Z * (0.06 * o.dimensions.z ** 0.5 * math.sin(s_ * AC.fq(0.9) + i * 1.7))
    if "bad" in MOVERS:                             # the bad request flies at the gate and bounces off the shield
        ph = (s_ % 4.0) / 4.0
        start, hit = Vector((0.4, -63.0, 3.4)), Vector((0.1, -53.9, 2.7))
        if ph < 0.55:
            q = ph / 0.55
            p = start.lerp(hit, q * q)
        else:
            q = (ph - 0.55) / 0.45
            p = hit.lerp(start + Vector((3.0, 0, 1.5)), 1 - (1 - q) ** 2) + Z * 0.8 * math.sin(math.pi * q)
        MOVERS["bad"].location = p
        MOVERS["bad_sp"].location = p - Vector((0.2, -56.5, 2.6))
        flash = math.exp(-abs(ph - 0.55) / 0.04)
        sh = MOVERS["shield"]
        if "s0" not in sh:
            sh["s0"] = tuple(sh.scale)
        k_ = 1.0 + 0.12 * flash
        sh.scale = Vector(sh["s0"]) * k_
    for o, base, q in MOVERS.get("smoke", []):      # smoke puffs rise, swell and fade away, one after another
        life = ((s_ * AC.fq(2 * math.pi / 3.2) / (2 * math.pi)) + q / 9.0) % 1.0
        o.location = base + Z * (life * 2.6) + Vector((0.18 * math.sin(s_ * AC.fq(0.8) + q), 0.15 * math.cos(s_ * AC.fq(0.7) + q), 0))
        k_ = max(0.01, math.sin(math.pi * life) ** 0.7) * (0.55 + 0.35 * life) * (0.5 / (0.3 + q * 0.06))
        o.scale = (k_, k_, k_)
    for i, parts in MOVERS.get("lanterns", []):     # the lanterns are let go one by one and float up, swaying
        if AC.LOOP is None:
            rise = max(0.0, s_ - 2.0 - i * 2.5)
            up = 0.22 * rise - 0.22 * 2.0 * (1 - math.exp(-rise / 2.0))
            amt = min(1.0, rise)
        else:                                       # looped clip: the lanterns hover and drift up and down instead
            up = 0.18 + 0.18 * math.sin(s_ * AC.fq(0.5) + i * 1.3)
            amt = 1.0
        sway = Vector((0.12 * math.sin(s_ * AC.fq(0.7) + i), 0.1 * math.cos(s_ * AC.fq(0.6) + i * 2), 0))
        for o, b in parts:
            o.location = b + Z * (up + 0.05 * math.sin(s_ * AC.fq(1.3) + i)) + sway * amt


AC.CUSTOM.append(_finale_motion)
