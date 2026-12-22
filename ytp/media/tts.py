"""Kokoro-82M text-to-speech, run locally with ONNX Runtime (CPU).

Licence: Kokoro-82M weights and kokoro-onnx are Apache-2.0, so commercial use is allowed.
The model files live in data/models/kokoro/ (downloaded once by `python -m ytp voice setup`).
"""
from __future__ import annotations

import json
import re
import urllib.request
from pathlib import Path

import numpy as np

MODEL = "kokoro-v1.0.onnx"
VOICES = "voices-v1.0.bin"
RELEASE = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/"
LICENCE = {"name": "Kokoro-82M v1.0 (hexgrad) via kokoro-onnx", "licence": "Apache-2.0",
           "licence_url": "https://huggingface.co/hexgrad/Kokoro-82M", "commercial_use": True}
LANG = {"en": "en-us", "hi": "hi"}
CANDIDATES = {"en": ["af_heart", "am_michael", "bf_emma"], "hi": ["hf_alpha", "hf_beta", "hm_omega"]}
VOICE_LABEL = {"af_heart": "Heart: warm US female", "am_michael": "Michael: calm US male",
               "bf_emma": "Emma: clear UK female", "hf_alpha": "Alpha: Hindi female", "hf_beta": "Beta: Hindi female",
               "hm_omega": "Omega: Hindi male"}
SAMPLE_TEXT = {
    "en": ("Look up on a clear night and you are looking back in time. The light from some of those stars set out "
           "long before anyone you know was born. Tonight, let's follow one beam of starlight on its journey, and "
           "find out what it can tell us about the place it came from."),
    "hi": ("साफ़ रात में ऊपर देखिए, आप असल में समय में पीछे देख रहे हैं। कुछ तारों की रोशनी तब चली थी, जब आपका कोई "
           "जानने वाला पैदा भी नहीं हुआ था। आज हम रोशनी की एक किरण के सफ़र पर चलेंगे, और जानेंगे कि वह अपने घर "
           "के बारे में हमें क्या बताती है।"),
}
SR = 24000

ENGINE = None   # tests replace this with a fake that has .create(text, voice, speed, lang)


def model_dir(root: Path) -> Path:
    return root / "data" / "models" / "kokoro"


def ready(root: Path) -> bool:
    d = model_dir(root)
    return (d / MODEL).exists() and (d / VOICES).exists()


def setup(root: Path) -> str:
    d = model_dir(root)
    d.mkdir(parents=True, exist_ok=True)
    for f in (MODEL, VOICES):
        if not (d / f).exists():
            tmp = d / (f + ".part")
            urllib.request.urlretrieve(RELEASE + f, tmp)
            tmp.replace(d / f)
    return "voice model ready"


def engine(root: Path):
    global ENGINE
    if ENGINE is None:
        from kokoro_onnx import Kokoro
        d = model_dir(root)
        ENGINE = Kokoro(str(d / MODEL), str(d / VOICES))
    return ENGINE


def synth(root: Path, text: str, voice: str, lang: str, speed: float = 1.0) -> tuple[np.ndarray, int]:
    audio, sr = engine(root).create(text, voice=voice, speed=speed, lang=LANG[lang])
    return np.asarray(audio, dtype=np.float32), int(sr)


# ---------------------------------------------------------------- pronunciation dictionary (owner-editable)
DEFAULT_PRONUNCIATION = {
    "en": {"JWST": "J W S T", "NASA": "Nasa", "ESA": "E S A", "ISRO": "Isro", "km/s": "kilometres per second",
           "km": "kilometres", "°C": " degrees Celsius", "e.g.": "for example", "i.e.": "that is", "vs": "versus"},
    "hi": {"JWST": "जे डब्ल्यू एस टी", "NASA": "नासा", "ISRO": "इसरो", "ESA": "ई एस ए", "km": "किलोमीटर",
           "°C": " डिग्री सेल्सियस"},
}


def pronunciation(root: Path) -> dict:
    p = root / "data" / "pronunciation.json"
    if not p.exists():
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(DEFAULT_PRONUNCIATION, indent=1, ensure_ascii=False), encoding="utf-8")
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except ValueError:
        return DEFAULT_PRONUNCIATION


def speakable(text: str, lang: str, table: dict) -> str:
    for word, say in sorted(table.get(lang, {}).items(), key=lambda kv: -len(kv[0])):
        text = re.sub(rf"(?<![\w]){re.escape(word)}(?![\w])", say, text)
    return re.sub(r"\s+", " ", text).strip()
