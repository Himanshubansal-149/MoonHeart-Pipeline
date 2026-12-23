"""Narrator: our Short's voice-over, performed with feeling, timed line by line.

Code only (no Claude). Picks a voice from the owner-approved roster (brand/voices.json) by the Short's gender
and mood, speaks the whole script in ONE Gemini request (each line with its own style direction), then cuts
the recording at its pauses so every line, and every word for captions, has a time. If Gemini's free
allowance is used up it tries the next Gemini model, then the voice's Microsoft backup.
The lines are re-joined with the Remaker's pauses, and the scenes are re-timed to the real voice.
Output: data/production/<original id>/voice.wav + voice.json.
"""
from __future__ import annotations

import json
import re
import wave
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np

from ..agents.base import AgentFailed, atomic_write
from ..media import align as al
from ..media import edge_voice as ev
from ..media import gemini_voice as gv
from . import remaker

SR = 24_000
ENERGETIC = {"excitement", "joy", "playful", "triumph", "urgency", "shock"}
PERSONA = {
    "high": gv.UPBEAT,
    "warm": ("a warm, friendly space storyteller in a good mood: clear, smiling and full of wonder, "
             "happy to share something amazing; never flat, every line performed with feeling"),
}
MIN_SCENE_S = 1.0
MAX_TOTAL_S = 60.0
MIN_HEARD = 0.75          # share of script words the recogniser must hear, or the take is rejected


def production_dir(root: Path, vid: str) -> Path:
    return root / "data" / "production" / vid


def roster(root: Path) -> dict:
    return json.loads((root / "brand" / "voices.json").read_text(encoding="utf-8"))


def choose_voice(ros: dict, gender: str, mood: str) -> dict:
    energy = "high" if mood in ENERGETIC else "warm"
    gem = [v for v in ros["voices"] if v["provider"] == "gemini"]
    for pick in ([v for v in gem if v["gender"] == gender and v["energy"] == energy],
                 [v for v in gem if v["gender"] == gender], gem):
        if pick:
            return pick[0]
    raise AgentFailed("narrator: no Gemini voice in brand/voices.json")


# ---------------------------------------------------------------- free-allowance bookkeeping
def _usage_path(root: Path) -> Path:
    return root / "data" / "voice_usage.json"


def _pacific_midnight(now: datetime) -> datetime:
    """Google resets free daily quotas at midnight Pacific time (UTC-8; -7 in summer: use -7 to be safe)."""
    pt = now.astimezone(timezone(timedelta(hours=-7)))
    nxt = (pt + timedelta(days=1)).replace(hour=0, minute=5, second=0, microsecond=0)
    return nxt.astimezone(timezone.utc)


def exhausted(root: Path, model: str, now: datetime) -> bool:
    try:
        until = json.loads(_usage_path(root).read_text(encoding="utf-8")).get(model)
    except (OSError, ValueError):
        return False
    return bool(until) and now < datetime.fromisoformat(until)


def mark_exhausted(root: Path, model: str, now: datetime) -> None:
    p = _usage_path(root)
    try:
        d = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        d = {}
    d[model] = _pacific_midnight(now).isoformat()
    p.parent.mkdir(parents=True, exist_ok=True)
    atomic_write(p, json.dumps(d, indent=1))


# ---------------------------------------------------------------- cutting a recording into lines
def _frames(audio: np.ndarray, hop: int) -> np.ndarray:
    n = len(audio) // hop
    return np.sqrt((audio[: n * hop].reshape(n, hop) ** 2).mean(axis=1) + 1e-12)


def split_lines(audio: np.ndarray, texts: list[str], sr: int = SR) -> tuple[list[tuple[float, float]], str]:
    """Cut one recording of len(texts) lines at its pauses -> [(start_s, end_s)] per line, method."""
    hop = int(0.01 * sr)
    rms = _frames(audio, hop)
    voiced = rms[rms > 1e-3]
    if voiced.size == 0:
        raise AgentFailed("narrator: the recording is silent")
    thr = max(0.008, 0.12 * float(np.median(voiced)))
    loud = rms > thr
    idx = np.flatnonzero(loud)
    first, last = int(idx[0]), int(idx[-1]) + 1
    # silent runs strictly inside the speech
    runs, i = [], first
    while i < last:
        if not loud[i]:
            j = i
            while j < last and not loud[j]:
                j += 1
            runs.append((i, j))
            i = j
        else:
            i += 1
    n = len(texts)
    if n == 1:
        return [(first * hop / sr, last * hop / sr)], "single"
    weights = np.array([max(1, len(re.sub(r"\W", "", t))) for t in texts], dtype=float)
    expected = first + (last - first) * np.cumsum(weights)[:-1] / weights.sum()

    def cuts_to_spans(cuts: list[tuple[int, int]]) -> list[tuple[float, float]]:
        starts = [first] + [b for _, b in cuts]
        ends = [a for a, _ in cuts] + [last]
        return [(s * hop / sr, e * hop / sr) for s, e in zip(starts, ends)]

    def plausible(spans: list[tuple[float, float]]) -> bool:
        rate = weights.sum() / sum(e - s for s, e in spans)
        return all(e - s > 0.2 and 0.4 < (w / (e - s)) / rate < 2.5 for (s, e), w in zip(spans, weights))

    gaps = [r for r in runs if r[1] - r[0] >= 12]                  # pauses of 120 ms or more
    if len(gaps) >= n - 1:
        longest = sorted(sorted(gaps, key=lambda r: r[1] - r[0], reverse=True)[: n - 1])
        spans = cuts_to_spans(longest)
        if plausible(spans):
            return spans, "pauses"
        chosen, pool = [], list(gaps)                              # nearest pause to each expected cut, in order
        for e in expected:
            after = [g for g in pool if not chosen or g[0] > chosen[-1][1]]
            if not after:
                break
            g = min(after, key=lambda r: abs((r[0] + r[1]) / 2 - e) - 0.5 * (r[1] - r[0]))
            chosen.append(g)
            pool.remove(g)
        if len(chosen) == n - 1:
            spans = cuts_to_spans(chosen)
            if plausible(spans):
                return spans, "pauses-nearest"
    cuts = [(int(e), int(e)) for e in expected]                    # last resort: by length of text
    return cuts_to_spans(cuts), "proportional"


def word_times(text: str, start: float, end: float) -> list[dict]:
    words = text.split()
    w = np.array([len(x) + 1.5 for x in words], dtype=float)
    edges = start + (end - start) * np.concatenate([[0], np.cumsum(w) / w.sum()])
    return [{"w": x, "start_s": round(float(a), 2), "end_s": round(float(b), 2)}
            for x, a, b in zip(words, edges[:-1], edges[1:])]


def write_wav(path: Path, audio: np.ndarray, sr: int = SR) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    pcm = (np.clip(audio, -1, 1) * 32767).astype(np.int16)
    tmp = path.with_suffix(".tmp.wav")
    with wave.open(str(tmp), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(pcm.tobytes())
    tmp.replace(path)


# ---------------------------------------------------------------- the agent
class Narrator:
    name = "narrator"

    def run_on(self, root: Path, key: str | None, video_id: str | None = None, force: bool = False,
               now: datetime | None = None) -> dict:
        now = now or datetime.now(timezone.utc)
        r = self._remake(root, video_id)
        vid = r["based_on"]
        d = production_dir(root, vid)
        if not force and (d / "voice.json").exists():
            return json.loads((d / "voice.json").read_text(encoding="utf-8"))
        if r.get("voice_over") is False:
            return self.silent(d, r, now)
        ros = roster(root)
        by_id = {v["id"]: v for v in ros["voices"]}
        mood = r["voice"]["overall_emotion"]
        voice = choose_voice(ros, r["voice"]["gender"], mood)
        persona = PERSONA["high" if mood in ENERGETIC else "warm"]
        spoken = [s for s in r["scenes"] if s["narration"].strip()]
        if not spoken:
            raise AgentFailed("narrator: the script has no spoken lines")
        lines = [{"text": s["narration"], **s["delivery"]} for s in spoken]
        texts = [ln["text"] for ln in lines]
        notes: list[str] = []
        clips: list[np.ndarray] | None = None
        clip_words: list[list[tuple[str, float, float]]] | None = None
        used_share: float | None = None
        used = {}
        for model in ros["gemini_models"]:
            if not key:
                notes.append("no Gemini key; using the Microsoft backup")
                break
            if exhausted(root, model, now):
                notes.append(f"{model}: free allowance already used up today")
                continue
            try:
                audio = gv.speak(lines, voice["name"], key, model=model, persona=persona)
            except gv.VoiceLimit:
                mark_exhausted(root, model, now)
                notes.append(f"{model}: free allowance used up")
                continue
            except gv.VoiceError as e:
                notes.append(f"{model}: {e}")
                continue
            total_raw = len(audio) / SR
            raw_words = None
            try:
                ws, heard_share = al.align(texts, al.hear(root, audio, SR), total_raw)
                if heard_share < MIN_HEARD:
                    notes.append(f"{model}: the voice did not clearly say the script "
                                 f"({heard_share:.0%} of words heard); trying the next option")
                    continue
                spans, method, raw_words = al.line_spans(ws, len(texts)), "speech-recogniser", ws
            except al.AlignError as e:
                notes.append(f"word timing fell back to pauses: {e}")
                spans, method = split_lines(audio, texts)
                if method == "proportional":
                    notes.append("could not find clear pauses between lines; line times are estimates")
            bounds = []
            for i, (a, b) in enumerate(spans):
                lo = spans[i - 1][1] if i else 0.0
                hi = spans[i + 1][0] if i + 1 < len(spans) else total_raw
                bounds.append((max(lo, a - 0.08), min(hi, b + 0.15)))
            clips = [audio[int(a * SR): int(b * SR)] for a, b in bounds]
            if raw_words is not None:
                clip_words = [[(w.text, w.start_s - bounds[i][0], w.end_s - bounds[i][0])
                               for w in raw_words if w.line == i] for i in range(len(texts))]
                used_share = heard_share
            used = {"provider": "gemini", "voice": voice["id"], "voice_name": voice["name"], "model": model,
                    "persona": persona, "split": method}
            break
        if clips is None:
            backup = by_id[voice["backup"]]
            clips = []
            for ln in lines:
                a, _ = ev.speak([{**ln, "pause_after_s": 0}], backup["name"])
                clips.append(a)
            used = {"provider": "microsoft", "voice": backup["id"], "voice_name": backup["name"], "model": "edge",
                    "persona": "speed, pitch and loudness per line", "split": "per-line"}
        if clip_words is None:
            clip_words, shares = [], []
            for c, text in zip(clips, texts):
                try:
                    ws, share = al.align([text], al.hear(root, c, SR), len(c) / SR)
                    clip_words.append([(w.text, w.start_s, w.end_s) for w in ws])
                    shares.append(share)
                except al.AlignError:
                    clip_words.append([(w["w"], w["start_s"], w["end_s"]) for w in word_times(text, 0, len(c) / SR)])
            used_share = sum(shares) / len(shares) if shares else None
        # re-join with the Remaker's pauses; re-time every scene to the real voice
        out, scenes, words, t = [], [], [], 0.0
        clip_of = {s["n"]: c for s, c in zip(spoken, clips)}
        words_of = {s["n"]: cw for s, cw in zip(spoken, clip_words)}
        for s in r["scenes"]:
            start = t
            c = clip_of.get(s["n"])
            if c is not None:
                out.append(c)
                t += len(c) / SR
                line_end = t
                gap = max(0.15, float(s["delivery"].get("pause_after_s", 0.3)))
                tail = max(gap, MIN_SCENE_S - (t - start))
                out.append(np.zeros(int(tail * SR), np.float32))
                t += tail
                words.append({"scene": s["n"], "text": s["narration"], "start_s": round(start, 2),
                              "end_s": round(line_end, 2),
                              "words": [{"w": w, "start_s": round(start + a, 2), "end_s": round(start + b, 2)}
                                        for w, a, b in words_of[s["n"]]]})
            else:
                dur = max(MIN_SCENE_S, s["end_s"] - s["start_s"])
                out.append(np.zeros(int(dur * SR), np.float32))
                t += dur
            scenes.append({"n": s["n"], "start_s": round(start, 2), "end_s": round(t, 2)})
        audio = np.concatenate(out)
        peak = float(np.abs(audio).max())
        if peak > 0:
            audio = audio * (0.89 / peak)                          # leave headroom; loudness is set at the mix
        total = round(len(audio) / SR, 2)
        if total > MAX_TOTAL_S:
            raise AgentFailed(f"narrator: the voice-over is {total:g} s; a Short must be at most {MAX_TOTAL_S:g} s. "
                              "The Remaker needs to shorten the script")
        hook = scenes[0]["end_s"] - scenes[0]["start_s"]
        if hook > 4.0:
            notes.append(f"the hook takes {hook:.1f} s to say (aim for at most 3.5 s)")
        write_wav(d / "voice.wav", audio)
        result = {"at": now.strftime("%Y-%m-%dT%H:%M:%SZ"), "based_on": vid, "title": r["title"], **used,
                  "mood": mood, "words_heard": None if used_share is None else round(used_share, 3), "seconds": total, "planned_seconds": r["seconds"], "scenes": scenes,
                  "lines": words, "notes": notes, "audio": "voice.wav"}
        atomic_write(d / "voice.json", json.dumps(result, indent=2, ensure_ascii=False))
        return result

    @staticmethod
    def silent(d: Path, r: dict, now: datetime) -> dict:
        """No-voice Short: a silent track as long as the script, and the on-screen text timed scene by scene (the
        Editor shows it as captions and the Reviewer checks it like speech). Uses no voice allowance."""
        scenes, lines = [], []
        for s in r["scenes"]:
            a, b = float(s["start_s"]), float(s["end_s"])
            scenes.append({"n": s["n"], "start_s": round(a, 2), "end_s": round(b, 2)})
            text = s["on_screen_text"].strip()
            if text:
                lines.append({"scene": s["n"], "text": text, "start_s": round(a + 0.1, 2), "end_s": round(b - 0.25, 2),
                              "words": word_times(text, a + 0.1, b - 0.25)})
        total = round(float(r["scenes"][-1]["end_s"]), 2)
        if total > MAX_TOTAL_S:
            raise AgentFailed(f"narrator: the Short is {total:g} s; at most {MAX_TOTAL_S:g} s")
        d.mkdir(parents=True, exist_ok=True)
        write_wav(d / "voice.wav", np.zeros(int(total * SR), np.float32))
        result = {"at": now.strftime("%Y-%m-%dT%H:%M:%SZ"), "based_on": r["based_on"], "title": r["title"],
                  "provider": "none", "voice": None, "voice_name": "no voice (on-screen text only)", "model": None,
                  "persona": None, "split": "script timing", "mood": r["voice"]["overall_emotion"],
                  "words_heard": None, "seconds": total, "planned_seconds": r["seconds"], "scenes": scenes,
                  "lines": lines, "notes": ["no voice: the on-screen text tells the story"], "audio": "voice.wav"}
        atomic_write(d / "voice.json", json.dumps(result, indent=2, ensure_ascii=False))
        return result

    @staticmethod
    def _remake(root: Path, video_id: str | None) -> dict:
        if video_id:
            p = remaker.remakes_dir(root) / video_id / "remake.json"
            if not p.exists():
                raise AgentFailed(f"narrator: there is no script for {video_id} yet")
            return json.loads(p.read_text(encoding="utf-8"))
        r = remaker.latest(root)
        if r is None:
            raise AgentFailed("narrator: the Remaker has not written a Short yet")
        return r


def latest(root: Path, vid: str) -> dict | None:
    try:
        return json.loads((production_dir(root, vid) / "voice.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None

