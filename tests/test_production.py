import json
import shutil
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from ytp.agents import voice as voice_agent
from ytp.agents.localise import numbers
from ytp.media import audio, images, tts
from ytp.states import State

from .conftest import script_output
from .test_factcheck import phase2, verdicts
from .test_pipeline import full_script_run, orch

FONT = Path(__file__).resolve().parents[1] / "data" / "fonts" / "Inter.ttf"
pytestmark = pytest.mark.skipif(not FONT.exists(), reason="card font not downloaded (python -m ytp visuals setup)")


WPS = 10   # fast fake speech keeps test videos about a minute long


class FakeVoice:
    """Sine 'speech' with short pauses between sentences; Hindi comes out 30% longer at normal speed."""
    def __init__(self):
        self.calls = []

    def create(self, text, voice, speed, lang):
        self.calls.append((lang, voice, speed, text))
        secs = len(text.split()) / WPS * (1.3 if lang == "hi" else 1.0) / speed
        t = np.arange(int(secs * 24000)) / 24000
        a = (0.3 * np.sin(2 * np.pi * 220 * t)).astype(np.float32)
        a[int(len(a) * 0.4): int(len(a) * 0.4) + 6000] = 0        # a pause, like between sentences
        return a, 24000


@pytest.fixture
def studio(settings, monkeypatch):
    phase2(settings)
    monkeypatch.setattr(audio, "WORDS_PER_SECOND", {"en": WPS, "hi": WPS})
    (settings.root / "data" / "fonts").mkdir(parents=True, exist_ok=True)
    shutil.copy(FONT, settings.root / "data" / "fonts" / "Inter.ttf")
    fake = FakeVoice()
    monkeypatch.setattr(tts, "ENGINE", fake)
    found = []

    def fake_find(source, query, used):
        found.append((source, query))
        return Image.new("RGB", (1600, 900), (30, 40, 120)), {
            "source": source, "id": query, "title": query, "page": f"https://images.nasa.gov/details/{query}",
            "licence": "NASA media: not copyrighted (public domain in the US)", "licence_url": "https://nasa.gov",
            "attribution": f"Image: NASA ({query})", "attribution_required": False}
    monkeypatch.setattr(images, "find", fake_find)

    def quick_normalise(raw, out, sr_out=48000):     # the real FFmpeg pass is tested once, below
        import soundfile as sf
        a, sr = sf.read(str(raw), dtype="float32")
        n = int(len(a) * sr_out / sr)                  # same output rate as the real FFmpeg pass
        a = np.interp(np.arange(n) * sr / sr_out, np.arange(len(a)), a).astype(np.float32)
        sf.write(str(out), a, sr_out, subtype="PCM_16")
        return -14.2
    monkeypatch.setattr(audio, "normalise", quick_normalise)
    return fake, found


def hindi(script: dict, break_numbers=False) -> dict:
    scenes = []
    for s in script["scenes"]:
        nums = numbers(s["narration"])
        if break_numbers and nums:
            nums = [n + "0" for n in nums]
        words = len(s["narration"].split())
        scenes.append({"id": s["id"], "narration_hi": " ".join(["शब्द"] * words + nums)})
    return {"title_hi": "नोट्स से स्लाइड बनाइए", "scenes": scenes,
            "glossary": [{"en": "slide", "hi": "स्लाइड"}], "messages": [], "self_check": []}


def shots(script: dict, bad_number=None) -> dict:
    out = []
    for i, s in enumerate(script["scenes"]):
        secs = round(len(s["narration"].split()) / WPS, 1)
        a, b = round(secs * 0.4, 1), round(secs * 0.3, 1)
        a, b = max(a, 1.5), max(b, 1.5)
        sh = [{"kind": "title_card", "seconds": a, "heading": "How it works", "text": "a quick look"},
              {"kind": "image", "seconds": b, "image_source": "nasa", "image_query": f"galaxy {i}",
               "text": "A spiral galaxy"},
              {"kind": "steps", "seconds": round(secs - a - b, 1), "heading": "The steps",
               "items": ["Write notes", "Pick a theme", "Export"]}]
        if bad_number and i == 0:
            sh[0] = {"kind": "big_number", "seconds": a, "number": bad_number, "text": "of people"}
        out.append({"id": s["id"], "shots": sh})
    return {"scenes": out, "thumbnail": {"texts": ["Slides in seconds", "No design skills"],
                                         "image_source": "nasa", "image_query": "galaxy"},
            "messages": [{"to": "editor", "kind": "handoff", "body": "Slow zoom on images."}], "self_check": []}


def checked_job(settings, db):
    """A job that just passed the fact-check (the voice engine is hidden meanwhile, so it stops there)."""
    s = script_output()
    engine, tts.ENGINE = tts.ENGINE, None
    try:
        job, _, _ = full_script_run(settings, db, [s, verdicts(s)])
    finally:
        tts.ENGINE = engine
    assert job.state == State.CHECKED
    return job, s


def test_male_voice_by_default_female_only_as_backup(settings, db, studio, no_editor):
    fake, _ = studio
    job, s = checked_job(settings, db)
    real = fake.create

    def male_english_breaks(text, voice, speed, lang):          # the male English voice fails a check
        a, sr = real(text, voice, speed, lang)
        return (a * 0 if voice == "am_michael" and "Scene 2" in text else a), sr
    fake.create = male_english_breaks
    o, r = orch(settings, db, [hindi(s), shots(s)])
    o.run(auto_new=False)
    v = json.loads((settings.jobs_dir / job.id / "voice.json").read_text())
    assert v["voices"] == {"en": "af_heart", "hi": "hm_omega"}                 # whole English track redone
    assert {sc["en"]["voice"] for sc in v["scenes"]} == {"af_heart"}
    assert {sc["hi"]["voice"] for sc in v["scenes"]} == {"hm_omega"}
    assert "am_michael failed" in v["fell_back_to_backup_voice"][0]


@pytest.fixture
def no_editor(monkeypatch):
    from ytp.agents.editor import EditorAgent
    monkeypatch.setattr(EditorAgent, "blockers", lambda self, job, ctx: ["video editor (tested separately)"])


def test_translate_narrate_and_design(settings, db, studio, no_editor):
    fake, found = studio
    job, s = checked_job(settings, db)
    voice_agent.choose(settings.root, "en", "af_heart")
    voice_agent.choose(settings.root, "hi", "hf_alpha")
    o, r = orch(settings, db, [hindi(s), shots(s)])
    rep = o.run(auto_new=False)
    jd = settings.jobs_dir / job.id
    assert db.get_job(job.id).state == State.CHECKED
    assert any("video editor (tested separately)" in w for w in rep.waiting)
    assert [x.split(": ")[1].split(" ")[0] for x in rep.progressed] == ["localise", "voice", "visuals"]
    # translator: verified script only, no tools
    assert r.calls[0]["tools"] == [] and "FACT-CHECKED" in r.calls[0]["prompt"]
    # narrator
    v = json.loads((jd / "voice.json").read_text())
    assert v["voices"] == {"en": "af_heart", "hi": "hf_alpha"} and len(v["scenes"]) == 10
    sc = v["scenes"][0]
    assert (jd / sc["en"]["file"]).exists() and (jd / sc["hi"]["file"]).exists()
    assert abs(sc["en"]["lufs"] + 14) < 1.5
    assert sc["hi"]["speed"] == 1.2 and sc["hi"]["seconds"] <= sc["en"]["seconds"] * 1.15   # re-spoken faster
    assert any(c[3].startswith("Scene 1") for c in fake.calls)
    # visual designer: knows narration lengths; every picture made; thumbnails within limits
    assert "narration_seconds" in r.calls[1]["prompt"] and r.calls[1]["tools"] == []
    vis = json.loads((jd / "visuals.json").read_text())
    files = [sh["file"] for scn in vis["scenes"] for sh in scn["shots"]]
    assert len(files) == 30 and all((jd / f).exists() for f in files)
    assert Image.open(jd / files[0]).size == (1920, 1080)
    for t in vis["thumbnails"]:
        im = Image.open(jd / t["file"])
        assert im.size == (1280, 720) and (jd / t["file"]).stat().st_size < 2 * 1024 * 1024
    assert vis["description_credits"] and vis["generated_share"] >= 0.6
    assets = json.loads((jd / "assets.json").read_text())
    assert assets["voice"][0]["licence"] == "Apache-2.0" and assets["voice"][0]["commercial_use"]
    assert any(a.get("licence", "").startswith("NASA") for a in assets["visuals"])
    assert any("Slow zoom" in m.body for m in db.messages_for("editor", job.id))
    # idempotent: nothing runs again
    o2, r2 = orch(settings, db, [])
    o2.run(auto_new=False)
    assert r2.calls == []


def test_translation_must_keep_numbers(settings, db, studio, no_editor):
    job, s = checked_job(settings, db)
    voice_agent.choose(settings.root, "en", "af_heart")
    voice_agent.choose(settings.root, "hi", "hf_alpha")
    o, r = orch(settings, db, [hindi(s, break_numbers=True), hindi(s), shots(s)])
    o.run(auto_new=False)
    assert "numbers must match the English" in r.calls[1]["prompt"]
    assert (settings.jobs_dir / job.id / "visuals.json").exists()


def test_cards_cannot_show_numbers_the_narration_does_not_say(settings, db, studio, no_editor):
    job, s = checked_job(settings, db)
    voice_agent.choose(settings.root, "en", "af_heart")
    voice_agent.choose(settings.root, "hi", "hf_alpha")
    o, r = orch(settings, db, [hindi(s), shots(s, bad_number="99%"), shots(s)])
    o.run(auto_new=False)
    assert "which the narration does not say" in r.calls[2]["prompt"]


def test_real_loudness_normalisation(tmp_path):
    t = np.arange(24000 * 4) / 24000
    audio.write_wav(tmp_path / "raw.wav", (0.05 * np.sin(2 * np.pi * 300 * t)).astype(np.float32), 24000)
    lufs = audio.normalise(tmp_path / "raw.wav", tmp_path / "out.wav")
    assert abs(lufs - audio.TARGET_LUFS) < 1.5 and audio.duration(tmp_path / "out.wav") == pytest.approx(4, abs=0.1)


def test_audio_checks_fail_on_bad_audio():
    with pytest.raises(audio.AudioProblem, match="empty"):
        audio.check(np.zeros(24000, dtype=np.float32), 24000, "hello there", "en")
    with pytest.raises(audio.AudioProblem, match="clipped"):
        audio.check(np.ones(24000 * 5, dtype=np.float32), 24000, "a b c d e f g h i j", "en")
    with pytest.raises(audio.AudioProblem, match="short"):
        audio.check(np.full(2400, 0.2, dtype=np.float32), 24000, " ".join(["w"] * 50), "en")


def test_image_licences_are_filtered(monkeypatch):
    from ytp.signals import http
    def fake(url, ttl_s=0, timeout=0):
        if "images-api" in url:
            return {"collection": {"items": [
                {"data": [{"nasa_id": "ok1", "title": "Nebula", "center": "JPL"}]},
                {"data": [{"nasa_id": "bad1", "title": "Launch", "description": "Photo © Getty Images"}]},
                {"data": [{"nasa_id": "bad2", "title": "NASA insignia", "keywords": ["logo"]}]}]}}
        return {"query": {"pages": {
            "1": {"title": "File:A.jpg", "index": 1, "imageinfo": [{"width": 4000, "thumburl": "https://u/a.jpg",
                  "extmetadata": {"LicenseShortName": {"value": "CC BY-SA 4.0"}, "Artist": {"value": "<a>Jo</a>"}}}]},
            "2": {"title": "File:B.jpg", "index": 2, "imageinfo": [{"width": 4000, "thumburl": "https://u/b.jpg",
                  "extmetadata": {"LicenseShortName": {"value": "CC BY-NC 4.0"}}}]},
            "3": {"title": "File:C.jpg", "index": 3, "imageinfo": [{"width": 4000, "thumburl": "https://u/c.jpg",
                  "extmetadata": {"LicenseShortName": {"value": "Public domain"}}}]},
            "4": {"title": "File:D.jpg", "index": 4, "imageinfo": [{"width": 800, "thumburl": "https://u/d.jpg",
                  "extmetadata": {"LicenseShortName": {"value": "CC0"}}}]}}}}
    monkeypatch.setattr(http, "get_json", fake)
    assert [c["id"] for c in images.nasa("x")] == ["ok1"]
    got = images.commons("x")
    assert [c["id"] for c in got] == ["File:A.jpg", "File:C.jpg"]
    assert got[0]["attribution_required"] and "Jo" in got[0]["attribution"]


def test_dashboard_shows_media_and_voice_samples(settings, db, studio):
    from ytp.dashboard import views
    job, s = checked_job(settings, db)
    vo = views.voices(settings)
    assert len(vo["samples"]) == 6 and vo["chosen"] == {"en": "am_michael", "hi": "hm_omega"}
    assert vo["backup"] == {"en": "af_heart", "hi": "hf_alpha"}
    assert views.voice_sample_file(settings, "../../.env") is None
    with pytest.raises(ValueError):
        views.voice_choose(settings, {"lang": "en", "voice": "nobody"})
    nxt = next(p for p in views.projects(settings, db) if p["key"] == job.id)
    assert not nxt["needs_you"] and "Translator" in nxt["next"]                # nothing waits for the owner
