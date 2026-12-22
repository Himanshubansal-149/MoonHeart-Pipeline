import json

import numpy as np
import pytest

from ytp.agents import voice as voice_agent
from ytp.media import captions as cap
from ytp.media import render
from ytp.states import State

from .test_pipeline import orch
from .test_production import FONT, checked_job, hindi, shots, studio  # noqa: F401  (fixture)

pytestmark = pytest.mark.skipif(not FONT.exists(), reason="card font not downloaded (python -m ytp visuals setup)")


def ready(settings, db):
    job, s = checked_job(settings, db)
    voice_agent.choose(settings.root, "en", "af_heart")
    voice_agent.choose(settings.root, "hi", "hf_alpha")
    return job, s


def test_editor_renders_the_video_with_captions_and_hindi_track(settings, db, studio):
    job, s = ready(settings, db)
    o, r = orch(settings, db, [hindi(s), shots(s)])
    rep = o.run(auto_new=False)
    assert db.get_job(job.id).state == State.RENDERED, rep
    assert any("editor done -> rendered" in x for x in rep.progressed)
    out = settings.jobs_dir / job.id / "render"
    info = json.loads((out / "render.json").read_text())
    v, h = render.duration(out / "final.mp4"), render.duration(out / "audio_hi.m4a")
    assert abs(v - info["duration"]) < 0.25 and abs(h - info["duration"]) < 0.25
    voice = json.loads((settings.jobs_dir / job.id / "voice.json").read_text())
    expected = sum(x["en"]["seconds"] for x in voice["scenes"]) + 0.45 * 9 + 1.2
    assert info["duration"] == pytest.approx(expected, abs=0.1)       # audio length drives timing
    en_srt = (out / "captions_en.srt").read_text(encoding="utf-8")
    hi_srt = (out / "captions_hi.srt").read_text(encoding="utf-8")
    assert "Scene 1 explains" in en_srt and "शब्द" in hi_srt
    assert info["captions"]["en"] >= 10 and info["burned_captions"]
    assert info["stretched_hindi"] and all(x["tempo"] <= 1.25 for x in info["stretched_hindi"])
    assert info["chapters"][0]["timestamp"] == "0:00" and len(info["chapters"]) == 2
    assert info["checks"]["lengths_match"]
    assert not list(out.glob("tmp*"))                                   # work files cleaned up
    # nothing re-renders
    o2, r2 = orch(settings, db, [])
    assert o2.run(auto_new=False).progressed == []


def test_pictures_that_do_not_fit_go_back_to_the_visual_designer(settings, db, studio, monkeypatch):
    from ytp.agents import editor
    job, s = ready(settings, db)
    monkeypatch.setattr(editor, "STRETCH_RANGE", (0.99, 1.01))          # nothing fits: never loop or freeze
    o, r = orch(settings, db, [hindi(s), shots(s), shots(s), shots(s)])
    rep = o.run(auto_new=False)
    assert db.get_job(job.id).state == State.FAILED
    assert "after 2 redesigns" in db.get_job(job.id).reason
    sent = [r[0] for r in db.conn.execute("SELECT body FROM messages WHERE recipient='visuals' AND sender='editor'")]
    assert len(sent) == 2 and all("will not loop or freeze" in m for m in sent)
    assert "will not loop or freeze" in r.calls[2]["prompt"]           # the request reached the designer
    assert (settings.jobs_dir / job.id / "visuals-round1.json").exists()


def test_caption_timing_follows_the_pauses():
    sr = 48000
    speech = lambda s: (0.3 * np.sin(np.arange(int(s * sr)) / sr * 2 * np.pi * 200)).astype(np.float32)
    a = np.concatenate([speech(1.0), np.zeros(int(0.5 * sr), np.float32), speech(3.0)])
    cues = cap.time_scene("Short one. This second sentence is a good deal longer than the first.", a, sr, 10.0)
    assert cues[0][2] == "Short one." and cues[1][0] == pytest.approx(11.25, abs=0.1)   # boundary in the pause
    assert cues[-1][1] == pytest.approx(14.5, abs=0.05)
    long = "word " * 40
    assert all(len(p) <= 84 for p in cap.chunk(long.strip()))
    assert "\n" in cap.two_lines("this caption line is long enough to need two lines here")
    srt = cap.srt(cues)
    assert srt.startswith("1\n00:00:10,000 --> ") and "Dialogue" in cap.ass(cues)


def test_hindi_too_long_fails_clearly(settings, db, studio, monkeypatch):
    from ytp.agents import editor
    job, s = ready(settings, db)
    monkeypatch.setattr(editor, "MAX_HI_TEMPO", 1.001)
    o, r = orch(settings, db, [hindi(s), shots(s)])
    o.run(auto_new=False)
    j = db.get_job(job.id)
    assert j.state == State.FAILED and "shorten the Hindi translation" in j.reason
