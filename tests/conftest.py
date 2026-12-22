import json
import shutil
from pathlib import Path

import pytest

from ytp.config import load_settings
from ytp.db import DB
from ytp.llm import LLMResult

REPO = Path(__file__).resolve().parent.parent


@pytest.fixture
def settings(tmp_path):
    shutil.copytree(REPO / "agents", tmp_path / "agents")
    (tmp_path / ".env").write_text("YTP_PHASE=1\nPEXELS_API_KEY=supersecretvalue123\n")
    s = load_settings(tmp_path)
    seed_market(s)
    return s


def seed_market(s):
    """Research builds ideas from the market scan, so every test starts with one (fake YouTube)."""
    from datetime import datetime, timezone
    from ytp.intel import run as irun
    from ytp.signals import http
    from tests.test_intel import fake_youtube
    now = datetime.now(timezone.utc)
    real = http.get_json
    http.get_json = fake_youtube(now)
    try:
        irun.run_once(s.intel_dir, "k", now=now)
    finally:
        http.get_json = real


@pytest.fixture
def db(settings):
    d = DB(settings.db_path)
    yield d
    d.close()


class FakeRunner:
    """Returns queued answers; records every call so tests can inspect prompts and flags."""

    def __init__(self, answers):
        self.answers = list(answers)
        self.calls = []

    def run(self, prompt, *, tools, max_turns, resume=None, images=None):
        self.calls.append({"prompt": prompt, "tools": tools, "resume": resume, "images": images})
        a = self.answers.pop(0)
        if isinstance(a, Exception):
            raise a
        text = a if isinstance(a, str) else json.dumps(a)
        return LLMResult(text=text, session_id="sess-1")


TITLES = [
    "Why the sky on Mars turns blue at sunset",
    "How UPI moves money between banks in seconds",
    "What really happens when you delete a file",
    "Why airplanes leave white lines across the sky",
    "How noise cancelling headphones erase sound",
    "Why your phone battery slowly loses capacity",
    "How GPS knows where you are within metres",
    "Why ocean water is salty but rivers are not",
    "How touchscreens feel your finger through glass",
    "Why the Moon always shows us the same face",
]


CATS = ["space", "technology", "internet_computing", "earth_weather", "physics",
        "technology", "space", "earth_weather", "physics", "space"]


def candidate(i, title=None):
    return {
        "id": f"c{i:02d}", "title_idea": title or (TITLES[i] if i < 10 else f"Extra candidate question {i} explained"),
        "question": f"How does phenomenon {i} actually work?", "category": CATS[i % 10],
        "evergreen": i % 2 == 0, "wikipedia_articles": [f"Article {i}"], "youtube_queries": [f"how thing {i} works"],
        "timely_hook": None, "origin": "trending_video", "evidence": ["v:v01", "cat:space"],
        "angle": "explains the part the trending videos skip",
    }


def candidates_output(n=18, titles=None):
    return {"candidates": [candidate(i, (titles or {}).get(i)) for i in range(n)],
            "ideation_notes": "mixed evergreen and timely"}


def topic(i, title=None):
    return {
        "candidate_id": f"c{i:02d}",
        "title_idea": title or TITLES[i],
        "alt_titles": [f"Alt title {i} one", f"Alt title {i} two"],
        "thumbnail_text": "IT KNEW FIRST",
        "hook": f"Your phone knew about phenomenon {i} before you did.",
        "question": f"How does phenomenon {i} actually work?",
        "category": CATS[i],
        "who_is_curious": "students and curious adults",
        "search_phrasing": [f"why does thing{i} happen"],
        "search_phrasing_hi": [f"thing{i} kaise kaam karta hai"],
        "why_now": "A new mission published fresh images recently",
        "evergreen": i % 2 == 0,
        "timely_until": None if i % 2 == 0 else "2027-06-30",
        "emotional_driver": "awe",
        "misconception": "Most people think it is magic",
        "shorts_angles": ["the 10-second surprise"],
        "sources": [f"https://docs.tool{i}.dev/start", f"https://github.com/tool{i}/tool{i}"],
        "authoritative_source_count": 2,
        "visual_plan": "animated diagram plus public-domain images",
        "visualisable_without_presenter": i % 3 != 0,
        "data_evidence": "Wikipedia interest is solid and rising.",
        "flop_risk": "Topic may feel too familiar to some viewers",
        "confidence": "medium",
        "scores": {"demand": 1 + i % 5, "curiosity_gap": 4, "originality": 3, "ease_of_visuals": 4,
                   "global_appeal": 3, "india_appeal": 3, "evergreen_value": 3, "shorts_potential": 3,
                   "accuracy_risk": 2},
        "risks": [],
    }


def topics_output(titles=None):
    return {
        "topics": [topic(i, (titles or {}).get(i)) for i in range(10)],
        "rejected_ideas": [{"idea": "crack paid app", "reason": "piracy"}],
        "analyst_notes": "data and judgement mostly agreed",
        "messages": [
            {"to": "script", "kind": "handoff", "body": "Topic 0 docs changed last month; use the v2 page."},
            {"to": "factcheck", "kind": "warning", "body": "Free-tier limits for Tool1 change often."},
            {"to": "research", "kind": "lesson", "body": "Prefer tools with a stable free tier."},
        ],
        "self_check": [{"rule": "no invented volumes", "passed": True}],
    }


def research_answers(titles=None):
    return [candidates_output(titles=titles), topics_output(titles)]


# ------------------------------------------------------------------ fake network
def fake_get_json(url, ttl_s=86400, timeout=20):
    import re
    import urllib.parse
    if "w/api.php" in url:
        title = urllib.parse.parse_qs(urllib.parse.urlsplit(url).query)["titles"][0]
        n = int(re.findall(r"\d+", title)[0]) if re.findall(r"\d+", title) else 0
        return {"query": {"pages": {str(100 + n): {"title": title,
                "langlinks": [{"lang": "hi", "*": f"Lekh {n}"}] if n % 2 == 0 else []}}}}
    if "/per-article/" in url:
        art = urllib.parse.unquote(url.split("/user/")[1].split("/")[0])
        n = int(re.findall(r"\d+", art)[0]) if re.findall(r"\d+", art) else 1
        base = 100 * (n + 1) if "en.wikipedia" in url else 10 * (n + 1)
        return {"items": [{"views": base + (d if n % 3 == 0 else 0)} for d in range(90)]}
    if "/pageviews/top/" in url:
        return {"items": [{"articles": [{"article": "Main_Page", "views": 9},
                                        {"article": "Solar_eclipse", "views": 5}]}]}
    raise AssertionError(f"unexpected url in test: {url}")


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    from ytp.signals import http
    monkeypatch.setattr(http, "get_json", fake_get_json)
    monkeypatch.setattr(http, "check_url", lambda url, timeout=12: "missing" if "dead" in url else "ok")
    monkeypatch.setattr(http, "CACHE_DIR", None)


def script_output(source="https://docs.tool0.dev/start", words_per_scene=70, scenes=10,
                  observation="the export button hides under the share menu", narration_extra=""):
    filler = " ".join(["word"] * (words_per_scene - 12))
    sc = []
    for i in range(1, scenes + 1):
        sid = f"s{i:02d}"
        text = f"Scene {i} explains a clear step for the viewer to follow now. {filler}"
        if i == 3:
            text = f"One thing the owner noticed: {observation}. " + " ".join(["word"] * (words_per_scene - 14))
        if i == 1 and narration_extra:
            text = narration_extra + " " + text
        sc.append({
            "id": sid, "narration": text, "on_screen_visual": "diagram of light scattering in the air",
            "visual_type": "diagram",
            "source_url": None,
            "claims": [{"text": "The tool is free for personal use", "status": "sourced", "source_url": source}],
        })
    return {
        "title_options": ["Turn Notes Into Slides Free", "Free AI Slides From Your Notes",
                          "Make Slides From Notes With Free AI"],
        "description": "Learn how to turn plain notes into a slide deck with a free tool. Sources below.",
        "tags": ["ai slides", "free ai tools", "tutorial"],
        "chapters": [{"title": "Result", "scene_ids": ["s01"]}, {"title": "Steps", "scene_ids": ["s02", "s03"]}],
        "scenes": sc,
        "misconception": {"myth": "The sky is blue because it reflects the ocean",
                          "correction": "Air molecules scatter blue light more", "source_url": source,
                          "scene_id": "s05"},
        "personal_observation_scene_id": "s03",
        "structure_label": "result-first walkthrough",
        "structure_differs_because": "first video, nothing to differ from",
        "extra_sources": [],
        "messages": [
            {"to": "factcheck", "kind": "handoff", "body": "Script reasoning that must NOT reach factcheck."},
            {"to": "visuals", "kind": "handoff", "body": "Scene 4 needs a zoom on the export menu."},
            {"to": "owner", "kind": "question", "body": "Do you have a paid account? It changes scene 6."},
        ],
        "self_check": [],
    }
