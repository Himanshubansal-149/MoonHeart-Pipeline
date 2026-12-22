"""Google Gemini text-to-speech (free tier): the emotional narrator.

One request speaks the whole passage, so the voice flows from line to line like a real narrator. Each line
carries its own style direction, built from the Remaker's delivery (emotion, pace, stressed words), plus
spoken-pause tags. Free-tier limits are small: a quota error raises VoiceLimit so the caller can fall back
to the Microsoft voices.
"""
from __future__ import annotations

import base64
import io
import json
import time
import urllib.error
import urllib.request
import wave

import numpy as np

URL = "https://generativelanguage.googleapis.com/v1beta/interactions"
MODEL = "gemini-3.8-flash-tts"
SR = 24_000
NARRATOR = ("a cinematic space documentary narrator: deep, calm and intimate, full of wonder; "
            "never flat, never rushed, every line performed with feeling")

FEEL = {
    "awe": "quiet awe, almost breathless", "wonder": "gentle wonder", "curiosity": "intrigued, leaning in",
    "suspense": "low suspense, holding back", "tension": "rising tension", "dread": "hushed dread",
    "urgency": "urgent and intense", "calm": "calm and soothing", "warmth": "warm and reassuring",
    "playful": "playful, a hint of a smile", "triumph": "triumphant", "sadness": "soft and sad",
    "shock": "stunned disbelief", "excitement": "bursting with excitement, big energy",
    "joy": "happy and delighted, smiling while speaking",
}
UPBEAT = ("an upbeat, happy space-facts host: bright, energetic and genuinely excited, smiling while talking; "
          "never flat, every line performed with feeling")
PACE = {"slow": "slow", "medium": "measured", "fast": "quick"}


class VoiceError(Exception):
    pass


class VoiceLimit(VoiceError):
    """The free daily or per-minute allowance is used up."""


def style(line: dict, persona: str = NARRATOR) -> str:
    s = f"{FEEL.get(line.get('emotion', ''), line.get('emotion', 'natural'))}, {PACE.get(line.get('pace', 'medium'), 'measured')} pace"
    if line.get("emphasis"):
        s += ", stressing " + ", ".join(f"'{w}'" for w in line["emphasis"])
    return f"{s}; as {persona}"


def passage(lines: list[dict], persona: str = NARRATOR) -> list[dict]:
    items = []
    for ln in lines:
        text = ln["text"].strip()
        if float(ln.get("pause_after_s", 0.3)) >= 0.3:
            text += " <short pause>"
        items.append({"type": "text", "text": text,
                      "annotations": [{"type": "speech_metadata", "style": style(ln, persona)}]})
    return items


def speak(lines: list[dict], voice: str, key: str, model: str = MODEL, timeout: int = 180,
          persona: str = NARRATOR) -> np.ndarray:
    """lines: [{text, emotion, pace, emphasis, pause_after_s}] -> mono float32 audio at SR."""
    if not key:
        raise VoiceError("no Gemini key (GEMINI_API_KEY in .env)")
    body = json.dumps({"model": model, "input": [{"type": "user_input", "content": passage(lines, persona)}],
                       "response_format": {"type": "audio"},
                       "generation_config": {"speech_config": [{"voice": voice}]}}).encode()
    last = ""
    for attempt in range(3):
        req = urllib.request.Request(URL, data=body, headers={"x-goog-api-key": key,
                                                              "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                d = json.load(r)
            break
        except urllib.error.HTTPError as e:
            last = e.read()[:300].decode("utf-8", "replace").replace(key, "***")
            if e.code == 429:
                if "per day" in last.lower() or "daily" in last.lower() or attempt == 2:
                    raise VoiceLimit(f"Gemini free voice allowance used up: {last}") from None
                time.sleep(30 * (attempt + 1))          # per-minute limit: wait and retry
            elif e.code >= 500 and attempt < 2:
                time.sleep(5 * (attempt + 1))
            else:
                raise VoiceError(f"Gemini voice failed (HTTP {e.code}): {last}") from None
        except (urllib.error.URLError, TimeoutError) as e:
            last = str(e)
            if attempt == 2:
                raise VoiceError(f"Gemini voice unreachable: {last}") from None
            time.sleep(5)
    else:
        raise VoiceError(f"Gemini voice failed: {last}")
    chunks = []
    for step in d.get("steps", []):
        for c in step.get("content", []):
            if c.get("type") == "audio":
                chunks.append(_pcm(base64.b64decode(c["data"])))
    if not chunks:
        raise VoiceError("Gemini returned no audio")
    return np.concatenate(chunks)


def _pcm(data: bytes) -> np.ndarray:
    if data[:4] == b"RIFF":
        w = wave.open(io.BytesIO(data))
        if w.getframerate() != SR or w.getsampwidth() != 2:
            raise VoiceError(f"unexpected audio format {w.getframerate()} Hz / {w.getsampwidth() * 8} bit")
        raw = w.readframes(w.getnframes())
        a = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768
        return a.reshape(-1, w.getnchannels()).mean(axis=1) if w.getnchannels() > 1 else a
    return np.frombuffer(data, dtype=np.int16).astype(np.float32) / 32768
