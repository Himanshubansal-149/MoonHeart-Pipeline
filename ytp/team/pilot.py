"""Autopilot for the team: every hour it moves one Short forward, from trending Shorts to "ready for your approval".

Order: Scout → Picker → Breakdown → Remaker → Narrator → Footage scout → Editor → Reviewer → Fixer → Packager.
It stops there: publishing always waits for the owner (see publisher.py).

- One Short at a time. Its progress lives in data/pilot.json, so a tick that stops (usage limit, laptop asleep,
  an error) carries on next hour from the same step. Every agent is idempotent: a step already done is skipped.
- A new Short starts only when this week's budget allows (per_week) and not too many finished Shorts are
  already waiting for the owner (max_waiting).
- Claude's usage limit: stop cleanly and wait for the reset. Another error: retry the step next hour, at most
  MAX_TRIES times, then give that Short up and record why.
- PAUSE file: nothing runs.
"""
from __future__ import annotations

import json
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Callable

from .. import autopilot as ap
from ..agents.base import AgentFailed, Ctx, GiveUp, atomic_write
from ..config import Settings
from ..db import DB
from ..llm import TransientLLMError, UsageLimitReached

STAGES = ["scout", "picker", "breakdown", "remaker", "narrator", "footage", "cutter", "reviewer", "fixer", "packager"]
NAMES = {"scout": "Scout", "picker": "Picker", "breakdown": "Breakdown", "remaker": "Remaker", "narrator": "Narrator",
         "footage": "Footage scout", "cutter": "Editor", "reviewer": "Reviewer", "fixer": "Fixer", "packager": "Packager"}
MAX_TRIES = 3
SCOUT_FRESH_H = 3


def state_file(s: Settings) -> Path:
    return s.root / "data" / "pilot.json"


def load_state(s: Settings) -> dict:
    try:
        st = json.loads(state_file(s).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        st = {}
    return {"current": st.get("current"), "runs": st.get("runs", [])}


def save_state(s: Settings, st: dict) -> None:
    state_file(s).parent.mkdir(parents=True, exist_ok=True)
    atomic_write(state_file(s), json.dumps(st, indent=2, ensure_ascii=False))


def _iso(t: datetime) -> str:
    return t.strftime("%Y-%m-%dT%H:%M:%SZ")


def started_this_week(st: dict, now: datetime) -> int:
    cut = _iso(now - timedelta(days=7))
    runs = st["runs"] + ([st["current"]] if st["current"] else [])
    return sum(1 for r in runs if r["started"] >= cut and r.get("status") != "failed")


def waiting_for_owner(s: Settings, st: dict) -> list[str]:
    """Finished Shorts the owner has not published yet."""
    from .publisher import ledger
    done = {x["based_on"] for x in ledger(s)}
    return [r["vid"] for r in st["runs"] if r.get("status") == "awaiting_approval" and r["vid"] not in done]


class Pilot:
    def __init__(self, s: Settings, db: DB, runner, now: datetime | None = None):
        self.s, self.db = s, db
        self.ctx = Ctx(s, db, runner)
        self.now = now or datetime.now(timezone.utc)

    # ---------------------------------------------------------------- the steps
    def step(self, name: str, run: dict) -> str:
        s, ctx, vid = self.s, self.ctx, run.get("vid")
        if name == "scout":
            from . import scout
            st = json.loads((s.intel_dir / "scout" / "status.json").read_text(encoding="utf-8")) \
                if (s.intel_dir / "scout" / "status.json").exists() else {}
            at = st.get("at")
            if at and datetime.fromisoformat(at.replace("Z", "+00:00")) > self.now - timedelta(hours=SCOUT_FRESH_H):
                return "trending Shorts are fresh"
            if not s.youtube_api_key:
                raise AgentFailed("no YOUTUBE_API_KEY in .env")
            r = scout.run(s.intel_dir, s.root, s.youtube_api_key)
            return f"saw {r.get('new_videos_seen', '?')} new videos, kept {r.get('kept', '?')}"
        if name == "picker":
            from .picker import PickerAgent
            p = PickerAgent().pick(ctx, now=self.now)
            run["vid"] = p["best"]["id"]
            run["original"] = p["best"]["title"]
            return f"best to remake: {p['best']['title']}"
        if name == "breakdown":
            from .breakdown import BreakdownAgent
            b = BreakdownAgent().run_on(ctx, video_id=vid, now=self.now)
            return f"{len(b['segments'])} segments"
        if name == "remaker":
            from .remaker import RemakerAgent
            r = RemakerAgent().run_on(ctx, video_id=vid, now=self.now)
            run["title"] = r["title"]
            return f"our Short: {r['title']} ({r['seconds']:g} s)"
        if name == "narrator":
            from .narrator import Narrator
            v = Narrator().run_on(s.root, s.gemini_api_key, video_id=vid)
            return f"voice {v['voice']}, {v['seconds']:g} s"
        if name == "footage":
            from .footage import FootageScout
            f = FootageScout().run_on(ctx, video_id=vid, now=self.now)
            return f"{sum(1 for x in f['scenes'] if x['clip'])} of {len(f['scenes'])} scenes have footage"
        if name == "cutter":
            from .editor import ShortsEditor
            e = ShortsEditor().run_on(ctx, video_id=vid, now=self.now)
            return f"cut: {e['checks']['seconds']:g} s, {e['checks']['lufs']} LUFS"
        if name == "reviewer":
            from .reviewer import Reviewer
            r = Reviewer().run_on(ctx, video_id=vid, now=self.now)
            run["verdict"] = r["verdict"]
            return f"review: {r['verdict']}"
        if name == "fixer":
            from .reviewer import latest
            if (latest(s.root, vid) or {}).get("verdict") == "ready":
                return "nothing to fix"
            from .fixer import Fixer
            f = Fixer().run_on(ctx, video_id=vid, now=self.now)
            run["verdict"] = f["status"]
            return f"after fixing: {f['status']}"
        if name == "packager":
            from .packager import Packager
            p = Packager().run_on(ctx, video_id=vid, now=self.now)
            return f"title: {p['title']}"
        raise ValueError(name)

    # ---------------------------------------------------------------- one tick
    def tick(self, step: Callable[[str, dict], str] | None = None) -> dict:
        step = step or self.step
        cfg = ap.load(self.s)
        entry = {"at": _iso(self.now), "did": []}
        say = entry["did"].append
        if not cfg["enabled"]:
            say("autopilot is off")
            return entry
        if self.s.pause_file.exists():
            say("the PAUSE file is present: nothing ran")
            ap.record(self.s, entry)
            return entry
        if self.s.limit_file.exists():
            until = float(self.s.limit_file.read_text().strip() or 0)
            if until > time.time():
                say(f"waiting for Claude's usage limit to reset ({datetime.fromtimestamp(until):%H:%M})")
                ap.record(self.s, entry)
                return entry
            self.s.limit_file.unlink(missing_ok=True)
        if not ap._acquire(self.s):
            say("the previous check is still working")
            ap.record(self.s, entry)
            return entry
        try:
            st = load_state(self.s)
            run = st["current"]
            if run is None:
                waiting = waiting_for_owner(self.s, st)
                n = started_this_week(st, self.now)
                if len(waiting) >= cfg["max_waiting"]:
                    say(f"{len(waiting)} finished Short(s) are waiting for your approval; no new one until you "
                        "publish or reject them")
                elif n >= cfg["per_week"]:
                    say(f"this week's {cfg['per_week']} Shorts are started; the next one starts next week")
                else:
                    run = {"started": _iso(self.now), "stage": 0, "tries": 0, "vid": None, "log": []}
                    st["current"] = run
                    say(f"started a new Short ({n + 1} of {cfg['per_week']} this week)")
            while run is not None and run["stage"] < len(STAGES):
                if self.s.pause_file.exists():
                    say("the PAUSE file appeared: stopped cleanly between steps")
                    break
                name = STAGES[run["stage"]]
                try:
                    msg = step(name, run)
                except UsageLimitReached as e:
                    until = e.reset_epoch or (time.time() + 3600)
                    self.s.limit_file.write_text(str(until))
                    say(f"{NAMES[name]}: Claude's usage limit reached; carrying on after "
                        f"{datetime.fromtimestamp(until):%H:%M}")
                    break
                except TransientLLMError as e:
                    say(f"{NAMES[name]}: Claude is busy ({str(e)[:80]}); trying again next hour")
                    break
                except Exception as e:  # noqa: BLE001 - one Short's failure must not stop the autopilot
                    run["tries"] += 1
                    why = f"{type(e).__name__}: {str(e)[:300]}"
                    run["log"].append({"at": _iso(self.now), "step": name, "error": why})
                    if run["tries"] >= MAX_TRIES or isinstance(e, GiveUp):
                        run.update(status="failed", failed_at=name, ended=_iso(self.now))
                        st["runs"].append(run)
                        st["current"] = run = None
                        say(f"{NAMES[name]}: this Short is given up "
                            f"({'it cannot work' if isinstance(e, GiveUp) else f'failed {MAX_TRIES} times'}): {why}")
                    else:
                        say(f"{NAMES[name]} failed (try {run['tries']} of {MAX_TRIES}), retrying next hour: {why}")
                    break
                run["log"].append({"at": _iso(self.now), "step": name, "did": msg})
                say(f"{NAMES[name]}: {msg}")
                run["stage"] += 1
                run["tries"] = 0
                save_state(self.s, st)
            if run is not None and run["stage"] >= len(STAGES):
                run.update(status="awaiting_approval", ended=_iso(self.now))
                st["runs"].append(run)
                st["current"] = None
                say(f"“{run.get('title', run['vid'])}” is ready for your approval (review: "
                    f"{run.get('verdict', '?')}): open the dashboard to watch it and publish")
            save_state(self.s, st)
        finally:
            ap._release(self.s)
        ap.record(self.s, entry)
        return entry


def view(s: Settings) -> dict:
    st = load_state(s)
    now = datetime.now(timezone.utc)
    cur = st["current"]
    return {"current": cur and {**cur, "step": STAGES[cur["stage"]] if cur["stage"] < len(STAGES) else "done",
                                "step_name": NAMES.get(STAGES[min(cur["stage"], len(STAGES) - 1)]),
                                "of": len(STAGES)},
            "recent": list(reversed(st["runs"][-8:])), "started_this_week": started_this_week(st, now),
            "waiting": waiting_for_owner(s, st), "steps": [NAMES[x] for x in STAGES]}
