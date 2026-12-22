"""Captions from the narration text and its audio.

The TTS gives no word timings, so: split the narration into sentences, place sentence boundaries at the
real pauses in the audio (nearest pause to a length-proportional estimate), then split each sentence into
caption chunks of at most 2 lines x 42 characters, timed by character share.
"""
from __future__ import annotations

import re

import numpy as np

MAX_LINE = 42
SENT_SPLIT = re.compile(r"(?<=[.!?।])\s+")


def sentences(text: str) -> list[str]:
    return [s.strip() for s in SENT_SPLIT.split(text.strip()) if s.strip()]


def chunk(sentence: str, max_chars: int = 2 * MAX_LINE) -> list[str]:
    """Split a long sentence at commas or word boundaries into pieces that fit two caption lines."""
    if len(sentence) <= max_chars:
        return [sentence]
    words, out, cur = sentence.split(), [], ""
    for w in words:
        trial = (cur + " " + w).strip()
        if len(trial) > max_chars and cur:
            out.append(cur)
            cur = w
        else:
            cur = trial
        if cur.endswith((",", ";", ":")) and len(cur) > max_chars * 0.55:
            out.append(cur)
            cur = ""
    if cur:
        out.append(cur)
    return out


def two_lines(text: str) -> str:
    if len(text) <= MAX_LINE:
        return text
    words = text.split()
    best, best_diff = text, 10 ** 9
    for i in range(1, len(words)):
        a, b = " ".join(words[:i]), " ".join(words[i:])
        if len(a) <= MAX_LINE + 6 and abs(len(a) - len(b)) < best_diff:
            best, best_diff = a + "\n" + b, abs(len(a) - len(b))
    return best


def pauses(audio: np.ndarray, sr: int, min_gap: float = 0.16) -> tuple[list[float], float, float]:
    """Midpoints of silent stretches, plus where speech starts and ends."""
    hop = int(sr * 0.02)
    if len(audio) < hop * 3:
        return [], 0.0, len(audio) / sr
    frames = len(audio) // hop
    rms = np.sqrt(np.mean(np.square(audio[: frames * hop].reshape(frames, hop).astype(np.float64)), axis=1))
    quiet = rms < max(1e-4, 0.06 * float(np.percentile(rms, 95)))
    loud = np.flatnonzero(~quiet)
    if not len(loud):
        return [], 0.0, len(audio) / sr
    start, end = loud[0] * 0.02, (loud[-1] + 1) * 0.02
    mids, run = [], None
    for i in range(loud[0], loud[-1] + 1):
        if quiet[i] and run is None:
            run = i
        elif not quiet[i] and run is not None:
            if (i - run) * 0.02 >= min_gap:
                mids.append((run + i) / 2 * 0.02)
            run = None
    return mids, start, end


def time_scene(text: str, audio: np.ndarray, sr: int, offset: float) -> list[tuple[float, float, str]]:
    sents = sentences(text) or [text]
    mids, start, end = pauses(audio, sr)
    span = max(0.5, end - start)
    total = sum(len(s) for s in sents)
    bounds, acc, prev = [start], 0, start
    for s in sents[:-1]:
        acc += len(s)
        est = start + span * acc / total
        near = [m for m in mids if abs(m - est) <= 0.8 and m > prev + 0.3]
        b = min(near, key=lambda m: abs(m - est)) if near else est
        bounds.append(b)
        prev = b
    bounds.append(end)
    cues = []
    for s, a, b in zip(sents, bounds, bounds[1:]):
        parts = chunk(s)
        n = sum(len(p) for p in parts)
        t = a
        for p in parts:
            d = (b - a) * len(p) / n
            cues.append((round(offset + t, 3), round(offset + t + d, 3), two_lines(p)))
            t += d
    return cues


def _ts(t: float, sep: str = ",") -> str:
    ms = int(round(t * 1000))
    h, ms = divmod(ms, 3_600_000)
    m, ms = divmod(ms, 60_000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d}{sep}{ms:03d}"


def srt(cues: list[tuple[float, float, str]]) -> str:
    return "\n".join(f"{i}\n{_ts(a)} --> {_ts(b)}\n{t}\n" for i, (a, b, t) in enumerate(cues, 1))


def ass(cues: list[tuple[float, float, str]], font: str = "Inter") -> str:
    """Burned-in English captions: bold white text on a soft dark box, low in the frame."""
    def ts(t):
        cs = int(round(t * 100))
        h, cs = divmod(cs, 360000)
        m, cs = divmod(cs, 6000)
        s, cs = divmod(cs, 100)
        return f"{h}:{m:02d}:{s:02d}.{cs:02d}"
    head = ("[Script Info]\nScriptType: v4.00+\nPlayResX: 1920\nPlayResY: 1080\nWrapStyle: 2\n\n"
            "[V4+ Styles]\nFormat: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, "
            "Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, "
            "Alignment, MarginL, MarginR, MarginV, Encoding\n"
            f"Style: Cap,{font},54,&H00FFFFFF,&H00FFFFFF,&H40531304,&H96531304,-1,0,0,0,100,100,0,0,3,10,0,2,160,160,64,1\n\n"
            "[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n")
    lines = [f"Dialogue: 0,{ts(a)},{ts(b)},Cap,,0,0,0,,{t.replace(chr(10), chr(92) + 'N').replace('{', '(').replace('}', ')')}"
             for a, b, t in cues]
    return head + "\n".join(lines) + "\n"
