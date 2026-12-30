"""Our own happy flute tune, synthesised from scratch: no samples, no licences, no copyright claims.

A catchy flute hook in D major (it repeats like a song) with a harmony flute and a bell on top, a bouncy
bassline, kick / clap / hi-hat drums, a plucked arpeggio and a warm pad, with a synthetic room echo. The arrangement follows the Short's story through `sections`:
  calm     - the hook on flute, light plucks, a soft kick
  tension  - the hook stops; low plucks tick faster over a minor chord and a swell
  moving   - the hook again with the full beat and busy plucks
  boom     - a deep hit at its start, then silence
  ending   - the hook's first and last bars, slowing to rest on D
"""
from __future__ import annotations

import numpy as np

SR = 44_100
RNG = np.random.default_rng(11)
BPM = 100
BEAT = 60 / BPM

# the hook: (midi note, beats), 4 bars of 4 beats in D major
HOOK = [(66, .5), (69, .5), (74, 1), (69, .5), (66, .5), (64, 1),
        (62, .5), (64, .5), (66, .5), (69, .5), (71, 1.5), (69, .5),
        (67, .5), (66, .5), (64, 1), (62, .5), (64, .5), (66, 1),
        (64, .5), (62, .5), (59, 1), (62, 2)]
ENDING = [(66, .5), (69, .5), (74, 1), (69, 1), (64, .5), (62, .5), (59, 1), (62, 3)]
# one chord a bar: D, Bm, G, A (bright and hopeful); tension sits on B minor
CHORDS = [[50, 54, 57], [47, 50, 54], [43, 47, 50], [45, 49, 52]]
TENSION = [47, 50, 54]


def hz(m: float) -> float:
    return 440.0 * 2 ** ((m - 69) / 12)


def _lowpass(x: np.ndarray, cut: float) -> np.ndarray:
    f = np.fft.rfft(x)
    fr = np.fft.rfftfreq(len(x), 1 / SR)
    f *= 1 / (1 + (fr / cut) ** 4)
    return np.fft.irfft(f, len(x))


def flute_note(m: int, dur: float) -> np.ndarray:
    n = int((dur + 0.25) * SR)
    t = np.arange(n) / SR
    f = hz(m)
    vib = 1 + 0.005 * np.sin(2 * np.pi * 5.5 * t) * np.clip((t - 0.18) / 0.25, 0, 1)   # vibrato on long notes
    ph = 2 * np.pi * f * np.cumsum(vib) / SR
    tone = np.sin(ph) + 0.35 * np.sin(2 * ph) + 0.12 * np.sin(3 * ph) + 0.05 * np.sin(4 * ph)
    breath = _lowpass(RNG.standard_normal(n), f * 3) * 0.05
    chiff = RNG.standard_normal(n) * np.exp(-t * 60) * 0.12                              # the "t" of a tongued note
    env = np.clip(t / 0.03, 0, 1) * np.clip((dur + 0.2 - t) / 0.2, 0, 1)
    return ((tone + breath + chiff) * env).astype(np.float32)


def pluck(m: int, dur: float = 0.6) -> np.ndarray:
    t = np.arange(int(dur * SR)) / SR
    f = hz(m)
    x = sum(np.sin(2 * np.pi * f * k * t) * np.exp(-t * (4 + 3 * k)) / k for k in range(1, 6))
    return (x * np.clip(t / 0.003, 0, 1)).astype(np.float32)


def pad(chord: list[int], dur: float) -> np.ndarray:
    n = int(dur * SR)
    t = np.arange(n) / SR
    x = np.zeros(n)
    for m in chord:
        for det in (-0.07, 0.07):
            x += np.sin(2 * np.pi * hz(m + det) * t) + 0.25 * np.sin(4 * np.pi * hz(m + det) * t)
    env = np.clip(t / 0.4, 0, 1) * np.clip((dur - t) / 0.4, 0, 1)
    return (x * env / (2 * len(chord))).astype(np.float32)


def kick() -> np.ndarray:
    t = np.arange(int(0.35 * SR)) / SR
    f = 50 + 90 * np.exp(-t * 30)
    return (np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 9)).astype(np.float32)


def shaker() -> np.ndarray:
    t = np.arange(int(0.08 * SR)) / SR
    x = RNG.standard_normal(len(t))
    x = x - _lowpass(x, 5000)                                                            # keep only the hiss
    return (x * np.exp(-t * 45) * 0.5).astype(np.float32)


def boom() -> np.ndarray:
    t = np.arange(int(2.5 * SR)) / SR
    f = 55 * np.exp(-t * 0.6)
    return (np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 1.8) * np.clip(t / 0.01, 0, 1)).astype(np.float32)


SCALE = {2, 4, 6, 7, 9, 11, 1}                            # D major pitch classes


def third_below(m: int) -> int:
    """The harmony note: two D-major scale steps below."""
    steps, x = 0, m
    while steps < 2:
        x -= 1
        if x % 12 in SCALE:
            steps += 1
    return x


def bass(m: int, dur: float) -> np.ndarray:
    """A warm round bass: sine plus a soft filtered saw, short pluck then sustain."""
    n = int((dur + 0.08) * SR)
    t = np.arange(n) / SR
    f = hz(m)
    saw = sum(np.sin(2 * np.pi * f * k * t) / k for k in range(1, 8))
    x = np.sin(2 * np.pi * f * t) + 0.35 * _lowpass(saw, 600)
    env = np.clip(t / 0.006, 0, 1) * (0.65 + 0.35 * np.exp(-t * 8)) * np.clip((dur + 0.06 - t) / 0.06, 0, 1)
    return (x * env).astype(np.float32)


def clap() -> np.ndarray:
    t = np.arange(int(0.22 * SR)) / SR
    x = RNG.standard_normal(len(t))
    x = _lowpass(x, 4000) - _lowpass(x, 900)
    bursts = sum(np.exp(-np.clip(t - d, 0, None) * 120) * (t >= d) for d in (0, 0.011, 0.022))
    return (x * (0.6 * bursts / 3 + np.exp(-t * 22)) * 0.9).astype(np.float32)


def bell(m: int) -> np.ndarray:
    t = np.arange(int(1.2 * SR)) / SR
    f = hz(m)
    x = np.sin(2 * np.pi * f * t) + 0.4 * np.sin(2 * np.pi * f * 2.76 * t) * np.exp(-t * 6)
    return (x * np.exp(-t * 3.5) * np.clip(t / 0.002, 0, 1)).astype(np.float32)


def crash() -> np.ndarray:
    t = np.arange(int(2.0 * SR)) / SR
    x = RNG.standard_normal(len(t))
    x = x - _lowpass(x, 3000)
    return (x * np.exp(-t * 2.2) * 0.5).astype(np.float32)


def riser(dur: float) -> np.ndarray:
    t = np.arange(int(dur * SR)) / SR
    x = RNG.standard_normal(len(t))
    out = np.zeros_like(x)
    seg = int(0.05 * SR)
    for i in range(0, len(x), seg):                       # the noise opens up as it rises
        cut = 400 + 7000 * (i / len(x)) ** 2
        out[i:i + seg] = _lowpass(x[i:i + seg + 0], cut)[:len(out[i:i + seg])]
    return (out * (t / dur) ** 2 * 0.6).astype(np.float32)


def swell(dur: float) -> np.ndarray:
    t = np.arange(int(dur * SR)) / SR
    x = _lowpass(RNG.standard_normal(len(t)), 1800) * (t / dur) ** 2
    return (x * 0.25).astype(np.float32)


def _place(buf: np.ndarray, x: np.ndarray, at: float, gain: float = 1.0) -> None:
    i = int(at * SR)
    if i >= len(buf) or i < 0:
        return
    ln = min(len(x), len(buf) - i)
    buf[i:i + ln] += gain * x[:ln]


def room(x: np.ndarray, seconds: float = 1.6, mix: float = 0.28) -> np.ndarray:
    """A soft echo: convolution with decaying noise (FFT, fast)."""
    n = int(seconds * SR)
    ir = _lowpass(RNG.standard_normal(n) * np.exp(-np.arange(n) / SR * 3.5), 4000)
    ir /= np.sqrt((ir ** 2).sum())
    size = 1 << int(np.ceil(np.log2(len(x) + n)))
    wet = np.fft.irfft(np.fft.rfft(x, size) * np.fft.rfft(ir, size), size)[:len(x)]
    return (1 - mix) * x + mix * wet * 0.6


def _melody(buf, notes, a, b, gain=0.75, harmony=None, sparkle=None):
    at = a
    while at < b - 0.2:                                   # the hook repeats until the section ends
        for m, beats in notes:
            dur = beats * BEAT
            if at + dur > b + 0.3:
                return
            _place(buf, flute_note(m, dur * 0.92), at, gain)
            if harmony is not None:
                _place(harmony, flute_note(third_below(m), dur * 0.92), at, gain * 0.5)
            if sparkle is not None and beats >= 1:
                _place(sparkle, bell(m + 12), at, 0.22)
            at += dur


def render(seconds: float, sections: list[tuple[float, float, str]]) -> np.ndarray:
    """-> stereo float32 (n, 2) at SR."""
    n = int(seconds * SR)
    mel, har, plk, drm, bed, low = (np.zeros(n, np.float32) for _ in range(6))
    bar = 4 * BEAT
    for a, b, mode in sections:
        if mode == "boom":
            _place(drm, boom(), a, 1.3)
            continue
        if mode in ("calm", "moving", "ending"):
            busy = mode == "moving"
            _melody(mel, ENDING if mode == "ending" else HOOK, a + 0.05, b,
                    harmony=har if busy else None, sparkle=har if mode != "ending" else None)
            k, t = 0, a
            while t < b - 0.1:
                ch = CHORDS[k % 4] if mode != "ending" else CHORDS[0]
                _place(bed, pad(ch, bar + 0.3), t, 0.45)
                arp = [ch[0] + 12, ch[1] + 12, ch[2] + 12, ch[1] + 12]
                per = 8 if mode == "moving" else 4                               # busier plucks while things fall
                for s in range(per):
                    _place(plk, pluck(arp[s % 4]), t + s * bar / per, 0.32)
                root = ch[0] - 12 if ch[0] >= 45 else ch[0]
                if mode == "ending":
                    _place(low, bass(root, bar), t, 0.8)
                else:                                                            # bouncy bassline
                    for at_b, step, dur_b in ((0, 0, 1.5), (1.5, 0, .5), (2, 12, 1), (3, 7, 1)):
                        _place(low, bass(root + step, dur_b * BEAT * 0.9), t + at_b * BEAT, 0.8)
                for s in range(4):
                    if mode != "ending" and s in (0, 2):
                        _place(drm, kick(), t + s * BEAT, 0.9 if busy else 0.6)
                    if mode != "ending" and s in (1, 3):
                        _place(drm, clap(), t + s * BEAT, 0.55 if busy else 0.3)
                    if mode != "ending":
                        _place(drm, shaker(), t + s * BEAT + BEAT / 2, 0.4 if busy else 0.25)
                        if busy:
                            _place(drm, shaker(), t + s * BEAT, 0.2)
                t += bar
                k += 1
        elif mode == "tension":
            _place(bed, pad(TENSION, b - a + 0.3), a, 0.6)
            _place(bed, swell(b - a), a, 1.0)
            _place(drm, riser(1.0), b - 1.0, 1.0)                               # whoosh into the drop
            _place(drm, crash(), b, 0.8)
            tb, gap = a, 2 * BEAT
            while tb < b - 0.05:                                                 # low bass pulse that speeds up
                _place(low, bass(TENSION[0] - 12, min(gap, 0.5) * 0.85), tb, 0.75)
                tb += gap
                gap = max(BEAT / 4, gap * 0.8)
            t, gap = a, BEAT
            while t < b - 0.05:                                                  # ticking plucks speed up
                _place(plk, pluck(TENSION[0], 0.3), t, 0.3)
                t += gap
                gap = max(BEAT / 4, gap * 0.85)
    shift = int(0.012 * SR)
    left = room(mel + 0.9 * har + plk + 0.8 * bed) + drm + low
    right = room(np.concatenate([np.zeros(shift), mel])[:n] + 1.1 * har + 0.85 * plk + 0.8 * bed) + drm + low
    out = np.stack([left, right], axis=1)
    fade = int(1.2 * SR)
    out[-fade:] *= np.linspace(1, 0, fade)[:, None]
    out = np.tanh(1.1 * out / (np.abs(out).max() + 1e-9))
    return (out / (np.abs(out).max() + 1e-9) * 0.89).astype(np.float32)
