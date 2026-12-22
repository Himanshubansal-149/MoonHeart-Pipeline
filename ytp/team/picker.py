"""Picker: the top 10 trending Shorts to learn from, and the best one to remake.

Code ranks every tracked Short from the Scout's numbers (speed now, speed overall, reach beyond the
channel's size, likes). Claude then chooses 10 from the best 40 by remake potential, under our rules
(animation only, verifiable facts, no other people's footage or songs). Code checks the choice.
Output: data/picks/<time>.json and data/picks/latest.json (with each video's full description and tags).
"""
from __future__ import annotations

import json
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from ..agents.base import SAFETY, AgentFailed, Ctx, LLMAgent, SemanticError, atomic_write
from ..schemas import PickerOutput
from . import scout

CANDIDATES = 40
REPEAT_DAYS = 30
LANG_OK = re.compile(r"[A-Za-z\u0900-\u097F]")
OTHER_SCRIPT = re.compile(r"[\u0980-\u09FF\u0A00-\u0DFF\u0600-\u06FF\u0E00-\u0E7F\u3040-\u30FF\u4E00-\u9FFF\uAC00-\uD7AF]")


def _pct(values: list[float | None]) -> list[float]:
    """Percentile rank 0..1 (missing values count as the median)."""
    present = sorted(v for v in values if v is not None)
    if not present:
        return [0.5] * len(values)
    out = []
    for v in values:
        if v is None:
            out.append(0.5)
        else:
            out.append(sum(1 for p in present if p <= v) / len(present))
    return out


def readable(it: dict) -> bool:
    """English or Hindi titles only (we cannot judge or remake a Bengali or Arabic hook well)."""
    t = it.get("title", "")
    return len(OTHER_SCRIPT.findall(t)) <= 2 and bool(LANG_OK.search(t))


def rank(d: Path, now: datetime | None = None) -> list[dict]:
    now = now or datetime.now(timezone.utc)
    cat = scout.load(d)
    rows = []
    for it in cat["items"].values():
        if not it.get("short") or it.get("reference") or not readable(it):
            continue
        m = scout.metrics(it, cat["channels"], now)
        if m["views"] < 20_000:
            continue
        rows.append({**it, "m": m})
    cols = {
        "recent": _pct([r["m"]["recent_views_per_hour"] for r in rows]),
        "speed": _pct([r["m"]["views_per_hour"] for r in rows]),
        "reach": _pct([r["m"]["views_per_sub"] for r in rows]),
        "likes": _pct([r["m"]["like_rate"] for r in rows]),
    }
    for i, r in enumerate(rows):
        r["score"] = round(100 * (0.35 * cols["recent"][i] + 0.30 * cols["speed"][i] + 0.25 * cols["reach"][i]
                                  + 0.10 * cols["likes"][i]), 1)
    return sorted(rows, key=lambda r: r["score"], reverse=True)


def picks_dir(root: Path) -> Path:
    return root / "data" / "picks"


def recent_best(root: Path, now: datetime) -> list[str]:
    out = []
    cutoff = (now - timedelta(days=REPEAT_DAYS)).strftime("%Y%m%d")
    for p in sorted(picks_dir(root).glob("2*.json")):
        if p.stem[:8] >= cutoff:
            try:
                out.append(json.loads(p.read_text(encoding="utf-8"))["best"]["id"])
            except (ValueError, KeyError):
                continue
    return out


def references(root: Path) -> list[dict]:
    p = root / "refrence" / "reference_videos.json"
    try:
        refs = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    return [{"title": r["title"], "views": r.get("views"), "seconds": r.get("duration"),
             "description": (r.get("description") or "")[:200]} for r in refs]


class PickerAgent(LLMAgent):
    name = "picker"
    schema = PickerOutput
    tools: list[str] = []
    max_turns = 4

    def pick(self, ctx: Ctx, now: datetime | None = None) -> dict:
        now = now or datetime.now(timezone.utc)
        root = ctx.settings.root
        ranked = rank(ctx.settings.intel_dir, now)
        if len(ranked) < 15:
            raise AgentFailed(f"picker: only {len(ranked)} trending Shorts tracked so far; the Scout needs to run first")
        avoid = set(recent_best(root, now))
        cands = [r for r in ranked if r["id"] not in avoid][:CANDIDATES]
        self._ids = {r["id"] for r in cands}
        self._avoid = avoid
        task = {
            "niche": "Space & astronomy",
            "owner_reference_shorts (the style the owner wants)": references(root),
            "candidates (ranked by code from measured numbers; score 0-100)": [{
                "id": r["id"], "score": r["score"], "title": r["title"], "seconds": r["seconds"],
                "channel": r["channel"], "description": r["description"][:500], "tags": r["tags"][:15],
                **{k: r["m"][k] for k in ("views", "age_days", "views_per_hour", "recent_views_per_hour",
                                          "channel_subs", "views_per_sub", "like_rate")}} for r in cands],
            "never_pick_again (we already made these)": sorted(avoid),
        }
        brief = (root / "agents" / "picker.md").read_text(encoding="utf-8")
        prompt = "\n\n".join([SAFETY, "YOUR BRIEF:\n" + brief,
                              "TASK INPUT:\n" + json.dumps(task, ensure_ascii=False, indent=1),
                              self.output_contract()])
        self._trace_dir = picks_dir(root) / "trace"
        out, _, _ = self.ask(ctx, prompt, PickerOutput, self.check_pick)
        by_id = {r["id"]: r for r in cands}
        top = []
        for p in sorted(out.top10, key=lambda p: p.rank):
            r = by_id[p.id]
            top.append({**p.model_dump(), "url": f"https://www.youtube.com/shorts/{p.id}", "title": r["title"],
                        "channel": r["channel"], "seconds": r["seconds"], "description": r["description"],
                        "tags": r["tags"], "published": r["published"], "score": r["score"], "numbers": r["m"]})
        result = {"at": now.strftime("%Y-%m-%dT%H:%M:%SZ"), "niche": "space",
                  "considered": len(ranked), "shown_to_picker": len(cands), "top10": top,
                  "best": next(t for t in top if t["id"] == out.best_id), "best_reason": out.best_reason}
        d = picks_dir(root)
        d.mkdir(parents=True, exist_ok=True)
        text = json.dumps(result, indent=2, ensure_ascii=False)
        atomic_write(d / f"{now:%Y%m%d-%H%M}.json", text)
        atomic_write(d / "latest.json", text)
        return result

    def check_pick(self, out: PickerOutput) -> Any:
        problems = []
        ids = [p.id for p in out.top10]
        unknown = [i for i in ids if i not in self._ids]
        if unknown:
            problems.append(f"these ids are not in the candidates: {unknown}; pick only from the list")
        if len(set(ids)) != 10:
            problems.append("the 10 picks must be 10 different videos")
        if sorted(p.rank for p in out.top10) != list(range(1, 11)):
            problems.append("ranks must be exactly 1 to 10")
        if out.best_id not in ids:
            problems.append("best_id must be one of your 10 picks")
        if out.best_id in self._avoid:
            problems.append("best_id was already made; choose another")
        subjects: dict[str, int] = {}
        for p in out.top10:
            key = p.subject.lower().strip()
            subjects[key] = subjects.get(key, 0) + 1
        crowded = [s for s, n in subjects.items() if n > 2]
        if crowded:
            problems.append(f"more than 2 picks about the same subject: {crowded}")
        if problems:
            raise SemanticError("; ".join(problems))
        return out


def latest(root: Path) -> dict | None:
    try:
        return json.loads((picks_dir(root) / "latest.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
