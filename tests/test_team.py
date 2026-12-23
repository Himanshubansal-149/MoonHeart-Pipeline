import json
import urllib.parse
from datetime import datetime, timedelta, timezone

import pytest

from ytp.agents.base import Ctx
from ytp.signals import http
from ytp.team import picker, scout

from .conftest import FakeRunner

NOW = datetime(2026, 12, 23, 12, 0, tzinfo=timezone.utc)


def iso(dt):
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


# id, title, seconds, vertical, views, channel, hours old
VIDS = [(f"short{i:06d}", f"What if a black hole hit Earth part {i}?", 30, True, 100_000 * (i + 1), f"UCch{i % 5:03d}", 24 * (1 + i % 9))
        for i in range(30)]
VIDS += [
    ("longvid0001", "How big is the universe? Full documentary", 1200, False, 900_000, "UCch000", 72),
    ("astro000001", "Daily horoscope: zodiac signs and the moon", 30, True, 2_000_000, "UCch001", 10),
    ("gamevid0001", "Minecraft space station gameplay", 40, True, 3_000_000, "UCch002", 10),
    ("oldvid00001", "Neutron star facts", 20, True, 5_000_000, "UCch003", 24 * 60),
    ("reference01", "Does the Sun Really Pull the Planets?", 12, True, 858_000, "UCref01", 24 * 90),
    ("bengali0001", "কেন প্রতি বছর Black Hole এ পড়ে যায়", 40, True, 9_000_000, "UCch004", 20),
]
SUBS = {f"UCch{i:03d}": 10_000 * (i + 1) for i in range(5)} | {"UCref01": 34_700}


def fake_api(now, growth=1.0):
    by_id = {v[0]: v for v in VIDS}

    def get_json(url, ttl_s=0, timeout=20):
        u = urllib.parse.urlsplit(url)
        q = dict(urllib.parse.parse_qsl(u.query))
        path = u.path.rsplit("/", 1)[-1]
        if path == "search":
            return {"items": [{"id": {"videoId": v[0]}} for v in VIDS if v[0] != "reference01"]}
        if path == "playlistItems":
            return {"items": [{"contentDetails": {"videoId": "short000001", "videoPublishedAt": iso(now)}}]}
        if path == "videos":
            out = []
            for vid in q["id"].split(","):
                if vid not in by_id:
                    continue
                _, title, secs, vert, views, ch, age = by_id[vid]
                out.append({"id": vid, "snippet": {"title": title, "description": "space facts", "tags": ["space"],
                                                   "channelId": ch, "channelTitle": ch,
                                                   "publishedAt": iso(NOW - timedelta(hours=age))},
                            "contentDetails": {"duration": f"PT{secs}S"},
                            "statistics": {"viewCount": str(int(views * growth)), "likeCount": str(views // 50),
                                           "commentCount": "100"},
                            "player": {"embedWidth": "608" if vert else "1920", "embedHeight": "1080"}})
            return {"items": out}
        if path == "channels":
            return {"items": [{"id": c, "snippet": {"title": c}, "statistics": {"subscriberCount": str(SUBS[c]),
                                                                              "videoCount": "50"}}
                              for c in q["id"].split(",") if c in SUBS]}
        raise AssertionError(url)
    return get_json


@pytest.fixture
def scouted(settings, monkeypatch):
    (settings.root / "refrence").mkdir()
    (settings.root / "refrence" / "ref.md").write_text("https://www.youtube.com/shorts/reference01\n", encoding="utf-8")
    monkeypatch.setattr(http, "get_json", fake_api(NOW))
    st = scout.run(settings.intel_dir, settings.root, "key", now=NOW)
    return settings, st


def test_scout_keeps_niche_shorts_and_drops_the_rest(scouted):
    settings, st = scouted
    cat = scout.load(settings.intel_dir)
    items = cat["items"]
    assert "astro000001" not in items and "gamevid0001" not in items         # astrology and games dropped
    assert "oldvid00001" not in items                                         # older than 30 days forgotten
    assert items["reference01"]["reference"]                                  # owner's reference always kept
    assert items["short000003"]["short"] and not items["longvid0001"]["short"]  # vertical <= 3 min = Short
    assert cat["channels"]["UCref01"]["watch"]                                # reference channel watched
    assert st["quota_used"] >= 500 and st["dropped"]["excluded"] == 2
    assert json.loads((settings.intel_dir / "scout" / "status.json").read_text())["kept"] == st["kept"]


def test_scout_tracks_speed_across_runs(scouted, monkeypatch):
    settings, _ = scouted
    later = NOW + timedelta(hours=6)
    monkeypatch.setattr(http, "get_json", fake_api(later, growth=1.5))
    scout.run(settings.intel_dir, settings.root, "key", now=later)
    cat = scout.load(settings.intel_dir)
    it = cat["items"]["short000009"]
    assert len(it["snaps"]) == 2
    m = scout.metrics(it, cat["channels"], later)
    assert m["recent_views_per_hour"] == round(1_000_000 * 0.5 / 6)            # growth between the two runs
    assert m["views_per_sub"] == round(1_500_000 / 50_000, 1)


def test_scout_needs_a_key(settings):
    from ytp.intel.scan import ScanError
    with pytest.raises(ScanError):
        scout.run(settings.intel_dir, settings.root, "", now=NOW)


def picks(ids, best=None, subject=lambda i: f"subject {i}"):
    return {"top10": [{"id": v, "rank": i + 1, "subject": subject(i), "hook": "What if a black hole hit Earth?",
                       "why_it_works": "fast growth and a strong what-if hook with 3x its subscribers",
                       "our_better_version": "escalate step by step and end on a looping twist",
                       "animated_visual_plan": "3D animated black hole approaching an animated Earth"}
                      for i, v in enumerate(ids)],
            "best_id": best or ids[0], "best_reason": "highest speed and the cleanest hook to animate",
            "messages": [], "self_check": []}


def test_picker_ranks_by_numbers_and_skips_unreadable(scouted):
    settings, _ = scouted
    ranked = picker.rank(settings.intel_dir, NOW)
    ids = [r["id"] for r in ranked]
    assert "bengali0001" not in ids and "reference01" not in ids and "longvid0001" not in ids
    assert ranked[0]["score"] >= ranked[-1]["score"]


def test_picker_choice_is_checked_and_saved(scouted, db):
    settings, _ = scouted
    ranked = [r["id"] for r in picker.rank(settings.intel_dir, NOW)]
    bad = picks(["notacandida"] + ranked[1:10], subject=lambda i: "black holes")
    good = picks(ranked[:10], best=ranked[2])
    r = FakeRunner([bad, good])
    out = picker.PickerAgent().pick(Ctx(settings, db, r), now=NOW)
    assert "not in the candidates" in r.calls[1]["prompt"] and "same subject" in r.calls[1]["prompt"]
    assert r.calls[0]["tools"] == [] and "owner_reference_shorts" in r.calls[0]["prompt"]
    assert out["best"]["id"] == ranked[2] and len(out["top10"]) == 10
    assert out["top10"][0]["description"] and out["top10"][0]["tags"] == ["space"]
    saved = picker.latest(settings.root)
    assert saved["best"]["id"] == ranked[2]
    # the best pick is never offered again
    r2 = FakeRunner([picks(ranked[:10], best=ranked[2]), picks([x for x in ranked if x != ranked[2]][:10])])
    out2 = picker.PickerAgent().pick(Ctx(settings, db, r2), now=NOW + timedelta(hours=1))
    assert ranked[2] not in r2.calls[0]["prompt"].split("never_pick_again")[0]
    assert out2["best"]["id"] != ranked[2]


def test_picker_waits_for_enough_data(settings, db):
    from ytp.agents.base import AgentFailed
    with pytest.raises(AgentFailed, match="Scout needs to run first"):
        picker.PickerAgent().pick(Ctx(settings, db, FakeRunner([])), now=NOW)


def test_dashboard_shows_top_shorts(scouted):
    from ytp.dashboard import views
    settings, _ = scouted
    d = views.shorts(settings)
    assert d["shorts"] >= 30 and d["picks"] is None and d["channels_watched"] >= 1
    with pytest.raises(ValueError):
        views.team_run(settings, "rm -rf")


# ---------------------------------------------------------------- breakdown
JPEG = b"\xff\xd8\xff\xe0" + b"0" * 100


def seg(a, b, beat, **kw):
    return {"start_s": a, "end_s": b, "beat": beat, "what_happens": "Earth loses its oceans one by one",
            "on_screen_text": "", "narration": "likely: what if Earth lost its water?",
            "music_and_sound": "likely: slow dramatic phonk", "visual": "3D animated globe on black, bold captions",
            "evidence": ["frame 2"], "confidence": "medium", "quality": 8, "what_works": "instant curiosity",
            "weakness": "no payoff", "our_improvement": "animated globe drains in real time with a counter", **kw}


def breakdown_answer(vid, **over):
    a = {"video_id": vid, "summary": "A list of what-if scenes showing Earth without water, trees and the Moon.",
         "format": "list of 4 what-if scenes, one per beat",
         "segments": [seg(0, 3, "hook", on_screen_text="EARTH : Without Water", evidence=["frame 1"]),
                      seg(3, 15, "build"), seg(15, 30, "payoff")],
         "scores": {"hook": 9, "visuals": 7, "script": 6, "sound": 5, "packaging": 8},
         "speech": {"voice": "unknown; likely no voice, captions only", "style_of_lines": "two-word labels per scene",
                    "evidence": ["inferred"], "confidence": "low"},
         "music": {"style": "likely slowed phonk", "reuse": "no", "evidence": ["inferred"], "confidence": "low"},
         "claims": [{"claim": "Earth without water looks like the Moon", "seen_in": "frame 1", "verdict": "misleading"}],
         "why_it_went_viral": ["10x views per subscriber", "one-glance what-if hook"],
         "shared_with_references": ["black background, single bold caption"],
         "weaknesses": ["no narration arc"],
         "remake": {"angle": "Same what-if list, but each step has a true consequence and a twist ending",
                    "keep": ["what-if list", "one object centred"], "change": ["true consequences", "a loop ending"],
                    "title_ideas": ["Earth Without The Moon 🌙", "If Earth Lost Gravity 🌍", "No Sun For 1 Day ☀️"],
                    "target_seconds": 25, "visual_style": "3D animated planets, glowing captions, dark starfield"},
         "unknowns": ["the spoken words", "the music"], "messages": [], "self_check": []}
    a.update(over)
    return a


@pytest.fixture
def picked(scouted, db, monkeypatch):
    settings, _ = scouted
    ranked = [r["id"] for r in picker.rank(settings.intel_dir, NOW)]
    picker.PickerAgent().pick(Ctx(settings, db, FakeRunner([picks(ranked[:10])])), now=NOW)
    from ytp.team import breakdown
    fetched = []
    monkeypatch.setattr(breakdown, "_get", lambda url, timeout=15: fetched.append(url) or JPEG)
    return settings, ranked[0], fetched


def test_breakdown_checks_and_saves(picked, db):
    from ytp.team import breakdown
    settings, best, fetched = picked
    bad = breakdown_answer(best, segments=[seg(0, 3, "build", on_screen_text="hi", evidence=["inferred"]),
                                           seg(5, 12, "payoff", evidence=["frame 7"], confidence="high"),
                                           seg(12, 18, "loop")],
                           music={"style": "phonk", "reuse": "yes_licence_shown", "licence_quote": "free to use",
                                  "credited_track": "Some Song", "evidence": ["inferred"], "confidence": "high"},
                           remake={**breakdown_answer(best)["remake"],
                                   "visual_style": "real NASA photos and stock footage of the Earth"})
    r = FakeRunner([bad, breakdown_answer(best)])
    out = breakdown.BreakdownAgent().run_on(Ctx(settings, db, r), now=NOW)
    fix = r.calls[1]["prompt"]
    for words in ("first segment must be the hook", "no gap", "cover the whole Short", "only 4 frames",
                  "needs evidence you saw", "read from a frame", "exact licence words", "named in the description",
                  "animated or generated only"):
        assert words in fix, words
    assert r.calls[0]["tools"] == [] and len(r.calls[0]["images"]) == 4          # frames go in the prompt, no tools
    assert "frame 1: the cover image" in r.calls[0]["prompt"]
    assert all(u.startswith("https://i.ytimg.com/vi/" + best) for u in fetched)
    d = settings.root / "data" / "breakdowns" / best
    assert out["video"]["id"] == best and (d / "report.md").exists()
    assert "EARTH : Without Water" in (d / "report.md").read_text(encoding="utf-8")
    assert breakdown.latest(settings.root)["video"]["id"] == best
    # done once; a second run reuses it without asking Claude again
    again = FakeRunner([])
    assert breakdown.BreakdownAgent().run_on(Ctx(settings, db, again), now=NOW)["at"] == out["at"]
    assert again.calls == []


def test_breakdown_needs_picks_and_frames(settings, db, monkeypatch):
    from ytp.agents.base import AgentFailed
    from ytp.team import breakdown
    with pytest.raises(AgentFailed, match="Picker has not chosen"):
        breakdown.BreakdownAgent().run_on(Ctx(settings, db, FakeRunner([])))
    with pytest.raises(ValueError):
        breakdown.fetch_frames("../../etc", settings.root)


def test_images_travel_inside_the_prompt(tmp_path):
    from ytp import llm
    (tmp_path / "a.jpg").write_bytes(JPEG)
    msg = json.loads(llm.image_message("look", [tmp_path / "a.jpg"]))
    assert msg["message"]["content"][0]["source"]["media_type"] == "image/jpeg"
    assert msg["message"]["content"][-1] == {"type": "text", "text": "look"}
    (tmp_path / "b.jpg").write_bytes(b"not an image")
    with pytest.raises(llm.LLMError):
        llm.image_message("look", [tmp_path / "b.jpg"])
    r = llm.ClaudeRunner("claude")
    r._help = "--print --output-format --input-format --allowedTools --tools --disallowedTools"
    cmd = r.build_cmd([], 4, None, images=True)
    assert "stream-json" in cmd and "--verbose" in cmd and cmd[cmd.index("--tools") + 1] == ""


# ---------------------------------------------------------------- remaker
def scene(n, a, b, beat="build", narration="The oceans drain away and the seabed appears.", **kw):
    return {"n": n, "start_s": a, "end_s": b, "beat": beat, "narration": narration,
            "delivery": {"emotion": "suspense", "pace": "medium", "emphasis": ["oceans"], "pause_after_s": 0.3},
            "on_screen_text": "", "visual": "An animated blue Earth on a dark starfield", "motion": "slow push in",
            "image_prompt": "stylised 3D animated Earth, deep blue oceans, glowing rim, 9:16 vertical",
            "music_cue": "build", "fact_ids": [], **kw}


def remake_answer(vid, **over):
    a = {"based_on": vid, "title": "Deleting Earth One Thing at a Time 🌍",
         "logline": "One animated Earth loses one thing at a time, ending on the Sun going dark.",
         "why_better": ["every loss has a true consequence", "it escalates to the biggest loss"],
         "voice": {"persona": "hushed cinematic male narrator, awe then dread", "gender": "male",
                   "overall_emotion": "awe"},
         "style": {"look": "glossy stylised 3D animation on deep black space", "palette": ["#0B1026", "#2E7DFF", "#FFC531"],
                   "typography": "heavy rounded sans, white with one yellow word", "recurring": ["the same animated Earth"]},
         "music": {"mood": "dark wonder", "genre": "cinematic ambient", "bpm": 80,
                   "energy_curve": "quiet start, builds to a drop at the Sun", "source": "royalty_free_library"},
         "scenes": [scene(1, 0, 3, "hook", "What if Earth lost its oceans tonight?", on_screen_text="No oceans? 🌊"),
                    scene(2, 3, 12, fact_ids=["f1"]),
                    scene(3, 12, 20, "payoff", "Sunlight takes about eight minutes to reach the oceans.", fact_ids=["f1"])],
         "facts": [{"id": "f1", "statement": "Sunlight takes about 8 minutes to reach Earth",
                    "source_url": "https://science.nasa.gov/sun/facts/", "source_name": "NASA Science",
                    "quote": "light from the Sun takes about 8 minutes to reach Earth"}],
         "loops": True, "not_copied": ["our own wording and art"], "messages": [], "self_check": []}
    a.update(over)
    return a


@pytest.fixture
def broken_down(picked, db):
    from ytp.team import breakdown
    settings, best, _ = picked
    breakdown.BreakdownAgent().run_on(Ctx(settings, db, FakeRunner([breakdown_answer(best)])), now=NOW)
    return settings, best


def test_remaker_checks_and_saves(broken_down, db, monkeypatch):
    from ytp.team import remaker
    settings, best = broken_down
    checked = []
    monkeypatch.setattr(http, "check_url", lambda u, timeout=12: checked.append(u) or ("missing" if "gone" in u else "ok"))
    bad = remake_answer(best, title="What if a black hole hit Earth part 0?",
        scenes=[scene(1, 0, 6, "build", "EARTH : Without Water and the seabed appears now"),
                scene(2, 6, 7, narration="one two three four five six seven eight nine ten", fact_ids=["f9"]),
                scene(3, 9, 70, visual="real NASA photos of the Earth from orbit")],
        facts=[{"id": "f1", "statement": "Sunlight takes about 8 minutes", "source_url": "https://www.youtube.com/watch?v=x",
                "source_name": "YouTube", "quote": "light takes about 8 minutes"},
               {"id": "f2", "statement": "The Moon is 384,400 km away", "source_url": "https://example.org/gone",
                "source_name": "Example", "quote": "384,400 km from Earth"}])
    r = FakeRunner([bad, remake_answer(best)])
    out = remaker.RemakerAgent(mode="animated").run_on(Ctx(settings, db, r), now=NOW)
    fix = r.calls[1]["prompt"]
    for words in ("no gap", "must be 12 to 45 s", "must be the hook", "cannot be said well", "emphasis words",
                  "not in `facts`", "not used by any scene", "not a fact source", "does not open",
                  "copied from the original", "animated or generated only"):
        assert words in fix, words
    assert r.calls[0]["tools"] == ["WebSearch", "WebFetch"]
    assert "Earth lost its water" in r.calls[0]["prompt"] or "breakdown" in r.calls[0]["prompt"]
    d = settings.root / "data" / "remakes" / best
    assert out["title"].startswith("Deleting Earth") and out["seconds"] == 20
    md = (d / "script.md").read_text(encoding="utf-8")
    assert "What if Earth lost its oceans tonight?" in md and "science.nasa.gov" in md
    assert remaker.latest(settings.root)["based_on"] == best
    again = FakeRunner([])
    assert remaker.RemakerAgent(mode="animated").run_on(Ctx(settings, db, again))["at"] == out["at"] and again.calls == []


def test_remaker_needs_a_breakdown(settings, db):
    from ytp.agents.base import AgentFailed
    from ytp.team import remaker
    with pytest.raises(AgentFailed, match="Breakdown has not"):
        remaker.RemakerAgent(mode="animated").run_on(Ctx(settings, db, FakeRunner([])))


# ---------------------------------------------------------------- narrator
def tone(seconds, sr=24_000):
    t = np.arange(int(seconds * sr)) / sr
    return (0.3 * np.sin(2 * np.pi * 220 * t)).astype(np.float32)


def fake_recording(texts, sr=24_000):
    """1.5 s of 'speech' per line, 0.6 s pauses; and what a recogniser would hear in it."""
    parts, heard, t = [], [], 0.0
    for text in texts:
        parts += [tone(1.5), np.zeros(int(0.6 * sr), np.float32)]
        ws = text.split()
        for i, w in enumerate(ws):
            heard.append((w, t + 1.5 * i / len(ws), t + 1.5 * (i + 1) / len(ws)))
        t += 2.1
    return np.concatenate(parts), heard


@pytest.fixture
def remade(broken_down, db, monkeypatch):
    from ytp.team import remaker
    settings, best = broken_down
    monkeypatch.setattr(http, "check_url", lambda u, timeout=12: "ok")
    remaker.RemakerAgent(mode="animated").run_on(Ctx(settings, db, FakeRunner([remake_answer(best)])), now=NOW)
    (settings.root / "brand").mkdir(exist_ok=True)
    import shutil
    shutil.copy(pathlib.Path(__file__).resolve().parents[1] / "brand" / "voices.json", settings.root / "brand")
    return settings, best


import pathlib  # noqa: E402

import numpy as np  # noqa: E402


def test_narrator_records_times_and_falls_back(remade, monkeypatch):
    from ytp.media import align, edge_voice, gemini_voice
    from ytp.team import narrator
    settings, best = remade
    calls, rec = [], {}

    def speak(lines, voice, key, model="m", timeout=180, persona=""):
        calls.append((model, voice, persona))
        if model == "gemini-3.8-flash-tts":
            raise gemini_voice.VoiceLimit("limit: 10 requests per day")
        audio, heard = fake_recording([ln["text"] for ln in lines])
        rec["heard"] = heard
        return audio
    monkeypatch.setattr(gemini_voice, "speak", speak)
    monkeypatch.setattr(align, "hear", lambda root, audio, sr: rec["heard"] if len(audio) > 5 * sr else
                        [(w, 0.04 + i * 0.3, 0.04 + (i + 1) * 0.3) for i, w in enumerate(rec["line"].split())]
                        if "line" in rec else [])
    v = narrator.Narrator().run_on(settings.root, "key", now=NOW)
    assert [c[0] for c in calls] == ["gemini-3.8-flash-tts", "gemini-3.8-flash-lite-tts"]
    assert calls[1][1] == "Achird" and "warm, friendly" in calls[1][2]       # male + awe -> warm voice
    assert narrator.exhausted(settings.root, "gemini-3.8-flash-tts", NOW)
    assert v["provider"] == "gemini" and v["split"] == "speech-recogniser" and v["words_heard"] == 1.0
    sc = v["scenes"]
    assert sc[0]["start_s"] == 0 and all(abs(a["end_s"] - b["start_s"]) < 0.02 for a, b in zip(sc, sc[1:]))
    for ln in v["lines"]:
        assert ln["start_s"] <= ln["words"][0]["start_s"] < ln["words"][-1]["end_s"] <= ln["end_s"] + 0.2
    assert (settings.root / "data" / "production" / best / "voice.wav").stat().st_size > 10_000
    # next day the first model is tried again; if every Gemini option fails, the Microsoft backup speaks
    later = NOW + timedelta(days=1)
    assert not narrator.exhausted(settings.root, "gemini-3.8-flash-tts", later)
    monkeypatch.setattr(gemini_voice, "speak", lambda *a, **k: (_ for _ in ()).throw(gemini_voice.VoiceLimit("x")))
    used = []
    monkeypatch.setattr(edge_voice, "speak", lambda lines, voice, *a: used.append(voice) or (tone(1.2), []))
    monkeypatch.setattr(align, "hear", lambda root, audio, sr: (_ for _ in ()).throw(align.AlignError("offline")))
    v2 = narrator.Narrator().run_on(settings.root, "key", force=True, now=later)
    assert v2["provider"] == "microsoft" and set(used) == {"en-US-GuyNeural"} and len(v2["lines"]) == 3


def test_narrator_rejects_a_garbled_take(remade, monkeypatch):
    from ytp.media import align, edge_voice, gemini_voice
    from ytp.team import narrator
    settings, _ = remade
    monkeypatch.setattr(gemini_voice, "speak", lambda lines, *a, **k: fake_recording([ln["text"] for ln in lines])[0])
    monkeypatch.setattr(align, "hear", lambda root, audio, sr: [("blah", 0.1, 0.4)])
    monkeypatch.setattr(edge_voice, "speak", lambda lines, voice, *a: (tone(1.0), []))
    v = narrator.Narrator().run_on(settings.root, "key", now=NOW)
    assert v["provider"] == "microsoft" and any("did not clearly say" in n for n in v["notes"])


def test_voice_choice_and_pause_split():
    from ytp.team import narrator
    ros = json.loads((pathlib.Path(__file__).resolve().parents[1] / "brand" / "voices.json").read_text(encoding="utf-8"))
    assert narrator.choose_voice(ros, "male", "joy")["id"] == "puck"
    assert narrator.choose_voice(ros, "female", "awe")["id"] == "leda"
    assert narrator.choose_voice(ros, "female", "excitement")["id"] == "laomedeia"
    texts = ["one two three", "four five six seven", "eight"]
    audio, _ = fake_recording(texts)
    spans, method = narrator.split_lines(audio, texts)
    assert method == "pauses" and [round(s, 1) for s, _ in spans] == [0.0, 2.1, 4.2]


def test_align_gives_every_word_a_time():
    from ytp.media import align
    ws, share = align.align(["No oceans? The ridge appears.", "Gone."],
                            [("No", 0.0, 0.2), ("oceans?", 0.2, 0.6), ("the", 1.0, 1.1), ("ridge", 1.1, 1.5),
                             ("gone", 3.0, 3.4)], 4.0)
    assert share == 5 / 6 and [w.heard for w in ws] == [True, True, True, True, False, True]
    assert 1.5 <= ws[4].start_s < ws[4].end_s <= 3.0            # 'appears.' interpolated between its neighbours
    assert align.line_spans(ws, 2) == [(0.0, ws[4].end_s), (3.0, 3.4)]


def test_dashboard_serves_only_known_production_files(settings):
    from ytp.dashboard import views
    d = settings.root / "data" / "production" / "abcdefghijk"
    d.mkdir(parents=True)
    (d / "voice.wav").write_bytes(b"RIFF")
    (d / "secret.txt").write_text("x")
    assert views.production_file(settings, "abcdefghijk", "voice.wav")[1] == "audio/wav"
    assert views.production_file(settings, "abcdefghijk", "secret.txt") is None
    assert views.production_file(settings, "../../secrets", "voice.wav") is None


# ---------------------------------------------------------------- footage scout
SVS_PAGE = """<meta property="og:title" content="Spinning Earth - NASA Science">
<meta property="og:image" content="https://assets.science.nasa.gov/x/earth-preview.jpg">
"caption":"NASA Science" "caption":"Rotating 3D Earth with clouds"
https://assets.science.nasa.gov/content/dam/science/cds/svs/a005570/Earth_spin_1080p60.mp4
https://assets.science.nasa.gov/content/dam/science/cds/svs/a005570/Earth_spin_2160p30.mp4
https://assets.science.nasa.gov/content/dam/science/cds/svs/a005570/Earth_spin_2160p60.mp4
https://assets.science.nasa.gov/content/dam/science/cds/svs/a005570/Earth_spin_labeled_2160p30.mp4
https://assets.science.nasa.gov/content/dam/science/cds/svs/a005570/Earth_spin_dome_4k.mp4
<h2 class="wp-block-heading" id="section_credits">Credits</h2><p><strong>Data visualizer</strong></p><ul><li>Kel Elkins</li></ul>
<p data-legacy-id="5570">This page was originally published on the NASA SVS website as visualization ID <strong>#5570</strong>.</p>"""


def esa_page(vid, title="Zoom into a galaxy", credit="NASA, ESA and M. Kornmesser<br />Music: Some Band - Song"):
    return (f'<h1>{title}</h1><p>A zoom into a galaxy far away.</p><strong>Credit:</strong>'
            f'<div class="credit"><p>{credit}</p></div> Duration: 40 s Frame rate: 30 fps '
            f'https://cdn.esahubble.org/archives/videos/ultra_hd/{vid}.mp4 '
            f'https://cdn.esahubble.org/archives/videos/hd_1080p25_screen/{vid}.mp4')


def test_svs_page_gives_the_best_clean_file_and_credits():
    from ytp.media import footage as fs
    c = fs.svs_parse("https://science.nasa.gov/svs/spinning-earth/", SVS_PAGE)
    assert c.key == "svs5570" and c.title == "Spinning Earth" and not c.problem
    assert c.files[0].endswith("Earth_spin_2160p30.mp4")          # 4K at 30 fps first
    assert not any("labeled" in u or "dome" in u for u in c.files)  # no labels, no dome masters
    assert c.credit.startswith("Data visualizer Kel Elkins") and "Rotating 3D Earth" in c.description
    assert "Scientific Visualization Studio" in c.credit_line()
    bad = fs.svs_parse("https://science.nasa.gov/svs/x/", SVS_PAGE.replace("Kel Elkins", "© Some Company 2024"))
    assert bad.problem == "credits name a copyright holder"


def test_esa_page_drops_music_and_rejects_unusable_clips():
    from ytp.media import footage as fs
    c = fs.esa_parse("esahubble", "https://esahubble.org/videos/heic1301a/", esa_page("heic1301a"))
    assert c.key == "esahubble_heic1301a" and c.duration_s == 40 and not c.problem
    assert "Music" not in c.credit and c.files[0].endswith("/ultra_hd/heic1301a.mp4")
    assert c.credit_line() == "ESA/Hubble (NASA, ESA and M. Kornmesser), CC BY 4.0"
    ep = fs.esa_parse("esahubble", "https://esahubble.org/videos/hubblecast99a/",
                      esa_page("hubblecast99a", "Hubblecast 99: big discoveries"))
    assert ep.problem == "a presented episode, not footage"
    stock = fs.esa_parse("esahubble", "https://esahubble.org/videos/x1/", esa_page("x1", credit="Shutterstock/Someone"))
    assert stock.problem == "credits name a copyright holder"
    sd = fs.esa_parse("esahubble", "https://esahubble.org/videos/old/", "<h1>Old</h1> Duration: 20 s")
    assert sd.problem == "no HD video file"


def _fake_web(tmp):
    from ytp.media import footage as fs
    pages = {f"https://esahubble.org/videos/v{i}/": fs.esa_parse("esahubble", f"https://esahubble.org/videos/v{i}/",
                                                                 esa_page(f"v{i}", f"Clip {i}")) for i in range(5)}
    pages["https://esahubble.org/videos/hubblecast1/"] = fs.esa_parse(
        "esahubble", "https://esahubble.org/videos/hubblecast1/", esa_page("hubblecast1", "Hubblecast 1: hello"))

    def search(q):
        return list(pages)

    def thumb(url, out):
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(b"\xff\xd8\xff fake jpeg")
        return out
    downloads = []

    def download(media, clip):
        downloads.append(clip.key)
        p = media / "footage" / f"{clip.key}.mp4"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(b"video")
        if clip.key == "esahubble_v0":
            raise http.HttpError(503, clip.files[0])
        return p
    return search, pages.get, thumb, download, downloads


def test_footage_scout_picks_downloads_and_credits(remade, db, monkeypatch, tmp_path):
    from ytp.team import footage
    settings, best = remade
    search, fetch, thumb, download, downloads = _fake_web(tmp_path)
    monkeypatch.setattr(footage.FootageScout, "search", staticmethod(search))
    monkeypatch.setattr(footage.FootageScout, "fetch", staticmethod(fetch))
    monkeypatch.setattr(footage.FootageScout, "thumb", staticmethod(thumb))
    monkeypatch.setattr(footage.FootageScout, "download", staticmethod(download))
    monkeypatch.setattr(footage.FootageScout, "fits", staticmethod(lambda c: c))
    queries = {"scenes": [{"n": n, "need": "the whole Earth turning", "queries": ["spinning earth"]} for n in (1, 2, 3)]}
    pick = lambda n, clip, backup=None: {"n": n, "clip": clip, "backup": backup, "framing": "globe", "start": "start",
                                        "fit": 8, "why": "a big clear planet"}
    bad = {"picks": [pick(1, "esahubble_v1"), pick(2, "esahubble_v1"), pick(3, "esahubble_v1")]}     # 3 uses
    invented = {"picks": [pick(1, "svs999"), pick(2, "esahubble_v2"), pick(3, "esahubble_hubblecast1")]}
    good = {"picks": [pick(1, "esahubble_v0", "esahubble_v3"), pick(2, "esahubble_v1"), pick(3, "esahubble_v2")],
            "gaps": []}
    runner = FakeRunner([queries, bad, invented, good])
    f = footage.FootageScout().run_on(Ctx(settings, db, runner), now=NOW)
    assert runner.calls[0]["images"] is None and runner.calls[0]["tools"] == []
    assert len(runner.calls[1]["images"]) == 5            # the presented episode never reaches Claude
    assert "at most 2 scenes" in runner.calls[2]["prompt"]
    assert "svs999" in runner.calls[3]["prompt"] and "hubblecast1" in runner.calls[3]["prompt"]
    assert [s["clip"] for s in f["scenes"]] == ["esahubble_v3", "esahubble_v1", "esahubble_v2"]   # v0 failed: backup
    assert any("could not download esahubble_v0" in n for n in f["notes"])
    assert f["description_credit"].startswith("Visuals: ESA/Hubble") and "Not endorsed" in f["description_credit"]
    d = settings.root / "data" / "production" / f["based_on"]
    assert (d / "footage.json").exists() and "Credit for the description" in (d / "footage.md").read_text("utf-8")
    again = footage.FootageScout().run_on(Ctx(settings, db, FakeRunner([])), now=NOW)   # idempotent: no new calls
    assert again == f


def test_footage_download_falls_back_to_a_smaller_file(tmp_path, monkeypatch):
    from ytp.media import footage as fs
    big, hd = ("https://assets.science.nasa.gov/content/dam/science/cds/svs/a1/x_2160p30.mp4",
               "https://assets.science.nasa.gov/content/dam/science/cds/svs/a1/x_1080p30.mp4")
    c = fs.Clip("svs1", "svs", "https://science.nasa.gov/svs/x/", "X", files=[big, hd, "https://evil.example/x.mp4"])
    monkeypatch.setattr(fs.http, "is_public_http_url", lambda u: True)
    monkeypatch.setattr(fs, "_size", lambda u: fs.MAX_BYTES + 1 if u == big else None)
    tries = []

    def get(u, out):
        tries.append(u)
        if len(tries) == 1:
            raise TimeoutError("slow")          # first try of the HD file times out, the retry works
        out.write_bytes(b"video")
    monkeypatch.setattr(fs, "_get_file", get)
    monkeypatch.setattr(fs, "probe_seconds", lambda p: 12.0)
    out = fs.download(tmp_path, c)
    assert out.read_bytes() == b"video" and tries == [hd, hd] and c.files == [hd] and c.duration_s == 12.0
    led = json.loads((tmp_path / "footage" / "licences.json").read_text("utf-8"))
    assert led["svs1.mp4"]["licence"].startswith("NASA media usage") and "drop the clip's audio" in led["svs1.mp4"]["rules"]
    c2 = fs.Clip("svs2", "svs", "p", "Y", files=["https://evil.example/y.mp4"])
    with pytest.raises(fs.http.HttpError, match="not a file address we trust"):
        fs.download(tmp_path, c2)


def test_footage_fits_drops_files_too_big_to_download(monkeypatch):
    from ytp.media import footage as fs
    c = fs.Clip("svs1", "svs", "p", "X", files=["a_2160p30.mp4", "a_1080p30.mp4"])
    monkeypatch.setattr(fs, "_size", lambda u: fs.MAX_BYTES * 3 if "2160" in u else 50_000_000)
    assert fs.fits(c).files == ["a_1080p30.mp4"] and not c.problem
    d = fs.Clip("svs2", "svs", "p", "Y", files=["b_2160p30.mp4"])
    assert fs.fits(d).problem == "every file is too large"


# ---------------------------------------------------------------- editor
def test_globe_and_fill_boxes():
    from ytp.media import shorts_edit as se
    a = np.zeros((270, 480), np.uint8)
    yy, xx = np.mgrid[:270, :480]
    a[(yy - 135) ** 2 + (xx - 300) ** 2 < 80 ** 2] = 200          # a planet right of centre
    x, y, w, h = se.globe_box(a, 3840, 2160)
    assert w == h and abs((x + w / 2) - 300 * 8) < 40 and abs((y + h / 2) - 135 * 8) < 40
    assert se.globe_box(np.full((270, 480), 120, np.uint8), 3840, 2160) is None   # no dark background
    fx, fy, fw, fh = se.fill_box(a, 3840, 2160)
    assert (fw, fh, fy) == (1214, 2160, 0) and 0 <= fx <= 3840 - 1214 and fx + fw / 2 > 1920   # leans to the planet


@pytest.fixture
def ready_to_edit(remade, tmp_path):
    settings, best = remade
    from ytp.team import narrator
    vid = json.loads((settings.root / "data" / "remakes" / "latest.json").read_text("utf-8"))["based_on"]
    d = narrator.production_dir(settings.root, vid)
    d.mkdir(parents=True, exist_ok=True)
    words = {1: ["What", "if", "Earth", "lost", "its", "oceans", "tonight?"], 2: ["Then", "everything", "goes", "dark."],
             3: ["Sunlight", "takes", "about", "eight", "minutes.", "Gone."]}
    times = {1: (0, 3), 2: (3, 12), 3: (12, 20)}
    lines = []
    for n, ws in words.items():
        a, b = times[n]
        step = (b - a - 0.5) / len(ws)
        lines.append({"scene": n, "text": " ".join(ws), "start_s": a, "end_s": b,
                      "words": [{"w": w, "start_s": round(a + i * step, 2), "end_s": round(a + (i + 1) * step, 2)}
                                for i, w in enumerate(ws)]})
    (d / "voice.json").write_text(json.dumps({"based_on": vid, "mood": "excitement", "seconds": 20.0, "lines": lines,
                                              "scenes": [{"n": n, "start_s": a, "end_s": b} for n, (a, b) in times.items()]}),
                                  "utf-8")
    (d / "voice.wav").write_bytes(b"RIFF")
    clips = tmp_path / "media" / "footage"
    clips.mkdir(parents=True)
    for k in ("earth", "sun"):
        (clips / f"{k}.mp4").write_bytes(b"x")
    fsc = [{"n": 1, "file": (clips / "earth.mp4").as_posix(), "clip": "earth", "title": "Spinning Earth", "fit": 9,
            "framing": "globe", "start": "middle"},
           {"n": 2, "file": None, "clip": None, "title": "-", "fit": 3, "framing": "fill", "start": "start"},
           {"n": 3, "file": (clips / "sun.mp4").as_posix(), "clip": "sun", "title": "The Sun", "fit": 9,
            "framing": "globe", "start": "start"}]
    (d / "footage.json").write_text(json.dumps({"scenes": fsc, "description_credit": "Visuals: NASA SVS."}), "utf-8")
    settings.media_dir = tmp_path / "media"
    return settings, vid, d


def test_editor_plans_cuts_and_renders(ready_to_edit, db, monkeypatch):
    from ytp.team import editor
    settings, vid, d = ready_to_edit
    lengths = {"earth.mp4": 100.0, "sun.mp4": 3.0, "short.mp4": 20.05}
    monkeypatch.setattr(editor.ShortsEditor, "probe",
                        staticmethod(lambda p: (1080, 1920, 20.05) if p.name == "short.mp4" else (3840, 2160, lengths[p.name])))
    disc = np.zeros((270, 480), np.uint8)
    yy, xx = np.mgrid[:270, :480]
    disc[(yy - 135) ** 2 + (xx - 240) ** 2 < 90 ** 2] = 200
    monkeypatch.setattr(editor.ShortsEditor, "frame", staticmethod(lambda clip, at: disc))
    got = {}

    def assemble(scenes, voice, music, lines, work, out):
        got.update(scenes=scenes, music=music, work=work)
        out.write_bytes(b"video")
        return out
    monkeypatch.setattr(editor.ShortsEditor, "assemble", staticmethod(assemble))
    monkeypatch.setattr(editor.ShortsEditor, "measure", staticmethod(lambda p: -14.2))
    se = lambda n, **kw: {"n": n, "headline": kw.get("h", "No OCEANS 🌊"), "move": "push_in", "look": "natural",
                          "enter": "flash", "exit": kw.get("exit", "cut"), "black_word": kw.get("bw"),
                          "music": kw.get("music", "full"), "speed": kw.get("speed", 1.0)}
    bad = {"scenes": [se(1, music="silence", h="This headline is far too long"), se(2),
                      se(3, exit="black_at_word", bw="Vanished")], "loop_back": True, "bpm": 132, "idea": "fast then dark"}
    good = {"scenes": [se(1, speed=2.0), se(2, music="filtered"), se(3, exit="black_at_word", bw="gone", music="quiet")],
            "loop_back": True, "bpm": 132, "idea": "fast cuts, then the light goes out"}
    runner = FakeRunner([bad, good])
    e = editor.ShortsEditor().run_on(Ctx(settings, db, runner), now=NOW)
    rep = runner.calls[1]["prompt"]
    assert "at most 5 words" in rep and "black_word" in rep and "cannot be silence" in rep
    assert runner.calls[0]["tools"] == [] and runner.calls[0]["images"] is None     # no thumbnails in this test
    cuts = got["scenes"]
    assert [round(c.start_s, 2) for c in cuts] == [0, 3, 12, 18.7]                 # last 1.3 s loops back to the opening
    assert cuts[0].frame == "globe" and cuts[0].crop[2] == cuts[0].crop[3] and cuts[0].speed == 2.0
    assert cuts[1].clip.name == "earth.mp4"                                        # scene 2 had no clip: reuses one
    assert cuts[2].clip.name == "sun.mp4" and cuts[2].speed == 0.5 and cuts[2].loop   # 3 s clip for a 6.7 s scene
    assert any("fade=out" in fx for fx in cuts[2].effects)
    assert cuts[3].clip == cuts[0].clip and cuts[3].src_start == cuts[0].src_start and cuts[3].flash_in
    secs = e["music"]["sections"]
    gone = next(w["start_s"] for ln in json.loads((d / "voice.json").read_text("utf-8"))["lines"]
                for w in ln["words"] if w["w"] == "Gone.")
    assert [m for _, _, m in secs] == ["full", "filtered", "quiet", "stop", "full"] and secs[2][1] == gone
    assert got["work"] == settings.media / "work" / vid and (d / "music.wav").exists()
    assert e["checks"]["loudness_ok"] and e["checks"]["length_matches_voice"] and e["credits"] == "Visuals: NASA SVS."
    assert any("reuses earth.mp4" in n for n in e["notes"]) and any("loops" in n for n in e["notes"])
    lib = json.loads((settings.root / "data" / "music" / "library.json").read_text("utf-8"))
    assert lib[-1]["file"] == f"production/{vid}/music.wav" and lib[-1]["licence"].startswith("our own work")
    assert editor.ShortsEditor().run_on(Ctx(settings, db, FakeRunner([])), now=NOW) == e   # done: no new calls


# ---------------------------------------------------------------- reviewer
def test_scan_output_is_parsed():
    from ytp.team.reviewer import parse_scan
    v = ("[blackdetect @ 0] black_start:26.79 black_end:27.94 black_duration:1.15\n"
         "[freezedetect @ 0] lavfi.freezedetect.freeze_start: 4.5\n[freezedetect @ 0] lavfi.freezedetect.freeze_end: 6.25\n")
    a = "  Integrated loudness:\n    I:         -14.3 LUFS\n  True peak:\n    Peak:       -1.4 dBFS\n"
    assert parse_scan(v, a) == {"black": [(26.79, 27.94)], "frozen": [(4.5, 6.25)], "lufs": -14.3, "true_peak": -1.4}


@pytest.fixture
def edited(ready_to_edit, db, monkeypatch):
    from ytp.team import editor
    settings, vid, d = ready_to_edit
    monkeypatch.setattr(editor.ShortsEditor, "probe", staticmethod(
        lambda p: (1080, 1920, 20.05) if p.name == "short.mp4" else (3840, 2160, 100.0)))
    disc = np.zeros((270, 480), np.uint8)
    disc[100:170, 200:280] = 200
    monkeypatch.setattr(editor.ShortsEditor, "frame", staticmethod(lambda clip, at: disc))
    monkeypatch.setattr(editor.ShortsEditor, "assemble",
                        staticmethod(lambda scenes, voice, music, lines, work, out: out.write_bytes(b"video") or out))
    monkeypatch.setattr(editor.ShortsEditor, "measure", staticmethod(lambda p: -14.0))
    plan = {"scenes": [{"n": n, "headline": "No SUN ☀️", "move": "drift", "look": "natural", "enter": "cut",
                        "exit": "black_at_word" if n == 3 else "cut", "black_word": "Gone." if n == 3 else None,
                        "music": "full", "speed": 1.0} for n in (1, 2, 3)],
            "loop_back": False, "bpm": 132, "idea": "steady cuts then black"}
    editor.ShortsEditor().run_on(Ctx(settings, db, FakeRunner([plan])), now=NOW)
    led = {"earth.mp4": {"licence": "NASA media usage guidelines"}, "sun.mp4": {"licence": "NASA media usage guidelines"}}
    (settings.media / "footage" / "licences.json").write_text(json.dumps(led), "utf-8")
    return settings, vid, d


def test_reviewer_merges_measurements_and_frame_review(edited, db, monkeypatch):
    from ytp.team import reviewer
    settings, vid, d = edited
    monkeypatch.setattr(reviewer.Reviewer, "probe", staticmethod(lambda p: (1080, 1920, 20.05)))
    monkeypatch.setattr(reviewer.Reviewer, "grab", staticmethod(
        lambda video, at, out: (out.parent.mkdir(parents=True, exist_ok=True), out.write_bytes(b"\xff\xd8\xff jpg"))[1] and out))
    gone = 12 + 5 * (20 - 12 - 0.5) / 6
    monkeypatch.setattr(reviewer.Reviewer, "measure", staticmethod(lambda p: {
        "black": [(gone + 0.05, 20.0), (5.0, 6.0)], "frozen": [], "lufs": -14.4, "true_peak": -0.3}))
    issue = lambda frame, **kw: {"frame": frame, "kind": kw.get("kind", "baked_text"), "severity": kw.get("sev", "high"),
                                 "what": "a date stamp in the bottom-left corner", "fix": kw.get("fix", "crop_edge"),
                                 "search": kw.get("search"), "edge": kw.get("edge", "bottom"),
                                 "new_headline": kw.get("nh")}
    base = {"scores": {"hook": 8, "visuals": 6, "story": 7, "text_and_captions": 8, "pacing": 7},
            "summary": "Strong hook and a great cut to black, but footage text must go.",
            "best_moment": "the cut to black on Gone.", "top_fixes": ["crop the date stamp"]}
    bad = {**base, "verdict": "ready", "scenes": [
        {"n": 1, "score": 8, "matches_line": True, "issues": [issue(99)]},
        {"n": 2, "score": 5, "matches_line": False, "issues": [issue(2, fix="replace_clip", edge=None)]},
        {"n": 3, "score": 7, "matches_line": True, "issues": []}]}
    good = {**base, "verdict": "ready", "scenes": [
        {"n": 1, "score": 8, "matches_line": True, "issues": []},
        {"n": 2, "score": 5, "matches_line": False,
         "issues": [issue(2, kind="off_topic", sev="medium", fix="replace_clip", edge=None, search="city lights at night")]},
        {"n": 3, "score": 7, "matches_line": True, "issues": [issue(4, sev="low")]}]}
    runner = FakeRunner([bad, good])
    r = reviewer.Reviewer().run_on(Ctx(settings, db, runner), now=NOW)
    first = runner.calls[0]
    assert first["tools"] == [] and len(first["images"]) == 5          # scene 1: 1 frame, scenes 2 and 3: 2 each
    assert "cut to black on 'Gone.'" in first["prompt"]                # the planned black is explained to Claude
    rep = runner.calls[1]["prompt"]
    assert "frame 99 does not exist" in rep and "needs `search`" in rep and "cannot be `ready`" in rep
    m = {c["check"]: c for c in r["measurements"]}
    assert not m["no unplanned black screens"]["ok"] and "5.0-6.0" in m["no unplanned black screens"]["detail"]
    assert not m["no clipping (true peak under -1 dBTP)"]["ok"] and m["every clip has a licence record"]["ok"]
    assert m["music is our own (no copyright claims)"]["ok"] and m["credits for the description"]["ok"]
    assert r["claude_verdict"] == "ready" and r["verdict"] == "fix"     # the unplanned black screen is high severity
    md = (d / "review.md").read_text("utf-8")
    assert "Needs fixes" in md and "crop the bottom edge" in md and "city lights at night" in md
    assert (d / "review" / "f01.jpg").exists() and r["frames"][0]["file"] == "f01.jpg"
    assert reviewer.Reviewer().run_on(Ctx(settings, db, FakeRunner([])), now=NOW) == r    # same cut: not reviewed twice


# ---------------------------------------------------------------- fixer
def test_trim_cuts_one_edge_and_keeps_the_shape():
    from ytp.team.editor import trim
    x, y, w, h = trim((100, 0, 1214, 2160), "bottom")
    assert y == 0 and abs(w / h - 1214 / 2160) < 0.01 and h < 2160 and x > 100
    assert trim((0, 0, 1000, 1000), "left")[0] == 1000 - trim((0, 0, 1000, 1000), "left")[2]


def test_fixer_applies_fixes_recuts_and_rereviews(edited, db, monkeypatch):
    from ytp.media import footage as fs
    from ytp.team import editor, fixer, reviewer
    settings, vid, d = edited
    media = settings.media
    (media / "footage" / "svs4823.mp4").write_bytes(b"x")
    led = json.loads((media / "footage" / "licences.json").read_text("utf-8"))
    led["svs4823.mp4"] = {"source": "svs", "page": "https://science.nasa.gov/svs/draining/", "title": "Draining the Oceans",
                          "credit": "Helen-Nicole Kostis", "credit_line": "NASA's Goddard Space Flight Center Scientific "
                          "Visualization Studio", "licence": "NASA media usage guidelines", "seconds": 37.0}
    (media / "footage" / "licences.json").write_text(json.dumps(led), "utf-8")
    fj = json.loads((d / "footage.json").read_text("utf-8"))
    fj["scenes"][1].update(clip="earth", file=fj["scenes"][0]["file"], title="Spinning Earth")   # scene 2 uses earth
    (d / "footage.json").write_text(json.dumps(fj), "utf-8")
    e = editor.latest(settings.root, vid)
    issue = lambda sev, fix, **kw: {"frame": 1, "kind": "baked_text", "severity": sev, "what": "a date stamp at the bottom",
                                    "fix": fix, "search": kw.get("search"), "edge": kw.get("edge"),
                                    "new_headline": kw.get("nh")}
    review = {"at": "x", "based_on": vid, "edit_at": e["at"], "verdict": "fix", "claude_verdict": "fix",
              "scores": {"hook": 8, "visuals": 4, "story": 7, "text_and_captions": 6, "pacing": 5},
              "scenes": [{"n": 1, "score": 6, "matches_line": True, "issues": [issue("high", "crop_edge", edge="bottom")]},
                         {"n": 2, "score": 3, "matches_line": False,
                          "issues": [issue("high", "replace_clip", search="ocean drain seafloor"),
                                     issue("high", "crop_edge", edge="left")]},
                         {"n": 3, "score": 7, "matches_line": True,
                          "issues": [issue("medium", "change_headline", nh="No SUN ☀️"), issue("low", "change_look")]}],
              "measurements": [{"check": "no unplanned black screens", "ok": True, "severity": "high", "detail": "none"}]}
    (d / "review.json").write_text(json.dumps(review), "utf-8")
    calls = []

    class FakeEditor:
        def run_on(self, ctx, video_id=None, force=False, now=None, reuse_plan=False):
            calls.append(("edit", force, reuse_plan))
            ed = editor.latest(settings.root, vid)
            ed["at"] = "2026-12-23T13:00:00Z"
            (d / "edit.json").write_text(json.dumps(ed), "utf-8")
            return ed

    class FakeReviewer:
        def run_on(self, ctx, video_id=None, force=False, now=None):
            calls.append(("review", force))
            r = {**review, "edit_at": "2026-12-23T13:00:00Z", "verdict": "ready", "scenes": []}
            (d / "review.json").write_text(json.dumps(r), "utf-8")
            return r
    web = fs.Clip("svs999", "svs", "https://science.nasa.gov/svs/x/", "Seafloor map with labels",
                  thumb="https://assets.science.nasa.gov/t.jpg", files=["https://assets.science.nasa.gov/x_1080p30.mp4"])
    monkeypatch.setattr(fixer.Fixer, "editor_cls", FakeEditor)
    monkeypatch.setattr(fixer.Fixer, "reviewer_cls", FakeReviewer)
    monkeypatch.setattr(fixer.Fixer, "search", staticmethod(lambda q: [web.page]))
    monkeypatch.setattr(fixer.Fixer, "fetch", staticmethod(lambda u: web))
    monkeypatch.setattr(fixer.Fixer, "fits", staticmethod(lambda c: c))
    shot = lambda *a: (a[-1].parent.mkdir(parents=True, exist_ok=True), a[-1].write_bytes(b"\xff\xd8\xff j"))[1] and a[-1]
    monkeypatch.setattr(fixer.Fixer, "thumb", staticmethod(lambda url, out: shot(out)))
    monkeypatch.setattr(fixer.Fixer, "grab", staticmethod(lambda video, at, out: shot(out)))
    monkeypatch.setattr(fixer.Fixer, "download", staticmethod(lambda media, c: pytest.fail("library clip needs no download")))
    pick = lambda clip: {"picks": [{"n": 2, "clip": clip, "backup": None, "framing": "fill", "start": "start", "fit": 8,
                                    "why": "the oceans drain away"}], "gaps": []}
    runner = FakeRunner([pick("earth"), pick("svs4823")])   # 'earth' is scene 2's current clip: rejected
    out = fixer.Fixer().run_on(Ctx(settings, db, runner), now=NOW)
    assert "already rejected" in runner.calls[1]["prompt"]
    assert len(runner.calls[0]["images"]) == 4                         # earth, sun, svs4823 from the library + 1 web
    assert calls == [("edit", True, True), ("review", True)]           # re-cut with the same plan, then re-reviewed
    assert out["status"] == "ready" and out["based_on"] == vid and len(out["rounds"]) == 1
    r1 = out["rounds"][0]
    assert r1["before"] == "fix" and r1["after"] == "ready"
    assert "scene 1: crop the bottom edge" in r1["applied"] and "scene 3: headline → No SUN ☀️" in r1["applied"]
    assert not any("left edge" in x for x in r1["applied"])          # scene 2 gets a new clip instead of a crop
    assert not any("look" in x for x in r1["applied"])               # low-severity issues are left alone
    ov = json.loads((d / "fixes.json").read_text("utf-8"))["overrides"]
    assert ov["1"]["crop_edges"] == ["bottom"] and ov["3"]["headline"] == "No SUN ☀️"
    f = json.loads((d / "footage.json").read_text("utf-8"))
    s2 = next(s for s in f["scenes"] if s["n"] == 2)
    assert s2["clip"] == "svs4823" and s2["file"].endswith("svs4823.mp4") and s2["replaced"] == ["earth"]
    assert "Scientific Visualization Studio" in f["description_credit"]


def test_fixer_undoes_a_darkening_look_that_made_a_black_screen():
    from ytp.team.fixer import Fixer
    e = {"plan": {"scenes": [{"n": 1, "look": "natural"}, {"n": 2, "look": "darken"}]},
         "cuts": [{"start_s": 0, "end_s": 3}, {"start_s": 3, "end_s": 10}]}
    rv = {"scenes": [], "measurements": [{"check": "no unplanned black screens", "ok": False, "severity": "high",
                                          "detail": "6.6-10.0 s"}]}
    acts, _ = Fixer().actions(rv, e)
    assert acts == {2: {"replace": [], "why": [], "edges": [], "look": "natural"}}


def test_starfield_has_a_dark_disc_behind_the_globe(tmp_path):
    from PIL import Image
    from ytp.media import shorts_edit as se
    star = se.starfield(tmp_path / "stars.png")
    holed = se.starfield_behind_globe(star, 1.0)
    a = np.asarray(Image.open(holed))
    assert a[se.GLOBE_Y + 540 - 300:se.GLOBE_Y + 540 + 300, 240:840].max() == 0      # no stars inside the planet
    assert np.asarray(Image.open(star)).max() > 0 and a[:300].max() > 0               # stars elsewhere


def test_fixer_rejects_a_neighbours_clip():
    from ytp.schemas import FootagePicks
    from ytp.team.fixer import Fixer
    f = Fixer()
    f._need, f._pool, f._rejected = [3], {"ocean": 1, "forest": 1}, {}
    f._neighbours = {3: {"ocean"}}
    with pytest.raises(Exception, match="scene next to it"):
        f.check_picks(FootagePicks.model_validate({"picks": [{"n": 3, "clip": "ocean", "framing": "fill",
                                                              "start": "start", "fit": 6, "why": "the oceans drain"}]}))


def test_trim_on_a_globe_zooms_evenly():
    from ytp.team.editor import trim
    x, y, w, h = trim((1000, 100, 1000, 1000), "bottom", globe=True)
    assert w == h == 900 and (x, y) == (1050, 150)          # centred: the planet is never sliced


# ---------------------------------------------------------------- packager
def test_packager_writes_a_checked_package_with_credits(edited, db):
    from ytp.team import packager
    settings, vid, d = edited
    (settings.root / "brand" / "rejected_copy.txt").write_text("# rejected\nThe moon keeps its secrets\n", "utf-8")
    good = {"title": "What if Earth lost its oceans tonight? 🌊", "opening": "Under the silver moon, the seas fall silent.\n"
            "Watch the world wake without its oceans.", "hashtags": ["#Shorts", "#Space", "#Earth"],
            "tags": ["what if earth lost its oceans", "space shorts", "earth facts", "ocean", "planet earth"],
            "pinned_comment": "Which piece of Earth would you never let go?", "title_options": ["Earth without oceans", "Seas gone"]}
    bad = {**good, "title": "NASA SHOWS EARTH WITHOUT OCEANS IN 1000 YEARS 🌊🌍",
           "opening": "The moon keeps its secrets. You won't believe this.", "hashtags": ["#NASA", "#space shorts", "#Earth"],
           "pinned_comment": "Tell us in the comments below."}
    runner = FakeRunner([bad, good])
    p = packager.Packager().run_on(Ctx(settings, db, runner), now=NOW)
    rep = runner.calls[1]["prompt"]
    for msg in ("at most one emoji", "not be in capitals", "clickbait", "never NASA or ESA in the title",
                "numbers ['1000']", "must include #Shorts", "no spaces", "no #NASA", "must be a question",
                "rejected by the owner"):
        assert msg in rep, msg
    assert "MoonHeart" in runner.calls[0]["prompt"] or "channel" in runner.calls[0]["prompt"]
    desc = p["description"]
    assert desc.startswith("Under the silver moon") and "#Shorts #Space #Earth" in desc
    assert "Visuals: NASA SVS." in desc and "Music:" not in desc and "AI voice" in desc
    assert "Sources:" in desc and "science.nasa.gov/sun/facts" in desc
    up = p["upload"]
    assert up["status"] == {"privacyStatus": "private", "selfDeclaredMadeForKids": False, "containsSyntheticMedia": False,
                            "embeddable": True, "license": "youtube"}
    assert up["snippet"]["categoryId"] == "28" and up["snippet"]["title"] == good["title"]
    assert p["review_verdict"] == "not reviewed" and (d / "package.md").exists()
    assert packager.Packager().run_on(Ctx(settings, db, FakeRunner([])), now=NOW) == p     # same cut: not redone


# ---------------------------------------------------------------- publisher
def test_youtube_links_are_understood():
    from ytp.team.publisher import youtube_id
    for link in ("https://www.youtube.com/shorts/T256fMkPZp8", "https://youtu.be/T256fMkPZp8?si=x",
                 "https://www.youtube.com/watch?v=T256fMkPZp8&t=3", "https://studio.youtube.com/video/T256fMkPZp8/edit",
                 "T256fMkPZp8"):
        assert youtube_id(link) == "T256fMkPZp8", link
    assert youtube_id("https://example.com/nothing") is None


@pytest.fixture
def packaged(edited, db):
    from ytp.team import packager
    settings, vid, d = edited
    good = {"title": "What if Earth lost its oceans tonight? 🌊", "opening": "Under the silver moon, the seas fall silent.",
            "hashtags": ["#Shorts", "#Space", "#Earth"], "tags": ["earth", "ocean", "space shorts", "planet", "moon"],
            "pinned_comment": "Which piece of Earth would you keep?", "title_options": ["Earth without oceans", "Seas gone"]}
    packager.Packager().run_on(Ctx(settings, db, FakeRunner([good])), now=NOW)
    settings.channel_id = "UCpo6y5fk6I2liMh0IYzeQRg"
    return settings, vid, d


def _review(d, vid, verdict):
    from ytp.team import editor
    e = editor.latest(d.parents[2], vid)
    (d / "review.json").write_text(json.dumps({"based_on": vid, "edit_at": e["at"], "verdict": verdict}), "utf-8")


def test_publisher_gates_and_studio_flow(packaged):
    from ytp.agents.base import AgentFailed
    from ytp.team.publisher import Publisher, ledger
    settings, vid, d = packaged
    _review(d, vid, "fix")
    pub = Publisher(settings)
    st = pub.status()
    assert st["mode"] == "studio" and not st["ready"] and not st["gates"]["approved"] and not st["gates"]["review_ready"]
    with pytest.raises(AgentFailed, match="review says 'fix'"):
        pub.approve()
    with pytest.raises(AgentFailed, match="not approved"):
        pub.kit()
    a = pub.approve(anyway=True, now=NOW)                        # the owner watched it and accepts it knowingly
    assert a["anyway"] and pub.status()["ready"]
    (d / "short.mp4").write_bytes(b"a different cut")             # anything changed after approval voids it
    assert not pub.status()["gates"]["approved"]
    pub.approve(anyway=True, now=NOW)
    (settings.root / "PAUSE").write_text("")
    with pytest.raises(AgentFailed, match="PAUSE"):
        pub.kit()
    (settings.root / "PAUSE").unlink()
    k = pub.kit()
    kit = pathlib.Path(k["folder"])
    assert (kit / "what-if-earth-lost-its-oceans-tonight.mp4").read_bytes() == b"a different cut"
    assert "Visuals: NASA SVS." in (kit / "description.txt").read_text("utf-8")
    assert k["studio"].endswith("/channel/UCpo6y5fk6I2liMh0IYzeQRg/videos/upload?d=ud") and pub.status()["kit"] == k
    with pytest.raises(AgentFailed, match="another channel"):
        pub.done("https://youtube.com/shorts/AAAAAAAAAAA", check=lambda y: {"channel_id": "UCother", "privacy": "public"})
    e = pub.done("https://youtube.com/shorts/BBBBBBBBBBB", now=NOW,
                 check=lambda y: {"channel_id": "UCpo6y5fk6I2liMh0IYzeQRg", "privacy": "public"})
    assert e["checked_on_channel"] and e["url"] == "https://www.youtube.com/shorts/BBBBBBBBBBB"
    assert len(ledger(settings)) == 1 and pub.status()["published"]["youtube_id"] == "BBBBBBBBBBB"
    with pytest.raises(AgentFailed, match="already published"):          # exactly once
        pub.done("https://youtube.com/shorts/CCCCCCCCCCC", check=lambda y: None)
    with pytest.raises(AgentFailed, match="already published"):
        pub.approve(anyway=True)


def test_publisher_api_upload_is_dry_run_and_locked_until_audit(packaged):
    from ytp.agents.base import AgentFailed
    from ytp.team.publisher import Publisher, ledger
    settings, vid, d = packaged
    _review(d, vid, "ready")
    pub = Publisher(settings)
    pub.approve(now=NOW)
    dry = pub.upload()
    assert dry["dry_run"] and dry["body"]["status"]["privacyStatus"] == "private" and not ledger(settings)
    with pytest.raises(AgentFailed, match="unaudited"):
        pub.upload(live=True)
    settings.upload_audited = True
    sent = {}

    class Req:
        def __init__(self, result): self.result = result
        def next_chunk(self): return None, self.result
        def execute(self): return self.result

    class Svc:
        def videos(self): return self
        def commentThreads(self): return self
        def insert(self, part, body, media_body=None):
            sent.setdefault("calls", []).append(body)
            return Req({"id": "DDDDDDDDDDD"})
    import googleapiclient.http as gh
    import unittest.mock as um
    with um.patch.object(gh, "MediaFileUpload", lambda *a, **k: "media"):
        out = pub.upload(live=True, service=Svc(), now=NOW)
    assert out["youtube_id"] == "DDDDDDDDDDD" and out["how"] == "api" and out["comment"].startswith("posted")
    assert sent["calls"][0]["snippet"]["categoryId"] == "28" and sent["calls"][0]["status"]["selfDeclaredMadeForKids"] is False
    assert sent["calls"][1]["snippet"]["topLevelComment"]["snippet"]["textOriginal"] == "Which piece of Earth would you keep?"
    with pytest.raises(AgentFailed, match="already published"):
        pub.upload(live=True, service=Svc())


# ---------------------------------------------------------------- footage-aware remaker
def _patch_web(monkeypatch, tmp_path, search=None):
    from ytp.team import footage
    s, fetch, thumb, download, downloads = _fake_web(tmp_path)
    for name, fn in (("search", search or s), ("fetch", fetch), ("thumb", thumb), ("download", download),
                     ("fits", lambda c: c)):
        monkeypatch.setattr(footage.FootageScout, name, staticmethod(fn))
    return downloads


def footage_scenes(**over):
    clip = lambda n, key, backup=None, fit=8: {"clip": key, "backup_clip": backup, "framing": "globe",
                                               "clip_start": "start", "clip_fit": fit}
    base = remake_answer("x")["scenes"]
    keys = over.get("keys", [("esahubble_v0", "esahubble_v3"), ("esahubble_v1", None), ("esahubble_v2", None)])
    return [{**s, "image_prompt": "", **clip(s["n"], *k)} for s, k in zip(base, keys)]


def test_remaker_writes_around_the_footage_it_found(broken_down, db, monkeypatch, tmp_path):
    from ytp.team import footage, remaker
    settings, best = broken_down
    monkeypatch.setattr(http, "check_url", lambda u, timeout=12: "ok")
    downloads = _patch_web(monkeypatch, tmp_path)
    queries = {"queries": ["earth from space", "ocean currents", "sun corona", "night lights"]}
    bad = remake_answer(best, scenes=footage_scenes(keys=[("svs123", None), ("esahubble_v1", "esahubble_v1"),
                                                          ("esahubble_v1", None, 3)]))
    good = remake_answer(best, scenes=footage_scenes())
    r = FakeRunner([queries, bad, good])
    out = remaker.RemakerAgent().run_on(Ctx(settings, db, r), now=NOW)
    assert r.calls[0]["tools"] == [] and r.calls[0]["images"] is None          # 1. searches, no web tools
    assert len(r.calls[1]["images"]) == 5 and r.calls[1]["tools"] == ["WebSearch", "WebFetch"]
    assert "MODE: footage" in r.calls[1]["prompt"] and "esahubble_v4" in r.calls[1]["prompt"]
    fix = r.calls[2]["prompt"]
    for words in ("must be a key from footage_menu", "backup_clip must be a different", "clip_fit is 3"):
        assert words in fix, words
    assert out["mode"] == "footage" and out["footage_queries"] == queries["queries"]
    d = settings.root / "data" / "remakes" / best
    assert (d / "menu.json").exists() and "Footage: `esahubble_v1`" in (d / "script.md").read_text("utf-8")
    # the Footage scout downloads what the Remaker chose: no Claude call, no new search
    f = footage.FootageScout().run_on(Ctx(settings, db, FakeRunner([])), now=NOW)
    assert f["chosen_by"] == "remaker"
    assert [s["clip"] for s in f["scenes"]] == ["esahubble_v3", "esahubble_v1", "esahubble_v2"]   # v0 failed
    assert downloads[:2] == ["esahubble_v0", "esahubble_v3"] and f["description_credit"].startswith("Visuals: ESA")
    # a re-run (e.g. after a usage limit) reuses the saved menu: no new search call
    again = FakeRunner([good])
    remaker.RemakerAgent().run_on(Ctx(settings, db, again), force=True, now=NOW)
    assert len(again.calls) == 1 and len(again.calls[0]["images"]) == 5


def test_a_topic_without_footage_is_given_up(broken_down, db, monkeypatch, tmp_path):
    from ytp.agents.base import GiveUp
    from ytp.team import remaker
    settings, best = broken_down
    _patch_web(monkeypatch, tmp_path, search=lambda q: [])
    r = FakeRunner([{"queries": ["trees on mars", "forest on mars", "mars trees", "alien trees"]}])
    with pytest.raises(GiveUp, match="only 0 usable"):
        remaker.RemakerAgent().run_on(Ctx(settings, db, r), now=NOW)
    assert len(r.calls) == 1                       # never wrote a script it could not show


def test_footage_scout_repicks_when_the_remakers_clip_will_not_download(broken_down, db, monkeypatch, tmp_path):
    from ytp.team import footage, remaker
    settings, best = broken_down
    monkeypatch.setattr(http, "check_url", lambda u, timeout=12: "ok")
    _patch_web(monkeypatch, tmp_path)
    queries = {"queries": ["earth from space", "ocean currents", "sun corona", "night lights"]}
    plan = remake_answer(best, scenes=footage_scenes(keys=[("esahubble_v0", None), ("esahubble_v1", None),
                                                           ("esahubble_v2", None)]))
    remaker.RemakerAgent().run_on(Ctx(settings, db, FakeRunner([queries, plan])), now=NOW)
    pick = {"picks": [{"n": 1, "clip": "esahubble_v4", "backup": None, "framing": "globe", "start": "start",
                       "fit": 7, "why": "the next best planet shot"}]}
    r = FakeRunner([pick])
    f = footage.FootageScout().run_on(Ctx(settings, db, r), now=NOW)
    assert len(r.calls) == 1 and len(r.calls[0]["images"]) == 4          # v0 failed, so it is not offered again
    assert [s["clip"] for s in f["scenes"]] == ["esahubble_v4", "esahubble_v1", "esahubble_v2"]
    assert f["gaps"] == [] and any("picked others from the same menu" in n for n in f["notes"])


def test_headlines_always_fit_the_screen(tmp_path):
    from PIL import Image
    from ytp.media import shorts_edit as se
    lines, size = se.fit_headline("Why don't we FLY AWAY? 🌍")
    assert lines == ["Why don't we FLY AWAY? 🌍"] and size < 96
    assert se.text_width(lines[0], size) <= se.W - 2 * se.TEXT_MARGIN
    long = "The STRAIGHTEST possible path through curved space is an ORBIT 🔄"
    lines, size = se.fit_headline(long)
    assert len(lines) == 2 and " ".join(lines) == long
    assert all(se.text_width(x, size) <= se.W - 2 * se.TEXT_MARGIN for x in lines)
    card = se.text_card(long, tmp_path / "c.png")
    alpha = Image.open(card).getchannel("A")
    box = alpha.getbbox()
    assert box[0] >= se.TEXT_MARGIN - 10 and box[2] <= se.W - se.TEXT_MARGIN + 10


def test_editor_skips_a_clips_own_black_fade_in():
    from ytp.team.editor import ShortsEditor
    e = ShortsEditor()
    e.blacks = lambda clip: [(0.0, 0.84)]
    notes = []
    assert e._skip_black("c.mp4", 0.5, 4.0, 6.0, notes, 3) == pytest.approx(0.89)
    assert "black at 0-0.84 s" in notes[0]
    e.blacks = lambda clip: [(0.0, 0.84), (5.0, 5.5)]
    assert e._skip_black("c.mp4", 0.3, 3.0, 6.0, [], 1) == pytest.approx(0.89)   # fits between the two
    assert e._skip_black("c.mp4", 1.5, 3.0, 6.0, [], 1) == 1.5                    # already clear


def test_remaker_never_ends_on_an_unfinished_line(broken_down, db, monkeypatch):
    from ytp.team import remaker
    settings, best = broken_down
    monkeypatch.setattr(http, "check_url", lambda u, timeout=12: "ok")
    sc = remake_answer(best)["scenes"]
    sc[-1] = {**sc[-1], "narration": "Sunlight takes about eight minutes to reach the oceans, while..."}
    r = FakeRunner([remake_answer(best, scenes=sc), remake_answer(best)])
    remaker.RemakerAgent(mode="animated").run_on(Ctx(settings, db, r), now=NOW)
    assert "is unfinished" in r.calls[1]["prompt"]


def test_kit_uploads_the_voice_only_copy_and_gives_phone_steps(packaged):
    from ytp.team.publisher import Publisher
    settings, vid, d = packaged
    _review(d, vid, "ready")
    (d / "short_voice_only.mp4").write_bytes(b"voice only")
    pub = Publisher(settings)
    pub.approve(now=NOW)
    k = pub.kit()
    kit = pathlib.Path(k["folder"])
    assert (kit / "what-if-earth-lost-its-oceans-tonight.mp4").read_bytes() == b"voice only"
    assert (kit / "what-if-earth-lost-its-oceans-tonight (preview with our phonk).mp4").exists()
    assert k["mode"] == "phone_add_sound" and any("Use this sound" in s for s in k["steps"])


def test_voice_only_copy_has_the_picture_and_only_the_voice(tmp_path):
    import subprocess
    import soundfile as sf
    from ytp.media import shorts_edit as se
    from ytp.media.audio import ffmpeg
    pic = tmp_path / "picture.mp4"
    subprocess.run([ffmpeg(), "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=blue:s=108x192:d=2", "-r", "30",
                    "-pix_fmt", "yuv420p", str(pic)], check=True)
    sf.write(tmp_path / "voice.wav", tone(2.0), 24_000)
    out = se.voice_only(pic, tmp_path / "voice.wav", tmp_path / "v.mp4", 2.0)
    w, h, secs = se.probe(out)
    assert (w, h) == (108, 192) and abs(secs - 2.0) < 0.15


# ---------------------------------------------------------------- NASA library + Wikimedia Commons
def _nasa_api(items, assets):
    def get_json(url, ttl_s=86400, timeout=20):
        if "/asset/" in url:
            return {"collection": {"items": [{"href": h} for h in assets]}}
        return {"collection": {"items": items}}
    return get_json


def test_nasa_library_items_are_parsed_and_filtered(monkeypatch):
    from ytp.media import footage as fs
    base = "http://images-assets.nasa.gov/video/x/x"
    item = lambda title, desc="Saturn's rings from Cassini.", creator="NASA/JPL-Caltech", kind="video": [{
        "data": [{"nasa_id": "x", "title": title, "description": desc, "media_type": kind, "center": "JPL",
                  "secondary_creator": creator, "keywords": ["Saturn"]}],
        "links": [{"href": "https://images-assets.nasa.gov/video/x/x~thumb.jpg", "render": "image"}]}]
    assets = [base + "~orig.mp4", base + "~large.mp4", base + ".srt", base + "~thumb.jpg"]
    monkeypatch.setattr(fs.http, "get_json", _nasa_api(item("Saturn ring dive"), assets))
    c = fs.nasa_fetch(fs.NASA_DETAILS + "x")
    assert not c.problem and c.kind == "video" and c.files == ["https://images-assets.nasa.gov/video/x/x~orig.mp4",
                                                               "https://images-assets.nasa.gov/video/x/x~large.mp4"]
    assert c.credit_line() == "NASA/JPL-Caltech" and c.licence.startswith("NASA Image and Video Library")
    monkeypatch.setattr(fs.http, "get_json", _nasa_api(item("This Week @NASA: Saturn"), assets))
    assert fs.nasa_fetch(fs.NASA_DETAILS + "x").problem == "a show, talk or news item, not footage"
    monkeypatch.setattr(fs.http, "get_json", _nasa_api(item("Saturn", desc="Image © 2024 Some Observatory"), assets))
    assert fs.nasa_fetch(fs.NASA_DETAILS + "x").problem == "credits name a copyright holder"
    monkeypatch.setattr(fs.http, "get_json", _nasa_api(item("Saturn", creator=""), assets))
    assert fs.nasa_fetch(fs.NASA_DETAILS + "x").credit_line() == "NASA"
    assert not fs.NASA_NOT_BROLL.search("High pressure clouds of Jupiter")


def _commons_page(lic, short, w=4000, h=3000, mime="image/jpeg", restrictions="", artist="Jane Doe"):
    meta = {"License": {"value": lic}, "LicenseShortName": {"value": short}, "Artist": {"value": f"<a>{artist}</a>"},
            "Restrictions": {"value": restrictions}, "LicenseUrl": {"value": "https://creativecommons.org/x"},
            "ImageDescription": {"value": "The Andromeda galaxy"}}
    return {"pageid": 42, "title": "File:Andromeda galaxy.jpg", "imageinfo": [{
        "url": "https://upload.wikimedia.org/wikipedia/commons/a/ab/Andromeda_galaxy.jpg", "width": w, "height": h,
        "size": 5_000_000, "mime": mime, "extmetadata": meta,
        "thumburl": "https://upload.wikimedia.org/wikipedia/commons/thumb/a/ab/Andromeda_galaxy.jpg/480px-Andromeda_galaxy.jpg"}]}


def test_wikimedia_keeps_only_free_licences():
    from ytp.media import footage as fs
    u = fs.COMMONS_FILE + "File:Andromeda_galaxy.jpg"
    ok = fs.commons_parse(u, _commons_page("cc-by-4.0", "CC BY 4.0"))
    assert not ok.problem and ok.key == "wm_42" and ok.kind == "image"
    assert ok.files == ["https://upload.wikimedia.org/wikipedia/commons/a/ab/Andromeda_galaxy.jpg",   # 5 MB: original
                        "https://upload.wikimedia.org/wikipedia/commons/thumb/a/ab/Andromeda_galaxy.jpg/1920px-Andromeda_galaxy.jpg"]
    assert ok.credit_line() == "Jane Doe, CC BY 4.0, via Wikimedia Commons" and ok.licence == "CC BY 4.0"
    assert not fs.commons_parse(u, _commons_page("pd", "Public domain")).problem
    assert not fs.commons_parse(u, _commons_page("cc0", "CC0")).problem
    for lic in ("cc-by-sa-4.0", "cc-by-nc-2.0", "cc-by-nd-3.0", "gfdl", ""):
        assert "not free" in fs.commons_parse(u, _commons_page(lic, lic)).problem, lic
    assert fs.commons_parse(u, _commons_page("pd", "PD", restrictions="personality")).problem.startswith("restricted")
    assert fs.commons_parse(u, _commons_page("pd", "PD", w=800, h=600)).problem == "picture too small"
    assert fs.commons_parse(u, _commons_page("pd", "PD", mime="image/svg+xml")).problem.startswith("not a photo")
    v = fs.commons_parse(u, _commons_page("pd", "PD", w=1280, h=720, mime="video/webm"))
    assert v.kind == "video" and not v.problem
    pg = _commons_page("pd", "PD", w=1920, h=1080, mime="video/webm")
    pg["imageinfo"][0]["url"] = "https://upload.wikimedia.org/wikipedia/commons/0/05/Holes.webm?utm_source=x"
    v = fs.commons_parse(u, pg)
    assert v.files == ["https://upload.wikimedia.org/wikipedia/commons/transcoded/0/05/Holes.webm/Holes.webm.1080p.vp9.webm",
                       "https://upload.wikimedia.org/wikipedia/commons/transcoded/0/05/Holes.webm/Holes.webm.720p.vp9.webm",
                       "https://upload.wikimedia.org/wikipedia/commons/0/05/Holes.webm"]


def test_a_photo_becomes_a_clip_in_its_source_folder_with_index_and_thumb(tmp_path, monkeypatch):
    from PIL import Image
    from ytp.media import footage as fs
    def get_file(url, out):
        Image.new("RGB", (1200, 1600), (20, 30, 90)).save(out, "JPEG")
    monkeypatch.setattr(fs, "_get_file", get_file)
    monkeypatch.setattr(fs, "_size", lambda u: None)
    c = fs.commons_parse(fs.COMMONS_FILE + "File:Andromeda_galaxy.jpg", _commons_page("pd", "Public domain"))
    out = fs.download(tmp_path, c)
    lib = tmp_path / "footage"
    assert out == lib / "wikimedia" / "images" / "wm_42.mp4"
    assert (lib / "wikimedia" / "images" / "wm_42.jpg").exists()
    w, h, secs = __import__("ytp.media.shorts_edit", fromlist=["probe"]).probe(out)
    assert (w, h) == (1200, 1600) and abs(secs - fs.STILL_SECONDS) < 0.2
    idx = json.loads((lib / "index.json").read_text("utf-8"))["wm_42"]
    assert idx["kind"] == "image" and idx["file"] == "wikimedia/images/wm_42.mp4" and idx["still"].endswith(".jpg")
    assert (lib / idx["thumb"]).exists() and (lib / "README.md").exists()
    led = json.loads((lib / "licences.json").read_text("utf-8"))["wm_42.mp4"]
    assert led["licence"] == "Public domain" and led["path"] == "wikimedia/images/wm_42.mp4"
    assert fs.library(tmp_path, "andromeda galaxy")[0]["key"] == "wm_42" and fs.library(tmp_path, "jupiter") == []
    again = fs.clip_from_index(idx)                       # a library clip needs no new download
    monkeypatch.setattr(fs, "_get_file", lambda u, o: (_ for _ in ()).throw(AssertionError("downloaded again")))
    assert fs.download(tmp_path, again) == out and json.loads(
        (lib / "licences.json").read_text("utf-8"))["wm_42.mp4"]["credit_line"].startswith("Jane Doe")


def test_old_flat_clips_move_into_source_folders(tmp_path):
    from ytp.media import footage as fs
    lib = tmp_path / "media" / "footage"
    lib.mkdir(parents=True)
    (lib / "svs1.mp4").write_bytes(b"v")
    (lib / "esahubble_x.mp4").write_bytes(b"v")
    (lib / "esahubble_y.part").write_bytes(b"half")
    (lib / "licences.json").write_text(json.dumps({
        "svs1.mp4": {"source": "svs", "title": "Sun", "licence": "NASA", "credit": "", "seconds": 5},
        "esahubble_x.mp4": {"source": "esahubble", "title": "Galaxy", "licence": "CC BY", "credit": "ESA"}}), "utf-8")
    prod = tmp_path / "root" / "data" / "production" / "vid"
    prod.mkdir(parents=True)
    (prod / "footage.json").write_text(json.dumps({"scenes": [{"n": 1, "file": (lib / "svs1.mp4").as_posix()}]}), "utf-8")
    moved = fs.migrate(tmp_path / "media", tmp_path / "root")
    assert len(moved) == 2 and (lib / "nasa-svs" / "videos" / "svs1.mp4").exists()
    assert (lib / "esa-hubble" / "videos" / "esahubble_x.mp4").exists() and not (lib / "esahubble_y.part").exists()
    f = json.loads((prod / "footage.json").read_text("utf-8"))
    assert f["scenes"][0]["file"].endswith("footage/nasa-svs/videos/svs1.mp4")
    led = json.loads((lib / "licences.json").read_text("utf-8"))
    assert led["svs1.mp4"]["path"] == "nasa-svs/videos/svs1.mp4" and "svs1" in json.loads((lib / "index.json").read_text("utf-8"))


def test_nasa_logos_are_skipped_and_commons_music_credits_dropped():
    from ytp.media import footage as fs
    assert fs.NASA_NOT_BROLL.search("KENNEDY SPACE CENTER - This logo for the Gravity Probe B mission")
    assert fs.NASA_NOT_BROLL.search("Apollo 11 mission patch") and fs.NASA_NOT_BROLL.search("NASA seal")
    c = fs.commons_parse(fs.COMMONS_FILE + "File:x.webm",
                         _commons_page("cc-by-4.0", "CC BY 4.0", 1920, 1080, "video/webm", artist="Video: ESO; Music: Zero Project"))
    assert c.credit == "Video: ESO" and "Music" not in c.credit_line()


# ---------------------------------------------------------------- no-voice Shorts
def _text_scene(n, a, b, text, beat="build", **kw):
    s = scene(n, a, b, beat, "", on_screen_text=text, **kw)
    s["delivery"] = {**s["delivery"], "emphasis": []}
    return s


def test_no_voice_short_tells_the_story_in_text(broken_down, db, monkeypatch):
    import soundfile as sf
    from ytp.team import narrator, remaker
    settings, best = broken_down
    monkeypatch.setattr(http, "check_url", lambda u, timeout=12: "ok")
    good_scenes = [_text_scene(1, 0, 3.2, "You are moving right now 🚀", "hook"),
                   _text_scene(2, 3.2, 9, "The Sun carries every planet around the galaxy", fact_ids=["f1"]),
                   _text_scene(3, 9, 16, "Sunlight still takes about 8 minutes to reach the oceans", "payoff",
                               fact_ids=["f1"])]
    bad_scenes = [_text_scene(1, 0, 3.2, "You are moving right now through the whole galaxy", "hook"),
                  {**scene(2, 3.2, 4.5, on_screen_text="The Sun carries every planet around the galaxy and more"),
                   "fact_ids": ["f1"]},
                  _text_scene(3, 4.5, 16, "", "payoff", fact_ids=["f1"])]
    r = FakeRunner([remake_answer(best, scenes=bad_scenes), remake_answer(best, scenes=good_scenes)])
    out = remaker.RemakerAgent(mode="animated", voice=False).run_on(Ctx(settings, db, r), now=NOW)
    assert "NO VOICE" in r.calls[0]["prompt"]
    fix = r.calls[1]["prompt"]
    for words in ("hook: at most 6 words", "leave narration empty", "need", "every scene needs on_screen_text"):
        assert words in fix, words
    assert "the voice carries" not in fix and out["voice_over"] is False
    v = narrator.Narrator().run_on(settings.root, None, video_id=best, now=NOW)      # no voice allowance used
    d = narrator.production_dir(settings.root, best)
    audio, sr = sf.read(d / "voice.wav")
    assert v["provider"] == "none" and abs(len(audio) / sr - 16) < 0.01 and not audio.any()
    assert [ln["text"] for ln in v["lines"]][0] == "You are moving right now 🚀"
    assert v["lines"][1]["words"][0]["start_s"] >= 3.2 and v["lines"][1]["words"][-1]["end_s"] <= 9
