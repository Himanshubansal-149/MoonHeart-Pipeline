"""Our own phonk, synthesised from scratch: no samples, no licences, no copyright claims.

Drift-phonk recipe: pitched 808-style cowbell melody, distorted 808 bass, hard kick, clap, hi-hat rolls,
sidechain pump. The arrangement follows the Short's story through `sections`:
  full     - everything
  filtered - muffled, building tension (low-pass)
  stop     - silence (a single deep thud at its start)
  quiet    - only soft ticking that speeds up
  riser    - noise + pitch riser into the next section
"""
from __future__ import annotations

import numpy as np

SR = 44_100
RNG = np.random.default_rng(7)


def _t(sec: float) -> np.ndarray:
    return np.arange(int(sec * SR)) / SR


def _band(x: np.ndarray, lo: float | None = None, hi: float | None = None) -> np.ndarray:
    """FFT band filter with soft edges."""
    n = len(x)
    f = np.fft.rfftfreq(n, 1 / SR)
    spec = np.fft.rfft(x)
    gain = np.ones_like(f)
    if lo:
        gain *= 1 / (1 + (lo / np.maximum(f, 1)) ** 4)
    if hi:
        gain *= 1 / (1 + (f / hi) ** 4)
    return np.fft.irfft(spec * gain, n)


def _square(freq: float, t: np.ndarray) -> np.ndarray:
    return np.sign(np.sin(2 * np.pi * freq * t))


# ---------------------------------------------------------------- instruments
def kick(dur: float = 0.45) -> np.ndarray:
    t = _t(dur)
    f = 42 + 120 * np.exp(-t * 32)
    ph = 2 * np.pi * np.cumsum(f) / SR
    x = np.sin(ph) * np.exp(-t * 7) + 0.3 * RNG.standard_normal(len(t)) * np.exp(-t * 400)
    return np.tanh(2.2 * x)


def bass808(freq: float, dur: float) -> np.ndarray:
    t = _t(dur)
    f = freq * (1 + 0.6 * np.exp(-t * 40))                      # the 808 "drop" into the note
    ph = 2 * np.pi * np.cumsum(f) / SR
    env = np.minimum(1, t / 0.004) * np.exp(-t * 1.4)
    x = np.sin(ph) * env
    x = np.tanh(3.5 * x) * 0.7                                   # distortion: audible on phones
    fade = np.minimum(1, (dur - t) / 0.02)
    return x * fade


def clap() -> np.ndarray:
    t = _t(0.35)
    n = RNG.standard_normal(len(t))
    env = np.zeros_like(t)
    for k, d in enumerate((0.0, 0.011, 0.022)):
        env += (t >= d) * np.exp(-(t - d).clip(0) * (180 if k < 2 else 14))
    x = _band(n * env, 900, 3500)
    return x / (np.abs(x).max() + 1e-9)


def hat(open_: bool = False) -> np.ndarray:
    t = _t(0.18 if open_ else 0.05)
    x = _band(RNG.standard_normal(len(t)), 7000, None) * np.exp(-t * (18 if open_ else 70))
    return x / (np.abs(x).max() + 1e-9)


def cowbell(freq: float, dur: float = 0.32) -> np.ndarray:
    t = _t(dur)
    x = 0.5 * _square(freq, t) + 0.5 * _square(freq * 1.4836, t)
    x = _band(x, freq * 0.9, freq * 4.5)
    env = np.minimum(1, t / 0.002) * (0.75 * np.exp(-t * 16) + 0.25 * np.exp(-t * 4))
    x = np.tanh(1.8 * x * env)
    return x / (np.abs(x).max() + 1e-9)


def thud() -> np.ndarray:
    t = _t(2.2)
    f = 34 + 70 * np.exp(-t * 18)
    x = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 1.6)
    return np.tanh(2.5 * x)


def riser(dur: float) -> np.ndarray:
    t = _t(dur)
    sweep = np.sin(2 * np.pi * np.cumsum(220 + 1800 * (t / dur) ** 2) / SR)
    noise = _band(RNG.standard_normal(len(t)), 2000, None)
    return ((t / dur) ** 2) * (0.5 * sweep + 0.5 * noise / (np.abs(noise).max() + 1e-9))


# ---------------------------------------------------------------- arrangement
NOTE = lambda midi: 440.0 * 2 ** ((midi - 69) / 12)   # noqa: E731
# F minor: cowbell riff over 2 bars of 16 steps (None = rest); bass roots per bar
RIFF = [77, None, 77, 80, None, 77, None, 84, None, 77, None, 80, 79, None, 77, 75,
        77, None, 77, 80, None, 84, None, 82, None, 80, None, 77, 75, None, 73, None]
BASS_ROOTS = [29, 29, 25, 27]          # F1 F1 Db1 Eb1 (one per bar)
KICKS = (0, 6, 10)
CLAPS = (4, 12)


def _place(buf: np.ndarray, x: np.ndarray, at: float, gain: float = 1.0) -> None:
    i = int(at * SR)
    if i >= len(buf) or i < 0:
        return
    n = min(len(x), len(buf) - i)
    buf[i:i + n] += gain * x[:n]


def render(seconds: float, sections: list[tuple[float, float, str]], bpm: float = 132) -> np.ndarray:
    """-> stereo float32 (n, 2) at SR."""
    n = int(seconds * SR)
    step = 60 / bpm / 4
    drums, bass, melo, hats = (np.zeros(n) for _ in range(4))
    k, cl = kick(), clap()
    hc, ho = hat(), hat(True)
    bells = {m: cowbell(NOTE(m)) for m in set(x for x in RIFF if x)}
    steps = int(seconds / step) + 1
    for s in range(steps):
        at = s * step
        pos = s % 16
        bar = s // 16
        if pos in KICKS:
            _place(drums, k, at, 1.0)
        if pos in CLAPS:
            _place(drums, cl, at, 0.85)
        if pos % 2 == 0:
            _place(hats, hc, at, 0.5)
        if pos in (14, 15) and bar % 2 == 1:                     # hi-hat roll
            for r in range(3):
                _place(hats, hc, at + r * step / 3, 0.4)
        if pos == 0:
            _place(hats, ho, at + 8 * step, 0.3)
            root = BASS_ROOTS[bar % len(BASS_ROOTS)]
            _place(bass, bass808(NOTE(root + 12), 16 * step), at, 0.6)
        m = RIFF[s % 32]
        if m:
            _place(melo, bells[m], at, 0.6)
    # sidechain pump: everything but the kick ducks after each kick
    pump = np.ones(n)
    for s in range(steps):
        if s % 16 in KICKS:
            i = int(s * step * SR)
            ln = min(int(0.16 * SR), n - i)
            if ln > 0:
                pump[i:i + ln] = np.minimum(pump[i:i + ln], 0.45 + 0.55 * np.linspace(0, 1, ln))
    left = drums + pump * (bass + melo + 0.8 * hats)
    right = drums + pump * (bass + 0.85 * melo + 1.1 * hats)
    d = int(0.18 * SR)                                          # cowbell slapback to the right
    right[d:] += 0.25 * pump[d:] * melo[:-d]
    full = np.stack([left, right], axis=1)
    muffled = np.stack([_band(left, None, 700), _band(right, None, 700)], axis=1)
    out = np.zeros_like(full)
    for a, b, mode in sections:
        i, j = int(a * SR), min(n, int(b * SR))
        if j <= i:
            continue
        if mode == "full":
            out[i:j] = full[i:j]
        elif mode == "filtered":
            w = np.linspace(0, 1, j - i)[:, None]
            out[i:j] = (1 - w) * full[i:j] + w * muffled[i:j]
        elif mode == "stop":
            th = thud()
            ln = min(len(th), j - i)
            out[i:i + ln] += 0.9 * th[:ln, None]
        elif mode == "quiet":
            dur = b - a
            tt, gap = 0.0, 0.5
            hc_soft = hat() * 0.35
            while tt < dur:
                _place(out[:, 0], hc_soft, a + tt)
                _place(out[:, 1], hc_soft, a + tt + 0.01)
                tt += gap
                gap = max(0.09, gap * 0.82)
            out[i:j] += 0.25 * muffled[i:j] * np.linspace(0, 1, j - i)[:, None]
        elif mode == "riser":
            r = riser(b - a)
            ln = min(len(r), j - i)
            out[i:i + ln] += 0.6 * r[:ln, None]
    # soft fades at every section edge to avoid clicks
    for a, _, _ in sections:
        i = int(a * SR)
        f = min(int(0.008 * SR), n - i)
        if 0 < i and f > 0:
            out[i:i + f] *= np.linspace(0, 1, f)[:, None]
    out = np.tanh(1.3 * out)
    return (out / (np.abs(out).max() + 1e-9) * 0.89).astype(np.float32)
