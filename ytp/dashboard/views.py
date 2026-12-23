"""Human-readable views for the dashboard: what the agents are doing, how the channel is doing,
what the market says. No ids, no file paths, no session numbers."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

from .. import comms
from ..config import Settings
from ..db import DB
from ..intel import store as istore
from ..youtube import auth as yauth
from ..youtube.sync import load_snapshot

FRIENDLY = {
    "scout": ("Scout", "Collects trending space Shorts and videos every 3 hours"),
    "picker": ("Picker", "Chooses the top 10 trending Shorts and the best one to remake"),
    "breakdown": ("Breakdown", "Takes the best Short apart, segment by segment"),
    "remaker": ("Remaker", "Writes our own better Short: script, voice direction and animated scenes"),
    "narrator": ("Narrator", "Records the voice-over with your approved voices, timed word by word"),
    "footage": ("Footage scout", "Finds NASA and ESA footage you may use for every scene, with its credit"),
    "cutter": ("Editor", "Cuts the finished Short: headlines, moves, music, captions"),
    "reviewer": ("Reviewer", "Watches the finished Short and lists what to fix before you see it"),
    "fixer": ("Fixer", "Fixes what the Reviewer found, re-cuts and re-checks until the Short is ready"),
    "packager": ("Packager", "Writes the title, description with credits, hashtags, tags and pinned comment"),
    "publisher2": ("Publisher", "Publishes a Short you approved, exactly once"),
    "research": ("Researcher", "Finds the 10 best topics using real demand data"),
    "script": ("Writer", "Writes the English script for the topic you pick"),
    "factcheck": ("Fact-checker", "Checks every claim, number and source on its own"),
    "localise": ("Translator", "Turns the checked script into natural spoken Hindi"),
    "voice": ("Old narrator (retired)", "The old Kokoro voice-over; replaced by the new Narrator"),
    "visuals": ("Visual designer", "Makes the diagrams, animations and thumbnail"),
    "editor": ("Old video editor (retired)", "The old explainer renderer; replaced by the new Editor"),
    "qa": ("Quality checker", "Watches the finished video and blocks anything not good enough"),
    "publisher": ("Publisher", "Uploads the video privately once you approve it"),
    "analytics": ("Analyst", "Measures each video at 2, 7 and 28 days and teaches the team"),
}
PHASE_OF = {"scout": 1, "picker": 1, "breakdown": 1, "remaker": 1, "narrator": 1, "footage": 1, "cutter": 1, "reviewer": 1, "fixer": 1, "packager": 1, "publisher2": 1, "research": 1, "script": 1, "factcheck": 2, "localise": 2, "voice": 2, "visuals": 2, "editor": 2,
            "qa": 3, "publisher": 3, "analytics": 4}
STAGES = [("topic", "Finding topics"), ("researched", "Topic chosen"), ("scripted", "Script written"),
          ("checked", "Facts checked"), ("rendered", "Video made"), ("qa_passed", "Quality passed"),
          ("approved", "You approved"), ("uploaded", "Uploaded"), ("measured", "Measured")]
STAGE_INDEX = {k: i for i, (k, _) in enumerate(STAGES)}
AGENT_FOR_STATE = {"topic": "research", "researched": "script", "scripted": "factcheck",
                   "checked": "voice", "rendered": "qa", "approved": "publisher", "uploaded": "analytics"}
WHO = {"owner": "You", "all": "Everyone", **{k: v[0] for k, v in FRIENDLY.items()}}


def _rows(db: DB, sql: str, *args) -> list[dict]:
    return [dict(r) for r in db.conn.execute(sql, args).fetchall()]


def _data(row) -> dict:
    try:
        return json.loads(row["data"]) if row["data"] else {}
    except ValueError:
        return {}


def built_agents() -> set[str]:
    from ..agents import PHASE_AGENTS
    return set(TEAM_NOW) | {n for classes in PHASE_AGENTS.values() for cls in classes
                                  for n in (*getattr(cls, "members", ()), cls.name)}


def active_agents(s: Settings) -> set[str]:
    from ..agents import agents_for_phase
    return set(TEAM_NOW) | {n for a in agents_for_phase(s.phase).values()
                                  for n in (*getattr(a, "members", ()), a.name)}


def _project_title(job: dict, d: dict) -> str:
    if d.get("chosen_title"):
        return d["chosen_title"]
    when = job["created_at"][:10]
    return f"New video — choosing a topic (started {when})"


def _production_step(s: Settings, key: str) -> str | None:
    jd = s.jobs_dir / key
    for name, f in (("localise", "script_hi.json"), ("voice", "voice.json"), ("visuals", "visuals.json")):
        if not (jd / f).exists():
            return name
    return "editor"


def _waiting(state: str, d: dict, s: Settings, reason: str | None, key: str = "") -> tuple[str, bool]:
    """(what happens next, is it waiting for the owner?)"""
    built = built_agents()
    if state == "checked" and "voice" in active_agents(s):
        step = _production_step(s, key)
        if step is None:
            return "Voice-over and visuals ready — the Video editor is next (being built)", False
        return f"Next: {FRIENDLY[step][0]} — starts on the next run", False
    if state == "failed":
        return f"Stopped: {reason or 'an agent failed'}. Use Retry when you are ready.", True
    if state == "rejected":
        return f"Rejected: {reason or ''}", False
    if state == "researched" and not d.get("chosen_topic"):
        return "Waiting for you: pick one of the 10 topics", True
    if state == "qa_passed":
        return "Waiting for you: watch and approve the video", True
    if state == "rendered" and "qa" not in built:
        return "Video made — watch it on this page. Next: Quality checker (being built — phase 3)", False
    if state == "measured":
        return "Finished — results feed the next videos", False
    agent = AGENT_FOR_STATE.get(state)
    if agent and agent in built and agent not in active_agents(s):
        return f"Next: {FRIENDLY[agent][0]} (built; switches on in phase {PHASE_OF[agent]})", False
    if agent and agent not in built:
        return f"Next: {FRIENDLY[agent][0]} (being built — phase {PHASE_OF[agent]})", False
    if agent:
        return f"Next: {FRIENDLY[agent][0]} — starts on the next run", False
    return "", False


def projects(s: Settings, db: DB) -> list[dict]:
    out = []
    for r in _rows(db, "SELECT * FROM jobs ORDER BY created_at DESC"):
        d = _data(r)
        state = r["state"]
        stage = STAGE_INDEX.get(r["prev_state"] if state in ("failed", "rejected") else state, 0)
        nxt, needs_you = _waiting(state, d, s, r["reason"], r["id"])
        running = db.conn.execute("SELECT agent FROM agent_runs WHERE job_id=? AND status='running' "
                                  "AND ended_at IS NULL ORDER BY id DESC LIMIT 1", (r["id"],)).fetchone()
        if running:
            nxt = f"{FRIENDLY.get(running[0], (running[0],))[0]} is working on it now"
        out.append({"key": r["id"], "title": _project_title(r, d), "stage": stage, "stage_name": STAGES[stage][1],
                    "state": state, "next": nxt, "needs_you": needs_you, "working": bool(running),
                    "updated": r["updated_at"], "started": r["created_at"]})
    return out


def _topics(s: Settings, job_id: str) -> list[dict]:
    p = s.jobs_dir / job_id / "topics.json"
    try:
        rep = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    out = []
    for i, t in enumerate(rep.get("topics", []), 1):
        m = (t.get("measured") or {})
        wk = m.get("wikipedia") or {}
        out.append({"n": i, "title": t.get("title_idea"), "question": t.get("question"),
                    "angle": t.get("angle"), "evidence": t.get("evidence") or [],
                    "category": t.get("category"), "score": t.get("rank_score"),
                    "why_now": t.get("why_now"), "hook": t.get("hook"),
                    "who": t.get("who_is_curious"), "risks": t.get("risks") or t.get("flop_risk"),
                    "evergreen": t.get("evergreen"),
                    "readers_90d": wk.get("en_views_90d"), "hindi_readers_90d": wk.get("hi_views_90d"),
                    "sources": [x.get("url") if isinstance(x, dict) else x for x in (t.get("sources") or [])][:5],
                    "data_evidence": t.get("data_evidence")})
    return out


def _script(s: Settings, job_id: str) -> dict | None:
    p = s.jobs_dir / job_id / "script.json"
    try:
        sc = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    scenes = sc.get("scenes", [])
    words = sum(len(x.get("narration", "").split()) for x in scenes)
    return {"titles": sc.get("title_options", []), "description": sc.get("description"),
            "minutes": round(words / 150, 1), "words": words, "structure": sc.get("structure_label"),
            "scenes": [{"narration": x.get("narration"), "visual": x.get("on_screen_visual")} for x in scenes],
            "misconception": sc.get("misconception")}


def exchanges(s: Settings, job_id: str, agent: str | None = None) -> list[dict]:
    """Each LLM exchange: what the agent was asked, what it answered, whether code accepted it."""
    d = s.jobs_dir / job_id / "trace"
    out = []
    for p in sorted(d.glob("*.json")) if d.exists() else []:
        try:
            t = json.loads(p.read_text(encoding="utf-8"))
        except ValueError:
            continue
        if agent and t.get("agent") != agent:
            continue
        meta = t.get("meta") or {}
        out.append({"agent": WHO.get(t.get("agent"), t.get("agent")), "at": t.get("at"),
                    "step": "Fixing its answer" if t.get("kind") == "repair" else
                            {"CandidatesOutput": "Brainstorming ideas", "TopicsOutput": "Analysing the data",
                             "ScriptOutput": "Writing the script"}.get(t.get("kind"), "Working"),
                    "accepted": bool(t.get("valid")), "why_sent_back": t.get("validation_errors"),
                    "seconds": round((meta.get("duration_ms") or 0) / 1000) or None,
                    "asked": t.get("prompt"), "answered": t.get("response")})
    return out


def project(s: Settings, db: DB, key: str) -> dict | None:
    row = db.conn.execute("SELECT * FROM jobs WHERE id=?", (key,)).fetchone()
    if not row:
        return None
    d = _data(row)
    base = next((p for p in projects(s, db) if p["key"] == key), None)
    timeline = [{"what": f"{STAGES[STAGE_INDEX[t['to_state']]][1]}" if t["to_state"] in STAGE_INDEX
                 else t["to_state"].capitalize(), "by": WHO.get(t["actor"], t["actor"].capitalize()),
                 "at": t["at"], "note": t["reason"]}
                for t in _rows(db, "SELECT * FROM transitions WHERE job_id=? ORDER BY id", key)]
    return {**base, "chosen_topic": d.get("chosen_topic"), "your_note": d.get("owner_observation"),
            "timeline": timeline, "topics": _topics(s, key), "script": _script(s, key),
            "topic_intel": istore.read_json(s.jobs_dir / key / "topic_intel.json"),
            "avoided": [a["title"] for a in __import__("ytp.learning", fromlist=["avoid_list"]).avoid_list(s)],
            "conversation": conversation(db, key), "exchanges": exchanges(s, key), "media": media(s, key)}


def conversation(db: DB, job_id: str | None = None, limit: int = 300) -> list[dict]:
    if job_id:
        rows = _rows(db, "SELECT * FROM messages WHERE job_id=? ORDER BY id", job_id)
    else:
        rows = _rows(db, "SELECT * FROM messages ORDER BY id DESC LIMIT ?", limit)
    titles = {r["id"]: _project_title(r, _data(r)) for r in _rows(db, "SELECT * FROM jobs")}
    kinds = {"question": "asks", "handoff": "hands over", "warning": "warns", "lesson": "lesson for everyone",
             "answer": "answers", "request": "asks for", "note": "notes"}
    return [{"from": WHO.get(m["sender"], m["sender"].capitalize()), "to": WHO.get(m["recipient"], m["recipient"].capitalize()),
             "kind": kinds.get(m["kind"], m["kind"]), "text": m["body"], "at": m["created_at"],
             "open": m["resolved_at"] is None and m["recipient"] == "owner", "answer": m["resolution"],
             "video": titles.get(m["job_id"]) if m["job_id"] else "All videos", "id": m["id"]} for m in rows]


def agents(s: Settings, db: DB) -> list[dict]:
    built, active = built_agents(), active_agents(s)
    titles = {r["id"]: _project_title(r, _data(r)) for r in _rows(db, "SELECT * FROM jobs")}
    out = []
    for role in comms.TEAM:
        name, does = FRIENDLY.get(role.name, (role.name, role.does))
        runs = _rows(db, "SELECT * FROM agent_runs WHERE agent=? ORDER BY id DESC", role.name)
        last = runs[0] if runs else None
        if role.name not in built:
            status, line = "planned", f"Being built (phase {PHASE_OF[role.name]})"
        elif role.name not in active:
            status, line = "off", f"Built and tested; switches on in phase {PHASE_OF[role.name]}"
        elif last and last["status"] == "running" and not last["ended_at"]:
            status, line = "working", f"Working on “{titles.get(last['job_id'], 'a video')}”"
        elif last and last["status"] == "ok":
            status, line = "idle", f"Last finished “{titles.get(last['job_id'], 'a video')}”"
        elif last:
            status, line = "problem", f"Last run failed: {(last['detail'] or last['status'])[:160]}"
        else:
            status, line = "idle", "Ready — has not run yet"
        latest = exchanges(s, last["job_id"], role.name)[-1:] if last else []
        sent = db.conn.execute("SELECT COUNT(*) FROM messages WHERE sender=?", (role.name,)).fetchone()[0]
        got = db.conn.execute("SELECT COUNT(*) FROM messages WHERE recipient IN (?, 'all')", (role.name,)).fetchone()[0]
        brief = s.briefs_dir / role.brief
        out.append({"key": role.name, "name": name, "does": does, "status": status, "line": line,
                    "last_at": (last or {}).get("ended_at") or (last or {}).get("started_at"),
                    "runs": len(runs), "ok": sum(1 for r in runs if r["status"] == "ok"),
                    "failed": sum(1 for r in runs if r["status"] not in ("ok", "running")),
                    "takes_in": role.consumes, "gives_out": role.produces, "messages_sent": sent,
                    "messages_received": got, "kept_apart_from": [WHO.get(x, x) for x in sorted(comms.INDEPENDENCE.get(role.name, []))],
                    "latest_exchange": latest[0] if latest else None,
                    "instructions": brief.read_text(encoding="utf-8") if brief.exists() else ""})
    st = istore.read_json(s.intel_dir / "status.json") or {}
    out.insert(0, {"key": "market", "name": "Market scanner", "does": "Every 3 hours, measures what is working on "
                   "YouTube in our niche and throws away what is irrelevant", "status": "problem" if st.get("problem") and not st.get("ok") else ("idle" if st else "planned"),
                   "line": (st.get("problem") if st.get("problem") else f"Last scan kept {st.get('kept', 0)} of {st.get('seen', 0)} videos") if st else "Waiting for its first scan",
                   "last_at": st.get("at"), "runs": None, "takes_in": "public YouTube data",
                   "gives_out": "category ranking, format lessons, recommendations", "latest_exchange": None,
                   "instructions": "", "kept_apart_from": []})
    return out


def channel(s: Settings) -> dict:
    """Our channel: signed-in analytics when connected, else public numbers from the market scan."""
    snap = load_snapshot(s)
    intel = istore.read_json(s.intel_dir / "insights.json") or {}
    own = (intel.get("own") or {})
    out = {"connected": yauth.status(s), "synced_at": (snap or {}).get("synced_at"),
           "errors": (snap or {}).get("errors") or {}, "public": own.get("latest"), "history": own.get("history", [])}
    if snap:
        ch = snap.get("channel") or {}
        sn, st = ch.get("snippet") or {}, ch.get("statistics") or {}
        br = (ch.get("brandingSettings") or {}).get("channel") or {}
        titles = {v["id"]: v["snippet"]["title"] for v in snap.get("videos") or []}
        out.update({
            "name": sn.get("title"), "handle": sn.get("customUrl"),
            "picture": ((sn.get("thumbnails") or {}).get("medium") or (sn.get("thumbnails") or {}).get("default") or {}).get("url"),
            "subscribers": st.get("subscriberCount"), "views": st.get("viewCount"), "video_count": st.get("videoCount"),
            "last_28": snap.get("totals_28d") or {}, "lifetime": snap.get("totals_lifetime") or {},
            "daily": snap.get("daily") or [], "countries": snap.get("countries") or [],
            "traffic": snap.get("traffic_sources") or [], "devices": snap.get("devices") or [],
            "videos": [{"title": v["snippet"]["title"], "url": f"https://youtu.be/{v['id']}",
                        "published": v["snippet"].get("publishedAt"), "privacy": v.get("status", {}).get("privacyStatus"),
                        "views": v.get("statistics", {}).get("viewCount"), "likes": v.get("statistics", {}).get("likeCount"),
                        "comments": v.get("statistics", {}).get("commentCount")} for v in snap.get("videos") or []],
            "top_videos": [{**r, "title": titles.get(r.get("video"), "A video")} for r in snap.get("top_videos") or []],
            "playlists": [{"title": p["snippet"]["title"], "videos": p["contentDetails"]["itemCount"]}
                          for p in snap.get("playlists") or []],
            "keywords": br.get("keywords"), "description": sn.get("description"),
        })
    return out


def market(s: Settings) -> dict:
    d = s.intel_dir
    pulled = d / ".pulled_at"
    return {"insights": istore.read_json(d / "insights.json"), "status": istore.read_json(d / "status.json"),
            "pulled_at": pulled.read_text(encoding="utf-8").strip() if pulled.exists() else None,
            "has_key": bool(_fresh_key(s))}


def _fresh_key(s: Settings) -> str | None:
    from dotenv import dotenv_values
    return dotenv_values(s.root / ".env").get("YOUTUBE_API_KEY") or s.youtube_api_key


def home(s: Settings, db: DB) -> dict:
    ps = projects(s, db)
    m = market(s)
    ins = m["insights"] or {}
    ch = channel(s)
    open_q = [c for c in conversation(db) if c["open"]]
    return {
        "channel": {"name": ch.get("name") or s.channel_name, "subscribers": ch.get("subscribers") or (ch.get("public") or {}).get("subs"),
                    "views": ch.get("views") or (ch.get("public") or {}).get("views"),
                    "videos": ch.get("video_count") or (ch.get("public") or {}).get("videos"),
                    "watch_minutes": (ch.get("lifetime") or {}).get("estimatedMinutesWatched"),
                    "connected": ch["connected"]["token_file"], "picture": ch.get("picture")},
        "needs_you": [p for p in ps if p["needs_you"]] , "questions": open_q,
        "working": [p for p in ps if p["working"]], "projects": ps[:6],
        "agents": [{k: a[k] for k in ("name", "status", "line", "last_at")} for a in agents(s, db)],
        "market": None if not ins or ins.get("empty") else {
            "coverage": ins["coverage"], "top": ins["categories"][:3], "recommendations": ins["recommendations"][:4]},
        "market_status": m["status"], "paused": s.pause_file.exists(), "phase": s.phase,
        "pipeline_running": pipeline_running(s),
    }


# ---------------------------------------------------------------- actions
def pick(s: Settings, db: DB, key: str, n: int, why: str = "") -> str:
    from ..learning import record_pick
    from ..states import State
    job = db.get_job(key)
    if job.state != State.RESEARCHED:
        raise ValueError("a topic can be picked only after research and before writing starts")
    topics = json.loads((s.jobs_dir / key / "topics.json").read_text(encoding="utf-8"))["topics"]
    if not 1 <= n <= len(topics):
        raise ValueError(f"choose 1-{len(topics)}")
    t = topics[n - 1]
    db.update_data(key, chosen_topic=t, chosen_title=t["title_idea"])
    rank = record_pick(db, key, t.get("candidate_id", ""), why)
    if why or (rank and rank != 1):
        db.post_message(None, "owner", "research", "lesson",
                        f"Owner picked '{t['title_idea']}' (ranked #{rank} of {len(topics)})"
                        + (f" because: {why}" if why else "") + ". Learn this taste.")
    for m in _rows(db, "SELECT id FROM messages WHERE job_id=? AND recipient='owner' AND resolved_at IS NULL", key):
        db.resolve_message(m["id"], f"picked: {t['title_idea']}")
    from ..intel import deepdive
    try:                                   # analyse the topic on YouTube right away (best effort)
        a = deepdive.for_job(s, key, t)
        if a and not a.get("empty"):
            return f"{t['title_idea']} — analysed {a['coverage']['videos']} YouTube videos on it"
    except Exception as e:                 # the writer tries again later
        return f"{t['title_idea']} (YouTube analysis will run with the writer: {e})"
    return t["title_idea"]


def reply(db: DB, msg_id: int, text: str) -> None:
    row = db.conn.execute("SELECT * FROM messages WHERE id=?", (msg_id,)).fetchone()
    if not row:
        raise ValueError("that message no longer exists")
    text = text.strip()[:2000]
    if not text:
        raise ValueError("write an answer first")
    db.post_message(row["job_id"], "owner", row["sender"], "handoff",
                    f"Owner's answer to your question \"{row['body'][:200]}\": {text}")
    db.resolve_message(msg_id, text)


def retry(db: DB, key: str) -> None:
    db.retry(key)


def note(db: DB, key: str, text: str) -> None:
    text = text.strip()[:1000]
    if not text:
        raise ValueError("write something first")
    db.update_data(key, owner_observation=text)
    db.post_message(key, "owner", "script", "handoff", f"Owner's personal observation: {text}")


def _run_lock(s: Settings) -> Path:
    return s.root / "data" / "pipeline_run.pid"


def pipeline_running(s: Settings) -> bool:
    p = _run_lock(s)
    if not p.exists():
        return False
    try:
        pid = int(p.read_text().strip())
    except ValueError:
        return False
    if sys.platform == "win32":
        r = subprocess.run(["tasklist", "/FI", f"PID eq {pid}", "/NH"], capture_output=True, text=True)
        return str(pid) in r.stdout
    try:
        import os
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def start_pipeline(s: Settings) -> str:
    if s.pause_file.exists():
        raise ValueError("the pipeline is paused; resume it first")
    if pipeline_running(s):
        return "already running"
    log = open(s.root / "logs" / "dashboard_run.log", "ab")
    flags = subprocess.CREATE_NEW_PROCESS_GROUP if sys.platform == "win32" else 0
    proc = subprocess.Popen([sys.executable, "-m", "ytp", "run"], cwd=s.root, stdout=log, stderr=log,
                            stdin=subprocess.DEVNULL, creationflags=flags)
    _run_lock(s).write_text(str(proc.pid))
    return "started"


# ---------------------------------------------------------------- topic deep-dives
def _slug(text: str) -> str:
    import re
    s = re.sub(r"[^\w\u0900-\u097F]+", "-", text.lower()).strip("-")
    return (s or "topic")[:60]


def deepdive_run(s: Settings, topic: str, hindi: str = "") -> dict:
    from ..intel import deepdive
    topic = topic.strip()[:120]
    if len(topic) < 3:
        raise ValueError("type a topic first")
    key = _fresh_key(s)
    out = deepdive.deep_dive(key, topic, [topic, f"{topic} explained"], [hindi.strip()] if hindi.strip() else None)
    d = s.intel_dir / "deepdives"
    d.mkdir(parents=True, exist_ok=True)
    (d / f"{_slug(topic)}.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    return {"slug": _slug(topic), "videos": (out.get("coverage") or {}).get("videos", 0)}


def deepdives(s: Settings) -> list[dict]:
    d = s.intel_dir / "deepdives"
    out = []
    for p in sorted(d.glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True) if d.exists() else []:
        a = istore.read_json(p) or {}
        out.append({"slug": p.stem, "topic": a.get("topic"), "at": a.get("generated_at"),
                    "videos": (a.get("coverage") or {}).get("videos", 0)})
    return out


def deepdive_get(s: Settings, slug: str) -> dict | None:
    p = (s.intel_dir / "deepdives" / f"{_slug(slug)}.json")
    return istore.read_json(p) if p.exists() else None


def avoid(s: Settings, title: str, reason: str = "") -> None:
    from ..learning import add_avoid
    title = title.strip()[:200]
    if not title:
        raise ValueError("no topic given")
    add_avoid(s, title, reason.strip()[:300] or "owner: never suggest this")


def discard(s: Settings, db: DB, key: str, reason: str = "") -> None:
    from ..states import State
    job = db.get_job(key)
    if job.state != State.RESEARCHED or job.data.get("chosen_topic"):
        raise ValueError("only a topic list you have not picked from yet can be discarded")
    db.post_message(None, "owner", "research", "lesson",
                    "Owner discarded a whole topic list" + (f": {reason.strip()}" if reason.strip() else "")
                    + ". Bring genuinely different ideas next time, built on the YouTube evidence.")
    db.transition(key, State.RESEARCHED, State.REJECTED, actor="owner",
                  reason="owner discarded these topics" + (f": {reason.strip()[:200]}" if reason.strip() else ""))


# ---------------------------------------------------------------- autopilot
_installed_cache: dict = {"at": 0.0, "value": False}


def autopilot_view(s: Settings, db: DB) -> dict:
    import time
    from .. import autopilot as ap
    from ..intel.taxonomy import LABELS
    if time.time() - _installed_cache["at"] > 60:
        try:
            _installed_cache.update(at=time.time(), value=ap.installed())
        except Exception:
            _installed_cache.update(at=time.time(), value=False)
    lock = s.root / "data" / "autopilot.lock"
    from ..team import pilot
    return {"config": ap.load(s), "installed": _installed_cache["value"], "running": lock.exists(),
            "team": pilot.view(s),
            "history": ap.history(s), "started_this_week": ap.started_this_week(db),
            "categories": [{"key": k, "label": v} for k, v in LABELS.items()]}


def autopilot_save(s: Settings, patch: dict) -> str:
    from .. import autopilot as ap
    cfg = ap.save(s, {k: v for k, v in patch.items() if k in ap.DEFAULTS})
    msg = "saved"
    if cfg["enabled"] and not _installed_cache["value"]:
        try:
            msg = ap.install(s)
            _installed_cache.update(at=0.0)
        except Exception as e:
            msg = f"saved, but the hourly task could not be installed: {e}"
    return msg


def autopilot_tick_now(s: Settings) -> str:
    if (s.root / "data" / "autopilot.lock").exists():
        return "already working"
    log = open(s.root / "logs" / "autopilot.log", "ab")
    flags = subprocess.CREATE_NEW_PROCESS_GROUP if sys.platform == "win32" else 0
    subprocess.Popen([sys.executable, "-m", "ytp", "autopilot", "tick"], cwd=s.root, stdout=log, stderr=log,
                     stdin=subprocess.DEVNULL, creationflags=flags)
    return "autopilot started a check; this page updates as it works"


# ---------------------------------------------------------------- narrator and visual designer
def media(s: Settings, key: str) -> dict | None:
    jd = s.jobs_dir / key
    voice, vis = istore.read_json(jd / "voice.json"), istore.read_json(jd / "visuals.json")
    hi, ren = istore.read_json(jd / "script_hi.json"), istore.read_json(jd / "render" / "render.json")
    if not (voice or vis or hi):
        return None
    return {"voice": voice, "visuals": vis, "render": ren, "hindi_title": (hi or {}).get("title_hi"),
            "hindi": [{"id": x["id"], "text": x["narration_hi"]} for x in (hi or {}).get("scenes", [])]}


def voices(s: Settings) -> dict:
    from ..agents.voice import chosen, sample_dir, voice_order
    from ..media import tts
    return {"chosen": chosen(s.root), "backup": {l: (voice_order(s.root, l) + [None])[1] for l in ("en", "hi")},
            "model_ready": tts.ready(s.root),
            "samples": [{"lang": lang, "voice": v, "label": tts.VOICE_LABEL.get(v, v),
                         "ready": (sample_dir(s.root) / f"{lang}-{v}.wav").exists()}
                        for lang, vs in tts.CANDIDATES.items() for v in vs]}


def voice_choose(s: Settings, body: dict) -> str:
    from ..agents.voice import choose
    choose(s.root, str(body.get("lang")), str(body.get("voice")))
    return "voice saved"


def voice_sample_file(s: Settings, name: str):
    from ..agents.voice import sample_dir
    from ..media import tts
    ok = {f"{l}-{v}.wav" for l, vs in tts.CANDIDATES.items() for v in vs}
    p = sample_dir(s.root) / name
    return p if name in ok and p.is_file() else None


# ---------------------------------------------------------------- the rebuilt team
_team_procs: dict = {}
TEAM_NOW = {"scout": "Scout started: about a minute", "picker": "Picker started: about 2 minutes",
            "breakdown": "Breakdown started: about 3 minutes",
            "remaker": "Remaker started: about 5 to 10 minutes (it checks a source for every fact)",
            "narrator": "Narrator started: about a minute",
            "footage": "Footage scout started: about 3 to 6 minutes (it downloads the clips)",
            "cutter": "Editor started: about 2 to 4 minutes (it renders the Short)",
            "reviewer": "Reviewer started: about 2 minutes",
            "fixer": "Fixer started: about 5 to 15 minutes (it re-cuts and re-reviews up to twice)",
            "packager": "Packager started: about a minute"}


def shorts(s: Settings) -> dict:
    from ..team import breakdown, picker, scout
    st = istore.read_json(s.intel_dir / "scout" / "status.json")
    cat = scout.load(s.intel_dir)
    items = cat.get("items", {})
    return {"scout": st, "tracked": len(items), "shorts": sum(1 for i in items.values() if i.get("short")),
            "videos": sum(1 for i in items.values() if not i.get("short")),
            "channels_watched": sum(1 for c in cat.get("channels", {}).values() if c.get("watch")),
            "channels_seen": len(cat.get("channels", {})),
            "picks": picker.latest(s.root),
            "breakdown": breakdown.latest(s.root),
            "busy": {k: p.poll() is None for k, p in _team_procs.items()}}


PRODUCTION_FILES = {"voice.wav": "audio/wav", "short.mp4": "video/mp4", "music.wav": "audio/wav"}


def production_file(s: Settings, vid: str, name: str):
    """Only known output files of a production folder; nothing else on disk is reachable."""
    import re as _re
    if not _re.fullmatch(r"[\w-]{11}", vid) or name not in PRODUCTION_FILES:
        return None
    p = s.root / "data" / "production" / vid / name
    return (p, PRODUCTION_FILES[name]) if p.is_file() else None


def team_run(s: Settings, which: str) -> str:
    if which not in TEAM_NOW:
        raise ValueError("unknown agent")
    p = _team_procs.get(which)
    if p is not None and p.poll() is None:
        return "already working"
    log = open(s.root / "logs" / f"{which}.log", "ab")
    flags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
    _team_procs[which] = subprocess.Popen([sys.executable, "-m", "ytp", which], cwd=s.root, stdout=log, stderr=log,
                                          stdin=subprocess.DEVNULL, creationflags=flags)
    return TEAM_NOW[which]


def publish_status(s: Settings) -> dict | None:
    from ..team.publisher import Publisher
    try:
        return Publisher(s).status()
    except Exception:  # noqa: BLE001 - nothing to publish yet
        return None


def publish_action(s: Settings, action: str, body: dict) -> dict:
    """approve / unapprove / kit / done, from the owner's clicks on the dashboard."""
    from ..agents.base import AgentFailed
    from ..team.publisher import Publisher
    pub = Publisher(s)
    try:
        if action == "approve":
            pub.approve(anyway=bool(body.get("anyway")))
            return {"result": "approved"}
        if action == "unapprove":
            pub.unapprove()
            return {"result": "approval removed"}
        if action == "kit":
            return {"result": "upload kit ready", "kit": pub.kit()}
        if action == "done":
            e = pub.done(str(body.get("link", "")))
            return {"result": "recorded: " + e["url"]}
    except AgentFailed as e:
        return {"error": str(e).replace("publisher: ", "")}
    return {"error": "unknown action"}


def remake(s: Settings) -> dict:
    from ..team import breakdown, editor, fixer, footage, narrator, packager, remaker, reviewer
    b = breakdown.latest(s.root)
    r = remaker.latest(s.root)
    return {"remake": r, "breakdown": b and b["video"], "voice": r and narrator.latest(s.root, r["based_on"]),
            "footage": r and footage.latest(s.root, r["based_on"]),
            "edit": r and editor.latest(s.root, r["based_on"]),
            "review": r and reviewer.latest(s.root, r["based_on"]),
            "fixes": r and fixer.latest(s.root, r["based_on"]),
            "package": r and packager.latest(s.root, r["based_on"]),
            "publish": r and publish_status(s),
            "busy": {k: p.poll() is None for k, p in _team_procs.items()}}
