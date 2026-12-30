"""A real black hole picture: light paths bent by gravity (Schwarzschild), traced once, then animated fast.

1. trace(): for every pixel of a square view of the black hole, follow the light ray backwards with the
   photon orbit equation u'' = 3u^2 - u (u = 1/r, mass = 1, horizon r = 2). Record where it crosses the
   glowing disk (up to two crossings: the direct image and the lensed one that arches over the top),
   or whether it falls in. Saved as a .npz "lens map".
2. frame(): colour the disk from the map for any moment: swirling streaks, hotter inside, brighter on the
   side that moves towards us. Fast (just array lookups), so every video frame gets its own image.

Run with the venv:  .venv/Scripts/python blender/bh_trace.py <out_dir> [size] [inclination_deg]
Writes <out_dir>/lens_<incl>.npz and a test picture test_<incl>.png.
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

R_IN, R_OUT = 4.2, 24.0          # the glowing disk, in units of the black hole's mass
DIST = 60.0                      # camera distance used for the tracing
HALF = 27.0                      # the map covers +-HALF mass units around the black hole


def trace(size: int, incl_deg: float, chunk: int = 400_000) -> dict:
    """The whole map, traced in chunks of rays to keep memory low."""
    i = np.radians(incl_deg)
    n = np.array([0.0, 0.0, 1.0])
    e1 = np.array([np.sin(i), 0.0, np.cos(i)])
    f = -e1
    up = n - n.dot(e1) * e1
    up /= np.linalg.norm(up)
    right = np.cross(f, up)
    half = np.arctan(HALF / DIST)
    xs = np.linspace(-1, 1, size) * np.tan(half)
    X, Y = np.meshgrid(xs, -xs)
    d = f[None, None] + X[..., None] * right + Y[..., None] * up
    d = (d / np.linalg.norm(d, axis=-1, keepdims=True)).reshape(-1, 3)
    parts = [_trace(d[a:a + chunk], e1) for a in range(0, len(d), chunk)]
    res = {k: np.concatenate([q[k] for q in parts], axis=-1) for k in ("r", "phi", "g", "hit")}
    res = {k: v.reshape(2, size, size) for k, v in res.items()}
    res["fell"] = np.concatenate([q["fell"] for q in parts]).reshape(size, size)
    res["incl"] = incl_deg
    return res


def _trace(d: np.ndarray, e1: np.ndarray, steps_per_rad: int = 70, max_phi: float = 3.2 * np.pi) -> dict:
    f = -e1
    cos_a = np.clip(d @ f, -1, 1)
    sin_a = np.sqrt(np.maximum(1e-12, 1 - cos_a ** 2))
    e2 = d - (d @ e1)[:, None] * e1                     # the ray's own plane: e1 and e2
    e2 /= np.linalg.norm(e2, axis=-1, keepdims=True) + 1e-12
    N = d.shape[0]
    u = np.full(N, 1 / DIST)
    v = u * cos_a / sin_a                                # du/dphi at the start (moving inwards)
    alive = np.ones(N, bool)
    fell = np.zeros(N, bool)
    hits = 0
    out = {k: np.zeros((2, N), np.float32) for k in ("r", "phi", "g")}
    out["hit"] = np.zeros((2, N), bool)
    nhit = np.zeros(N, np.int8)
    h = 1.0 / steps_per_rad
    phi = 0.0
    z_prev = (np.cos(0) * e1[2] + np.sin(0) * e2[:, 2]) / u
    p_prev = (np.cos(0) * e1[None] + np.sin(0) * e2) / u[:, None]

    def acc(uu):
        return 3 * uu * uu - uu

    while phi < max_phi and alive.any():
        # RK4 step of u'' = 3u^2 - u
        k1u, k1v = v, acc(u)
        k2u, k2v = v + 0.5 * h * k1v, acc(u + 0.5 * h * k1u)
        k3u, k3v = v + 0.5 * h * k2v, acc(u + 0.5 * h * k2u)
        k4u, k4v = v + h * k3v, acc(u + h * k3u)
        un = u + h / 6 * (k1u + 2 * k2u + 2 * k3u + k4u)
        vn = v + h / 6 * (k1v + 2 * k2v + 2 * k3v + k4v)
        u = np.where(alive, un, u)
        v = np.where(alive, vn, v)
        phi += h
        c, s = np.cos(phi), np.sin(phi)
        uu = np.maximum(u, 1e-6)
        z = (c * e1[2] + s * e2[:, 2]) / uu
        cross = alive & (np.sign(z) != np.sign(z_prev)) & (u > 0)
        if cross.any():
            idx = np.nonzero(cross)[0]
            p = (c * e1[None] + s * e2[idx]) / uu[idx, None]
            frac = (z_prev[idx] / (z_prev[idx] - z[idx]))[:, None]
            pos = p_prev[idx] + frac * (p - p_prev[idx])
            r = np.linalg.norm(pos, axis=1)
            ok = (r > R_IN) & (r < R_OUT) & (nhit[idx] < 2)
            j, k = idx[ok], nhit[idx[ok]]
            pos, r = pos[ok], r[ok]
            ray = p[ok] - p_prev[j]                       # direction the traced ray moves (away from camera)
            ray /= np.linalg.norm(ray, axis=1, keepdims=True) + 1e-12
            tang = np.stack([-pos[:, 1], pos[:, 0], np.zeros_like(r)], 1) / r[:, None]   # disk spins this way
            beta = np.sqrt(1 / r) * 0.9
            cosv = -(tang * ray).sum(1)                   # >0: gas moving towards the camera
            g = np.sqrt(np.maximum(0.05, 1 - 3 / r)) / (1 - beta * cosv) * np.sqrt(1 - beta ** 2)
            out["r"][k, j], out["phi"][k, j], out["g"][k, j] = r, np.arctan2(pos[:, 1], pos[:, 0]), g
            out["hit"][k, j] = True
            nhit[j] += 1
            hits += len(j)
        newly = alive & (u > 0.5)                        # crossed the horizon
        fell |= newly
        gone = alive & ((u <= 0) | ((v < 0) & (u < 1 / (DIST * 1.3))))  # flew back out to space
        alive &= ~(newly | gone)
        p_prev = (c * e1[None] + s * e2) / uu[:, None]
        z_prev = z
    fell |= alive & (u > 0.2)                            # still circling near the black hole: dark
    return {**out, "fell": fell}


# ---------------------------------------------------------------- colouring one moment
RNG = np.random.default_rng(5)
BANDS = [(RNG.uniform(0.5, 4.5), RNG.uniform(0, 2 * np.pi), RNG.integers(1, 4), RNG.uniform(0, 2 * np.pi),
          RNG.uniform(0.2, 1.0)) for _ in range(30)]


FINE = [(RNG.uniform(6, 13), RNG.uniform(0, 2 * np.pi), RNG.integers(1, 6), RNG.uniform(0, 2 * np.pi),
         RNG.uniform(0.3, 1.0)) for _ in range(10)]


def streaks(r: np.ndarray, phi: np.ndarray) -> np.ndarray:
    """Thin swirling rings of gas: many fine bands in radius, wobbling slowly round the disk."""
    lr = np.log(r)
    x = np.zeros_like(r)
    for f, p, m, q, a in BANDS:
        x += a * np.sin(2 * np.pi * f * lr * 3.5 + p + 2.2 * np.sin(m * phi + q) + 0.8 * np.sin((m + 2) * phi))
    x = x / np.sqrt(sum(b[4] ** 2 for b in BANDS) / 2)
    fine = np.zeros_like(r)
    for f, p, m, q, a in FINE:                            # thin bright filaments on top
        fine += a * np.sin(2 * np.pi * f * lr * 3.5 + p + 0.6 * np.sin(m * phi + q))
    clump = np.zeros_like(r)                              # slow bright and dim patches: gas, not neat rings
    for k in range(1, 5):
        clump += np.sin(k * phi + 3.0 * k * lr + 1.7 * k) / k
    return np.clip(0.86 + 0.12 * x + 0.06 * fine + 0.1 * clump, 0.3, 1.5)


PALETTE = np.array([[0.0, 0.0, 0.0], [0.55, 0.12, 0.02], [1.0, 0.45, 0.1], [1.0, 0.78, 0.42],
                    [1.0, 0.95, 0.85], [0.85, 0.92, 1.0]])


def colour(t: np.ndarray) -> np.ndarray:
    t = np.clip(t, 0, 1) * (len(PALETTE) - 1)
    i = np.minimum(t.astype(int), len(PALETTE) - 2)
    w = (t - i)[..., None]
    return PALETTE[i] * (1 - w) + PALETTE[i + 1] * w


LR0, LR1 = np.log(R_IN * 0.9), np.log(R_OUT * 1.05)
_TABLE = None


def table() -> np.ndarray:
    """streaks() precomputed on a (log radius x angle) grid, so each frame is only a lookup."""
    global _TABLE
    if _TABLE is None:
        lr = np.linspace(LR0, LR1, 1400)
        ph = np.linspace(-np.pi, np.pi, 2048, endpoint=False)
        L, P = np.meshgrid(lr, ph, indexing="ij")
        _TABLE = streaks(np.exp(L), P).astype(np.float32)
    return _TABLE


def tex_lookup(r: np.ndarray, phi: np.ndarray) -> np.ndarray:
    tb = table()
    i = np.clip(((np.log(r) - LR0) / (LR1 - LR0) * (tb.shape[0] - 1)).astype(np.int32), 0, tb.shape[0] - 1)
    j = (((phi + np.pi) / (2 * np.pi)) * tb.shape[1]).astype(np.int32) % tb.shape[1]
    return tb[i, j]


def frame(m: dict, t: float, spin: float = 1.0, warm: float = 1.0) -> np.ndarray:
    """-> RGBA float image (premultiplied light in rgb; alpha = how much it hides what is behind)."""
    size = m["fell"].shape[0]
    rgb = np.zeros((size, size, 3))
    cover = m["fell"].astype(float)
    for k in (1, 0):                                     # far image first, the direct image on top
        hit = m["hit"][k]
        r, ph, g = m["r"][k], m["phi"][k], m["g"][k]
        rr = np.where(hit, r, R_OUT)
        omega = spin * 3.2 * rr ** -1.5
        tex = tex_lookup(rr, ph - omega * t * 6)
        prof = (R_IN / rr) ** 1.3 * (1 - np.sqrt(R_IN * 0.9 / rr)) ** 0.4
        edge = np.clip((R_OUT - rr) / 8, 0, 1) ** 1.5 * np.clip((rr - R_IN) / 0.5, 0, 1)
        gg = np.clip(g, 0.2, 2.5)
        lum = np.where(hit, prof * tex * edge * gg ** 1.6 * 13.0, 0)
        temp = np.clip((R_IN / rr) ** 0.9 * gg ** 0.8 * warm * 1.15, 0, 1.25) / 1.25 * 0.92 + 0.1
        col = colour(temp)
        a = np.clip(lum * 1.5, 0, 1)[..., None]
        rgb = rgb * (1 - a) + col * lum[..., None]
        cover = np.maximum(cover, a[..., 0] * 0.9)
    return np.concatenate([rgb, cover[..., None]], -1)


def to_png(img: np.ndarray, path: Path, down: int = 1) -> None:
    from PIL import Image
    if down > 1:                                          # average blocks: smooth, no shimmering
        s = img.shape[0] // down
        img = img[: s * down, : s * down].reshape(s, down, s, down, 4).mean((1, 3))
    rgb = img[..., :3]
    rgb = rgb / (1 + rgb * 0.35)                          # soft roll-off of the brightest parts
    a = np.clip(np.maximum(img[..., 3], rgb.max(-1)), 0, 1)
    out = np.concatenate([np.clip(rgb, 0, 1), a[..., None]], -1)
    Image.fromarray((out * 255).astype(np.uint8), "RGBA").save(path)


def render_test(npz: Path, out: Path, t: float = 0.0) -> None:
    m = dict(np.load(npz))
    to_png(frame(m, t), out, down=2)


def sprites(npz: Path, out: Path, frames: int, fps: int = 30, down: int = 1) -> None:
    """One black hole image per video frame (the disk keeps swirling)."""
    m = dict(np.load(npz))
    out.mkdir(parents=True, exist_ok=True)
    for f in range(1, frames + 1):
        p = out / f"bh{f:04d}.png"
        if not p.exists():
            to_png(frame(m, (f - 1) / fps), p, down=down)
        if f % 60 == 0:
            print("sprite", f, flush=True)


if __name__ == "__main__":
    import time
    if len(sys.argv) > 2 and sys.argv[1] == "--sprites":   # bh_trace.py --sprites map.npz out_dir frames
        sprites(Path(sys.argv[2]), Path(sys.argv[3]), int(sys.argv[4]))
        sys.exit()
    if len(sys.argv) > 2 and sys.argv[1] == "--recolour":   # only re-colour a saved map
        render_test(Path(sys.argv[2]), Path(sys.argv[3]))
        sys.exit()
    out = Path(sys.argv[1])
    size = int(sys.argv[2]) if len(sys.argv) > 2 else 512
    incl = float(sys.argv[3]) if len(sys.argv) > 3 else 84.0
    out.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    m = trace(size, incl)
    np.savez_compressed(out / f"lens_{incl:.0f}.npz", **{k: v for k, v in m.items()})
    print(f"traced {size}x{size} at {incl} deg in {time.time() - t0:.0f} s")
    to_png(frame(m, 0.0), out / f"test_{incl:.0f}.png", down=2)
