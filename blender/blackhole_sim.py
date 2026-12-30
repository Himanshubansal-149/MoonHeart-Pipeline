"""Gravity simulation for the "black hole enters the Solar System" Short.

The Sun, the black hole and the planets pull on each other (the planets are too light to pull back).
Plain Python, no Blender: blackhole_scene.py imports simulate() and so can the project venv for tuning.
Units: scene units and seconds of video. Earth sits 3.6 units from the Sun (1 AU on the counter).
"""
import math

GM_SUN = 158.0                 # gives Earth (r = 3.6) one lap in about 3.4 s
GM_HOLE = 10 * GM_SUN          # a black hole of 10 Suns
SWALLOW = 0.9                  # anything closer than this to the black hole is gone
PLANETS = [  # name, orbit radius
    ("mercury", 2.0), ("venus", 2.8), ("earth", 3.6), ("mars", 4.6),
    ("jupiter", 6.6), ("saturn", 8.3), ("uranus", 9.9), ("neptune", 11.3),
]
# The black hole's distance from the Sun is steered (so every event lands on its second); its gravity is real.
HOLE_R = [(0.0, 52.0), (6.0, 36.0), (12.0, 16.0), (17.0, 6.5), (19.4, 2.2), (20.2, 0.0)]   # time, distance
HOLE_ANGLE = [(0.0, 25.0), (12.0, 45.0), (20.2, 140.0)]                                   # time, degrees


def keyed(keys, t):
    if t <= keys[0][0]:
        return keys[0][1]
    for (t0, v0), (t1, v1) in zip(keys, keys[1:]):
        if t <= t1:
            u = (t - t0) / (t1 - t0)
            u = u * u * (3 - 2 * u)
            return v0 + (v1 - v0) * u
    return keys[-1][1]


HOLE_PULL = [(0.0, 0.0), (7.0, 0.0), (11.5, 1.0)]   # its pull builds up as it arrives (stylised, not to scale)
SUN_DRIFT = [(0.0, 0.0), (14.0, 0.0), (19.0, 1.6), (20.2, 2.6)]   # how far the Sun is dragged towards the hole
FPS, SECONDS, SUB = 30, 24.0, 40


def simulate():
    """Positions for every frame: {'sun': [(x, y) or None...], 'hole': [...], name: [...], 'events': [...]}"""
    dt = 1.0 / (FPS * SUB)
    sun = [0.0, 0.0]
    ps = {}
    for i, (n, r) in enumerate(PLANETS):
        a = i * 2.39996                                     # golden-angle start, so they are spread out
        v = math.sqrt(GM_SUN / r)
        ps[n] = [r * math.cos(a), r * math.sin(a), -v * math.sin(a), v * math.cos(a)]
    out = {"sun": [], "hole": [], "events": [], **{n: [] for n, _ in PLANETS}}
    alive = {n: True for n, _ in PLANETS}
    sun_alive = True
    hole = [0.0, 0.0]

    def place(tt):
        """The hole closes in on a spiral; the Sun is dragged a little towards it at the end."""
        r, a = keyed(HOLE_R, tt), math.radians(keyed(HOLE_ANGLE, tt))
        drift = min(keyed(SUN_DRIFT, tt), r)
        sun[0], sun[1] = drift * math.cos(a), drift * math.sin(a)
        hole[0], hole[1] = (r + 0.0) * math.cos(a), (r + 0.0) * math.sin(a)
        if r <= 0.05:
            hole[0], hole[1] = sun[0], sun[1]

    def pull(x, y, tt):
        ax = ay = 0.0
        bodies = [((hole[0], hole[1]), GM_HOLE * keyed(HOLE_PULL, tt), 0.25)] + ([((sun[0], sun[1]), GM_SUN, 0.15)] if sun_alive else [])
        for (px, py), gm, soft in bodies:
            dx, dy = px - x, py - y
            d2 = dx * dx + dy * dy + soft
            f = gm / (d2 * math.sqrt(d2))
            ax += f * dx
            ay += f * dy
        return ax, ay

    for frame in range(int(FPS * SECONDS)):
        place(frame / FPS)
        out["sun"].append((sun[0], sun[1]) if sun_alive else None)
        out["hole"].append((hole[0], hole[1]))
        for n, _ in PLANETS:
            out[n].append((ps[n][0], ps[n][1]) if alive[n] else None)
        for k in range(SUB):
            tt = (frame + k / SUB) / FPS
            place(tt)
            if sun_alive and math.hypot(sun[0] - hole[0], sun[1] - hole[1]) < 0.3:
                sun_alive = False
                out["events"].append((frame + 1, "swallowed", "sun"))
            for n, _ in PLANETS:
                if not alive[n]:
                    continue
                p = ps[n]
                ax, ay = pull(p[0], p[1], tt)
                p[2] += ax * dt
                p[3] += ay * dt
                p[0] += p[2] * dt
                p[1] += p[3] * dt
                if math.hypot(p[0] - hole[0], p[1] - hole[1]) < SWALLOW:
                    alive[n] = False
                    out["events"].append((frame + 1, "swallowed", n))
    return out


if __name__ == "__main__":
    sim = simulate()
    for f in range(0, int(FPS * SECONDS), 30):
        s, h = sim["sun"][f], sim["hole"][f]
        ref = s or h
        d = math.hypot(s[0] - h[0], s[1] - h[1]) if s else 0
        far = [n for n, _ in PLANETS if sim[n][f] and math.hypot(sim[n][f][0] - ref[0], sim[n][f][1] - ref[1]) > 18]
        print(f"t={f / FPS:4.1f}s  sun-hole {d:5.1f}  sun at {tuple(round(v, 1) for v in ref)}  "
              f"alive {sum(1 for n, _ in PLANETS if sim[n][f])}  flung {far}")
    print(sim["events"])
