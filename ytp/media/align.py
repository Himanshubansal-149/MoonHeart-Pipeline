"""Word timings for our own narration: a small local speech recogniser listens and we match it to the script.

faster-whisper "base.en" (about 150 MB, CPU, int8, a few hundred MB of memory), downloaded once into
data/models/whisper. Used to cut a recording into lines, to time every word for captions, and to check the
voice actually said the script (match ratio).
"""
from __future__ import annotations

import difflib
import os
import re
from dataclasses import dataclass
from pathlib import Path

import numpy as np

MODEL = "base.en"
_model = None


class AlignError(Exception):
    pass


@dataclass
class Word:
    text: str          # the script's word, as written
    line: int          # which line of the script it belongs to
    start_s: float
    end_s: float
    heard: bool        # matched by the recogniser (False = time interpolated)


def _load(root: Path):
    global _model
    if _model is None:
        os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")
        os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")
        try:
            from faster_whisper import WhisperModel
            d = root / "data" / "models" / "whisper"
            _model = WhisperModel(MODEL, device="cpu", compute_type="int8", download_root=str(d))
        except Exception as e:  # noqa: BLE001 - missing package, no network on first use, ...
            raise AlignError(f"speech recogniser unavailable: {e}") from e
    return _model


def norm(w: str) -> str:
    return re.sub(r"[^a-z0-9']", "", w.lower().replace("’", "'"))


def _to16k(audio: np.ndarray, sr: int) -> np.ndarray:
    if sr == 16_000:
        return audio.astype(np.float32)
    n = int(len(audio) * 16_000 / sr)
    return np.interp(np.linspace(0, len(audio) - 1, n), np.arange(len(audio)), audio).astype(np.float32)


def hear(root: Path, audio: np.ndarray, sr: int) -> list[tuple[str, float, float]]:
    m = _load(root)
    try:
        segs, _ = m.transcribe(_to16k(audio, sr), language="en", word_timestamps=True, beam_size=5,
                               condition_on_previous_text=False)
        return [(w.word.strip(), float(w.start), float(w.end)) for s in segs for w in (s.words or [])]
    except Exception as e:  # noqa: BLE001
        raise AlignError(f"speech recogniser failed: {e}") from e


def align(script_lines: list[str], heard: list[tuple[str, float, float]], total_s: float) -> tuple[list[Word], float]:
    """Give every script word a time. Returns (words, share of script words actually heard)."""
    sw = [(w, i) for i, ln in enumerate(script_lines) for w in ln.split()]
    a = [norm(w) for w, _ in sw]
    b = [norm(w) for w, _, _ in heard]
    times: list[tuple[float, float] | None] = [None] * len(sw)
    sm = difflib.SequenceMatcher(a=a, b=b, autojunk=False)
    for blk in sm.get_matching_blocks():
        for k in range(blk.size):
            _, s, e = heard[blk.b + k]
            times[blk.a + k] = (s, e)
    hit = sum(t is not None for t in times)
    # interpolate the words we could not match, between their matched neighbours
    known = [i for i, t in enumerate(times) if t is not None]
    out = []
    for i, (w, ln) in enumerate(sw):
        if times[i] is not None:
            s, e = times[i]
            out.append(Word(w, ln, s, e, True))
            continue
        prev = max((k for k in known if k < i), default=None)
        nxt = min((k for k in known if k > i), default=None)
        lo = times[prev][1] if prev is not None else 0.0
        hi = times[nxt][0] if nxt is not None else total_s
        gap_words = (nxt if nxt is not None else len(sw)) - (prev if prev is not None else -1) - 1
        pos = i - (prev if prev is not None else -1) - 1
        step = max(0.0, hi - lo) / max(1, gap_words)
        out.append(Word(w, ln, lo + pos * step, lo + (pos + 1) * step, False))
    return out, (hit / len(sw) if sw else 1.0)


def line_spans(words: list[Word], n_lines: int) -> list[tuple[float, float]]:
    spans = []
    for i in range(n_lines):
        ws = [w for w in words if w.line == i]
        spans.append((ws[0].start_s, ws[-1].end_s) if ws else (0.0, 0.0))
    return spans
