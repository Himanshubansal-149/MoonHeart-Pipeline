"""What the channel has already made: past titles, script structures, similarity helpers."""
from __future__ import annotations

import json
import re
from difflib import SequenceMatcher

from .config import Settings
from .db import DB
from .states import State

STOP = set("a an the to of for in on with and or your you how use using free ai tool tools".split())


def tokens(s: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9]+", s.lower()) if w not in STOP}


def similarity(a: str, b: str) -> float:
    """Meaningful-word overlap; near-identical strings (typos, reordering) also count."""
    ta, tb = tokens(a), tokens(b)
    jac = len(ta & tb) / len(ta | tb) if ta | tb else 0.0
    seq = SequenceMatcher(None, a.lower(), b.lower()).ratio()
    return max(jac, seq if seq >= 0.9 else 0.0)


def is_duplicate(title: str, past: list[str], threshold: float = 0.6) -> str | None:
    for p in past:
        if similarity(title, p) >= threshold:
            return p
    return None


def past_titles(db: DB, settings: Settings, exclude_job: str | None = None) -> list[str]:
    """Titles of topics the owner picked (any job not rejected) plus script titles."""
    titles: list[str] = []
    for j in db.list_jobs():
        if j.id == exclude_job or j.state == State.REJECTED:
            continue
        if t := j.data.get("chosen_title"):
            titles.append(t)
        sp = settings.jobs_dir / j.id / "script.json"
        if sp.exists():
            try:
                titles += json.loads(sp.read_text(encoding="utf-8")).get("title_options", [])[:1]
            except json.JSONDecodeError:
                pass
    return list(dict.fromkeys(titles))


def past_structures(db: DB, settings: Settings, exclude_job: str | None = None, limit: int = 5) -> list[dict]:
    out = []
    for j in reversed(db.list_jobs()):
        sp = settings.jobs_dir / j.id / "script.json"
        if j.id == exclude_job or not sp.exists():
            continue
        try:
            s = json.loads(sp.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            continue
        out.append({
            "title": (s.get("title_options") or [""])[0],
            "structure": s.get("structure_label"),
            "scene_count": len(s.get("scenes", [])),
            "visual_sequence": [sc.get("visual_type") for sc in s.get("scenes", [])],
            "opening": " ".join((s.get("scenes") or [{}])[0].get("narration", "").split()[:25]),
        })
        if len(out) >= limit:
            break
    return out
