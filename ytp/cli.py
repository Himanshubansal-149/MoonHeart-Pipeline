"""Owner CLI:  python -m ytp <command>"""
from __future__ import annotations

import argparse
import json
import os
import platform
import shutil
import sys

from .config import load_settings
from .db import DB
from .llm import ClaudeRunner, find_claude
from .orchestrator import INACTIVE, Orchestrator
from .states import State, TransitionError


def _ctx():
    s = load_settings()
    return s, DB(s.db_path)


def _runner(s):
    exe = find_claude(s.claude_bin)
    if not exe:
        sys.exit("claude CLI not found. Install Claude Code or set CLAUDE_BIN in .env (see `python -m ytp doctor`).")
    return ClaudeRunner(exe, model=s.claude_model, timeout_s=s.llm_timeout_s)


def cmd_run(a):
    s, db = _ctx()
    if os.environ.get("ANTHROPIC_API_KEY"):
        print("note: ANTHROPIC_API_KEY is set in your shell; it is stripped from every claude call.")
    rep = Orchestrator(s, db, _runner(s)).run(auto_new=not a.no_new, max_steps=a.max_steps)
    for line in rep.progressed:
        print("  done   ", line)
    for line in rep.failed:
        print("  FAILED ", line)
    for line in rep.waiting:
        print("  waiting", line)
    if rep.stopped:
        print("  STOPPED", rep.stopped)
    if not (rep.progressed or rep.failed or rep.waiting or rep.stopped):
        print("Nothing to do.")


def cmd_new(a):
    s, db = _ctx()
    from .orchestrator import new_job_id
    print("created", db.create_job(new_job_id()).id)


def cmd_status(a):
    s, db = _ctx()
    jobs = [db.get_job(a.id)] if a.id else db.list_jobs()
    if not jobs:
        print("No jobs yet. `python -m ytp run` starts one.")
    for j in jobs:
        title = j.data.get("chosen_title", "(topic not picked)")
        print(f"{j.id:15} {j.state.value:11} {title}")
        if j.reason:
            print(f"{'':15} reason: {j.reason[:400]}")
        if a.id:
            for h in db.history(j.id):
                print(f"{'':15} {h['at']} {h['from_state']} -> {h['to_state']} by {h['actor']}"
                      + (f" ({h['reason'][:120]})" if h['reason'] else ""))
    if s.pause_file.exists():
        print("\nPAUSED (PAUSE file present)")
    q = db.messages_for("owner", None)
    open_q = [m for j in jobs for m in db.messages_for("owner", j.id) if m.job_id] + q
    if open_q:
        print(f"\n{len(open_q)} message(s) for you: python -m ytp inbox")


def _load_topics(s, job_id):
    p = s.jobs_dir / job_id / "topics.json"
    if not p.exists():
        sys.exit(f"{job_id} has no topics.json yet; run research first.")
    return json.loads(p.read_text(encoding="utf-8"))["topics"]


def _fmt(n):
    return "-" if n is None else f"{n:,}" if isinstance(n, int) else str(n)


def cmd_topics(a):
    s, db = _ctx()
    p = s.jobs_dir / a.id / "topics.json"
    if not p.exists():
        sys.exit(f"{a.id} has no topics.json yet; run research first.")
    rep = json.loads(p.read_text(encoding="utf-8"))
    cov = rep.get("data_coverage", {})
    print(f"{rep.get('candidates_considered', '?')} candidates considered. Data: Wikipedia "
          f"{'yes' if cov.get('wikipedia') else 'no'}, YouTube {cov.get('youtube') or 'no (add YOUTUBE_API_KEY)'}")
    for i, t in enumerate(rep["topics"], 1):
        sc, m = t["scores"], t.get("measured", {})
        wk, yt = m.get("wikipedia") or {}, m.get("youtube") or {}
        print(f"\n[{i}] {t['title_idea']}    score {t['rank_score']}  ({t['confidence']} confidence)")
        print(f"    hook: {t['hook']}")
        print(f"    thumbnail: \"{t['thumbnail_text']}\"   alt: {' | '.join(t['alt_titles'])}")
        print(f"    {t['category']}, {'evergreen' if t['evergreen'] else 'timely until ' + str(t['timely_until'])}, "
              f"driver: {t['emotional_driver']}")
        print(f"    judgement  demand {sc['demand']} curiosity {sc['curiosity_gap']} original {sc['originality']} "
              f"visuals {sc['ease_of_visuals']} global {sc['global_appeal']} india {sc['india_appeal']} "
              f"shorts {sc['shorts_potential']} accuracy-risk {sc['accuracy_risk']}")
        print(f"    data       wiki EN 90d {_fmt(wk.get('en_views_90d'))}  HI 90d {_fmt(wk.get('hi_views_90d'))}  "
              f"trend {_fmt(wk.get('trend'))}" + (f"  | YT median views {_fmt(yt.get('median_views'))}  best outlier "
              f"{_fmt(yt.get('best_outlier'))}x  uploads/12m {_fmt(yt.get('uploads_last_12m'))}" if yt else ""))
        if a.full:
            print(f"    question: {t['question']}")
            print(f"    evidence: {t['data_evidence']}")
            print(f"    flop risk: {t['flop_risk']}")
            print(f"    shorts: {' | '.join(t['shorts_angles'])}")
            print(f"    misconception: {t['misconception']}")
            top = sorted(t["rank_breakdown"].items(), key=lambda kv: kv[1], reverse=True)
            print(f"    score parts: " + ", ".join(f"{k} {v}" for k, v in top))
            for u, st in t.get("source_status", {}).items():
                print(f"    - [{st}] {u}")
            if t.get("risks"):
                print(f"    risks: {'; '.join(t['risks'])}")
    if not a.full:
        print(f"\n(add --full for evidence, flop risk, shorts, score parts and sources)")


def cmd_pick(a):
    s, db = _ctx()
    job = db.get_job(a.id)
    if job.state != State.RESEARCHED:
        sys.exit(f"{a.id} is {job.state.value}; you can pick only while it is 'researched'.")
    topics = _load_topics(s, a.id)
    if not 1 <= a.n <= len(topics):
        sys.exit(f"choose 1-{len(topics)}")
    t = topics[a.n - 1]
    db.update_data(a.id, chosen_topic=t, chosen_title=t["title_idea"])
    from .learning import record_pick
    rank = record_pick(db, a.id, t.get("candidate_id", ""), a.why)
    if a.why or (rank and rank != 1):
        db.post_message(None, "owner", "research", "lesson",
                        f"Owner picked '{t['title_idea']}' (ranked #{rank} of {len(topics)})"
                        + (f" because: {a.why}" if a.why else "") + ". Learn this taste.")
    print(f"picked: {t['title_idea']}")
    if not job.data.get("owner_observation"):
        print(f'next: python -m ytp note {a.id} "one thing you personally noticed about this topic"')


def cmd_note(a):
    s, db = _ctx()
    db.update_data(a.id, owner_observation=a.text.strip())
    db.post_message(a.id, "owner", "script", "handoff", f"Owner's personal observation: {a.text.strip()}")
    print("saved.")


def cmd_inbox(a):
    s, db = _ctx()
    msgs = db.messages_for(a.agent, None, include_resolved=a.all)
    for j in db.list_jobs():
        msgs += [m for m in db.messages_for(a.agent, j.id, include_resolved=a.all) if m.job_id]
    if not msgs:
        print("Inbox empty.")
    for m in msgs:
        done = " (resolved)" if m.resolved_at else ""
        print(f"#{m.id} [{m.kind}] {m.job_id or 'all jobs'} from {m.sender}{done}\n    {m.body}")


def cmd_reply(a):
    s, db = _ctx()
    row = db.conn.execute("SELECT * FROM messages WHERE id=?", (a.msg_id,)).fetchone()
    if not row:
        sys.exit("no such message")
    db.post_message(row["job_id"], "owner", row["sender"], "handoff",
                    f"Owner's answer to your question \"{row['body'][:200]}\": {a.text}")
    db.resolve_message(a.msg_id, a.text)
    print(f"answer delivered to {row['sender']}.")


def cmd_review(a):
    s, db = _ctx()
    orch = Orchestrator(s, db, llm=None)
    found = False
    for j in db.list_jobs():
        if j.state in (State.MEASURED, State.REJECTED):
            continue
        agent = orch.agents.get(j.state)
        todo = agent.blockers(j, orch.ctx) if agent else []
        if j.state == State.FAILED:
            todo = [f"failed: {(j.reason or '')[:300]}\n      -> python -m ytp retry {j.id}  or  reject {j.id} \"reason\""]
        if j.state == State.QA_PASSED:
            todo = [f"watch jobs/{j.id}/final.mp4, then approve {j.id} or reject {j.id} \"reason\""]
        if todo:
            found = True
            print(f"{j.id} [{j.state.value}] {j.data.get('chosen_title', '')}")
            for t in todo:
                print(f"   - {t}")
    if not found:
        print("Nothing needs you right now.")


def cmd_approve(a):
    s, db = _ctx()
    if s.phase < 3:
        sys.exit("approval (with the file-hash lock) arrives in phase 3.")
    job = db.get_job(a.id)
    try:
        db.transition(a.id, job.state, State.APPROVED, actor="owner", reason="approved by owner")
    except TransitionError as e:
        sys.exit(str(e))
    print("approved.")


def cmd_reject(a):
    s, db = _ctx()
    job = db.get_job(a.id)
    try:
        db.transition(a.id, job.state, State.REJECTED, actor="owner", reason=a.reason)
    except TransitionError as e:
        sys.exit(str(e))
    print("rejected.")


def cmd_retry(a):
    s, db = _ctx()
    try:
        print("back to", db.retry(a.id).state.value)
    except TransitionError as e:
        sys.exit(str(e))


def cmd_pause(a):
    s, _ = _ctx()
    s.pause_file.write_text("paused by owner\n")
    print("PAUSE file created; the pipeline stops before its next step.")


def cmd_resume(a):
    s, _ = _ctx()
    s.pause_file.unlink(missing_ok=True)
    print("PAUSE removed.")


def cmd_doctor(a):
    s, db = _ctx()
    ok = True

    def line(good, label, detail=""):
        nonlocal ok
        ok &= bool(good)
        print(f"  [{'ok' if good else '!!'}] {label}" + (f"  {detail}" if detail else ""))

    print("Environment")
    line(sys.version_info >= (3, 11), "Python 3.11+", platform.python_version())
    line(sys.prefix != sys.base_prefix, "running inside the project venv", sys.prefix)
    line(not os.environ.get("ANTHROPIC_API_KEY"), "ANTHROPIC_API_KEY not set in shell",
         "(it would be stripped anyway, but unset it)" if os.environ.get("ANTHROPIC_API_KEY") else "")
    from dotenv import dotenv_values
    env_keys = {k.upper() for k in dotenv_values(s.root / ".env")}
    line("ANTHROPIC_API_KEY" not in env_keys, ".env has no ANTHROPIC_API_KEY")
    gi = (s.root / ".gitignore").read_text(encoding="utf-8") if (s.root / ".gitignore").exists() else ""
    line(all(x in gi for x in ("secrets/", ".env")), ".gitignore covers secrets/ and .env")
    print("Claude Code")
    exe = find_claude(s.claude_bin)
    line(exe, "claude CLI found", exe or "install Claude Code or set CLAUDE_BIN in .env")
    if exe:
        r = ClaudeRunner(exe)
        missing = r.required_flags_missing()
        line(not missing, "required flags present", ", ".join(missing))
        for f in ("--tools", "--disallowedTools", "--strict-mcp-config", "--max-turns", "--resume"):
            print(f"       {'+' if r.supports(f) else '-'} {f}")
    print("Later phases")
    for tool in ("ffmpeg", "ffprobe"):
        print(f"  [{'ok' if shutil.which(tool) else '..'}] {tool} (needed in phase 2)")
    print("\nAll phase 1 checks passed." if ok else "\nFix the [!!] items above.")


def cmd_dashboard(a):
    from .dashboard.server import serve
    serve(port=a.port, open_browser=not a.no_browser)


def cmd_voice(a):
    from .agents import voice
    from .media import audio, tts
    s = load_settings()
    if a.action == "setup":
        print(tts.setup(s.root)); print("audio tools:", audio.ffmpeg() and "ready")
    elif a.action == "samples":
        for x in voice.make_samples(s.root, force=a.force):
            print(f" {x['lang']}  {x['voice']:<11} {x['label']}")
        print("Listen on the dashboard (Agents > Narrator) and choose one voice per language.")
    elif a.action == "choose":
        if not (a.lang and a.voice):
            sys.exit("usage: python -m ytp voice choose --lang en --voice af_heart")
        print(voice.choose(s.root, a.lang, a.voice))
    print("chosen:", voice.chosen(s.root) or "none yet")


def cmd_visuals(a):
    from .media import cards
    print(cards.font_setup(load_settings().root))


def cmd_autopilot(a):
    from . import autopilot as ap
    s, db = _ctx()
    if a.action == "tick":
        from .team.pilot import Pilot
        e = Pilot(s, db, _runner(s)).tick()
        for line in e["did"]:
            print(" -", line)
        return
    if a.action == "install":
        print(ap.install(s))
    elif a.action == "uninstall":
        print(ap.uninstall())
    elif a.action in ("on", "off"):
        patch = {"enabled": a.action == "on"}
        if a.focus is not None:
            patch["focus"] = a.focus or None
        if a.per_week:
            patch["per_week"] = a.per_week
        if getattr(a, "max_waiting", None):
            patch["max_waiting"] = a.max_waiting
        ap.save(s, patch)
    cfg = ap.load(s)
    from .team.pilot import view
    v = view(s)
    print(f"autopilot {'ON' if cfg['enabled'] else 'off'} | {cfg['per_week']} Shorts/week "
          f"({v['started_this_week']} started this week) | at most {cfg['max_waiting']} waiting for you "
          f"({len(v['waiting'])} now) | hourly task installed: {ap.installed()}")
    if v["current"]:
        c = v["current"]
        print(f"  working on: {c.get('title') or c.get('vid') or 'a new Short'}: step {c['stage'] + 1} of {c['of']} "
              f"({c['step_name']})")


def cmd_scout(a):
    from pathlib import Path
    from .config import load_settings
    from .intel.scan import ScanError
    from .team import scout
    s = load_settings()
    d = Path(a.store).resolve() if a.store else s.intel_dir
    try:
        st = scout.run(d, s.root, s.youtube_api_key)
    except ScanError as e:
        sys.exit(f"problem: {e}")
    print(f"looked at {st['new_videos_seen']} new videos, kept {st['kept']}; tracking {st['tracked']} "
          f"({st['shorts']} Shorts) from {st['watched_channels']} watched channels; {st['quota_used']} quota units")
    for e in st["errors"]:
        print("  note:", e)


def cmd_picker(a):
    from .agents.base import Ctx
    from .team.picker import PickerAgent
    s, db = _ctx()
    r = PickerAgent().pick(Ctx(s, db, _runner(s)))
    print(f"top 10 of {r['considered']} trending Shorts:")
    for t in r["top10"]:
        print(f" {t['rank']:>2}. {t['title'][:70]}  ({t['numbers']['views']:,} views)  {t['url']}")
    print(f"\nbest to remake: {r['best']['title']}\n  {r['best_reason']}")


def cmd_breakdown(a):
    from .agents.base import Ctx
    from .team.breakdown import BreakdownAgent, breakdowns_dir
    s, db = _ctx()
    b = BreakdownAgent().run_on(Ctx(s, db, _runner(s)), video_id=a.id, force=a.again)
    v, sc = b["video"], b["scores"]
    print(f"breakdown of: {v['title']}  ({v['url']})")
    print(f"  {len(b['segments'])} segments; scores: hook {sc['hook']}, visuals {sc['visuals']}, script {sc['script']}, "
          f"sound {sc['sound']}, packaging {sc['packaging']}")
    print(f"  our angle: {b['remake']['angle']}")
    print(f"  report: {breakdowns_dir(s.root) / v['id'] / 'report.md'}")


def cmd_remaker(a):
    from .agents.base import Ctx
    from .team.remaker import RemakerAgent, remakes_dir
    s, db = _ctx()
    r = RemakerAgent(voice=not a.no_voice).run_on(Ctx(s, db, _runner(s)), video_id=a.id, force=a.again)
    print(f"our Short: {r['title']}  ({r['seconds']:g} s, {len(r['scenes'])} scenes, {len(r['facts'])} sourced facts)")
    print(f"  {r['logline']}")
    for sc in r["scenes"]:
        print(f"  {sc['n']:>2}. {sc['start_s']:>4g}-{sc['end_s']:<4g}s [{sc['delivery']['emotion']}] "
              f"{sc['narration'] or '(on screen) ' + sc['on_screen_text']}")
    print(f"  script: {remakes_dir(s.root) / r['based_on'] / 'script.md'}")


def cmd_narrator(a):
    from .config import load_settings
    from .team.narrator import Narrator, production_dir
    s = load_settings()
    v = Narrator().run_on(s.root, s.gemini_api_key, video_id=a.id, force=a.again)
    print(f"voice-over for: {v['title']}")
    print(f"  {v['voice']} ({v['provider']}, {v['model']}), mood {v['mood']}: {v['seconds']:g} s "
          f"(script planned {v['planned_seconds']:g} s)" + (f", {v['words_heard']:.0%} of words heard" if v["words_heard"] else ""))
    for ln in v["lines"]:
        print(f"  {ln['start_s']:>5.2f}-{ln['end_s']:<5.2f}s  {ln['text']}")
    for n in v["notes"]:
        print("  note:", n)
    print(f"  audio: {production_dir(s.root, v['based_on']) / 'voice.wav'}")


def cmd_footage(a):
    from .agents.base import Ctx
    from .team.footage import FootageScout
    from .team.narrator import production_dir
    s, db = _ctx()
    f = FootageScout().run_on(Ctx(s, db, _runner(s)), video_id=a.id, force=a.again)
    print(f"footage for: {f['title']}  ({f['candidates']} usable clips found)")
    for sc in f["scenes"]:
        print(f"  {sc['n']:>2}. {sc['start_s']:>5.2f}-{sc['end_s']:<5.2f}s fit {sc['fit']:>2}/10  "
              f"{sc['clip'] or '-- none --'}  {sc['title'][:50]}")
    for g in f["gaps"]:
        print("  gap:", g)
    for n in f["notes"]:
        print("  note:", n)
    print(f"  credit: {f['description_credit']}")
    print(f"  details: {production_dir(s.root, f['based_on']) / 'footage.md'}")


def cmd_cutter(a):
    from .agents.base import Ctx
    from .team.editor import ShortsEditor
    from .team.narrator import production_dir
    s, db = _ctx()
    e = ShortsEditor().run_on(Ctx(s, db, _runner(s)), video_id=a.id, force=a.again)
    c = e["checks"]
    print(f"edited: {e['title']}  ({c['seconds']:g} s, {c['size']}, {c['lufs']} LUFS, rendered in {e['render_seconds']:g} s)")
    print(f"  idea: {e['plan']['idea']}")
    for p in e["plan"]["scenes"]:
        print(f"  {p['n']:>2}. {p['headline']:<26} {p['move']:<8} {p['look']:<12} {p['enter']:>7} -> {p['exit']:<13} "
              f"music {p['music']:<8} x{p['speed']:g}")
    for n in e["notes"]:
        print("  note:", n)
    print(f"  video: {production_dir(s.root, e['based_on']) / 'short.mp4'}")


def cmd_reviewer(a):
    from .agents.base import Ctx
    from .team.narrator import production_dir
    from .team.reviewer import Reviewer
    s, db = _ctx()
    r = Reviewer().run_on(Ctx(s, db, _runner(s)), video_id=a.id, force=a.again)
    sc = r["scores"]
    print(f"review of: {r['title']}  ->  {r['verdict'].upper()}"
          + (f" (Claude said {r['claude_verdict']})" if r["claude_verdict"] != r["verdict"] else ""))
    print(f"  {r['summary']}")
    print(f"  scores: hook {sc['hook']}, visuals {sc['visuals']}, story {sc['story']}, "
          f"text {sc['text_and_captions']}, pacing {sc['pacing']}")
    for s_ in r["scenes"]:
        for i in s_["issues"]:
            print(f"  scene {s_['n']} [{i['severity']}] {i['kind']}: {i['what']}  -> {i['fix']}"
                  + (f" '{i['search']}'" if i["search"] else "") + (f" {i['edge']}" if i["edge"] else "")
                  + (f" '{i['new_headline']}'" if i["new_headline"] else ""))
    for c in r["measurements"]:
        if not c["ok"]:
            print(f"  measured [{c['severity']}] {c['check']}: {c['detail']}")
    print(f"  report: {production_dir(s.root, r['based_on']) / 'review.md'}")


def cmd_fixer(a):
    from .agents.base import Ctx
    from .team.fixer import Fixer
    from .team.narrator import production_dir
    s, db = _ctx()
    f = Fixer().run_on(Ctx(s, db, _runner(s)), video_id=a.id, max_rounds=a.rounds)
    print(f"fixer: {f['status'].upper()} after {len(f['rounds'])} round(s)")
    for r in f["rounds"]:
        sc = r.get("scores_after")
        print(f"  round {r['round']}: {r['before']} -> {r['after']}"
              + (f"  (hook {sc['hook']}, visuals {sc['visuals']}, story {sc['story']})" if sc else "")
              + (f"  {r['note']}" if r.get("note") else ""))
        for x in r["applied"]:
            print("    fixed:", x)
        for x in r["skipped"]:
            print("    not fixed:", x)
    d = production_dir(s.root, f["based_on"])
    print(f"  video: {d / 'short.mp4'}\n  review: {d / 'review.md'}")


def cmd_packager(a):
    from .agents.base import Ctx
    from .team.narrator import production_dir
    from .team.packager import Packager
    s, db = _ctx()
    p = Packager().run_on(Ctx(s, db, _runner(s)), video_id=a.id, force=a.again)
    print(f"title: {p['title']}   (review: {p['review_verdict']})")
    print("  other options: " + " | ".join(p["title_options"]))
    print("  description:\n    " + p["description"].replace("\n", "\n    "))
    print("  tags: " + ", ".join(p["tags"]))
    print("  pinned comment: " + p["pinned_comment"])
    print(f"  copy-ready: {production_dir(s.root, p['based_on']) / 'package.md'}")


def cmd_publisher(a):
    from .agents.base import AgentFailed
    from .config import load_settings
    from .team.publisher import Publisher
    pub = Publisher(load_settings(), a.id)
    try:
        if a.action == "approve":
            x = pub.approve(anyway=a.anyway)
            print("approved" + (" anyway (the review did not pass)" if x["anyway"] else "") + f" at {x['at']}")
        elif a.action == "unapprove":
            pub.unapprove()
            print("approval removed")
        elif a.action == "kit":
            k = pub.kit()
            print(f"upload kit ready: {k['folder']}")
            for i, step in enumerate(k["steps"], 1):
                print(f"  {i}. {step}")
        elif a.action == "done":
            if not a.link:
                sys.exit("give the video link: python -m ytp publisher done <link>")
            e = pub.done(a.link)
            print(f"recorded: {e['url']}" + ("" if e["checked_on_channel"] else " (not checked: YouTube not connected)"))
        elif a.action == "upload":
            r = pub.upload(live=a.live)
            print(json.dumps(r, indent=1, ensure_ascii=False))
        st = pub.status()
        print(f"\n{st['title'] or st['based_on']}: " + ("READY TO PUBLISH" if st["ready"] else "not ready")
              + f"  (mode: {st['mode']}, review: {st['review_verdict']})")
        for k, ok in st["gates"].items():
            print(f"  {'OK ' if ok else 'NO '} {k.replace('_', ' ')}")
        if st["published"]:
            print(f"  published: {st['published']['url']}")
    except AgentFailed as e:
        sys.exit(str(e))


def cmd_intel(a):
    from pathlib import Path
    from .config import load_settings
    from .intel import run as irun
    s = load_settings()
    d = Path(a.store).resolve() if a.store else s.intel_dir
    if a.action == "scan":
        st = irun.run_once(d, s.youtube_api_key, s.channel_id)
        if st.get("problem") and not st["ok"]:
            print("problem:", st["problem"])
            sys.exit(1 if "kept" not in st else 0)
        print(f"checked {st['seen']} videos, kept {st['kept']} relevant ones, used {st['quota_used']} quota units")
        for e in st.get("errors", []):
            print("  note:", e)
    elif a.action == "pull":
        print(irun.pull(s.root, d))
    if a.action in ("show", "scan", "pull"):
        import json
        p = d / "insights.json"
        r = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
        if not r or r.get("empty"):
            print("no market data yet")
            return
        c = r["coverage"]
        print(f"\n{c['videos']} relevant videos, {c['channels']} channels, {len(c['countries'])} countries, "
              f"{c['scans']} scans in 7 days ({c['discarded']} irrelevant discarded)")
        for x in r["categories"][:5]:
            print(f"  {x['score']:5.1f}  {x['label']}")
        for x in r["recommendations"]:
            print(" -", x["title"])


def cmd_youtube(a):
    s, _ = _ctx()
    from .youtube.auth import NeedsLogin, login
    try:
        if a.action == "login-upload":
            from .team.publisher import login_upload
            print(login_upload(s), "- token saved in secrets/ (never shown).")
        elif a.action == "login":
            print(login(s), "- token saved in secrets/ (never shown).")
            print("next: python -m ytp youtube sync   (or the Sync button on the dashboard)")
        else:
            from .youtube.sync import sync
            snap = sync(s)
            ch = (snap.get("channel") or {}).get("snippet", {})
            print(f"synced {ch.get('title', '?')}: {len(snap.get('videos') or [])} videos, "
                  f"{len(snap.get('playlists') or [])} playlists")
            for k, e in snap["errors"].items():
                print(f"  note: {k}: {e}")
    except NeedsLogin as e:
        sys.exit(f"{e}. Run: python -m ytp youtube login")


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):      # Hindi titles on a Windows console
        try:
            stream.reconfigure(errors="replace")
        except (AttributeError, ValueError):
            pass
    p = argparse.ArgumentParser(prog="ytp", description="MoonHeart YouTube pipeline")
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run", help="advance every job as far as it can go")
    r.add_argument("--no-new", action="store_true", help="do not start a new research job")
    r.add_argument("--max-steps", type=int, default=20)
    r.set_defaults(f=cmd_run)
    sub.add_parser("new", help="start a new research job").set_defaults(f=cmd_new)
    st = sub.add_parser("status"); st.add_argument("id", nargs="?"); st.set_defaults(f=cmd_status)
    t = sub.add_parser("topics", help="show researched topics"); t.add_argument("id")
    t.add_argument("--full", action="store_true"); t.set_defaults(f=cmd_topics)
    pk = sub.add_parser("pick", help="choose a topic"); pk.add_argument("id"); pk.add_argument("n", type=int)
    pk.add_argument("--why", help="why you chose it (teaches research your taste)")
    pk.set_defaults(f=cmd_pick)
    n = sub.add_parser("note", help="your personal observation for this video")
    n.add_argument("id"); n.add_argument("text"); n.set_defaults(f=cmd_note)
    ib = sub.add_parser("inbox", help="messages from agents")
    ib.add_argument("--agent", default="owner"); ib.add_argument("--all", action="store_true")
    ib.set_defaults(f=cmd_inbox)
    rp = sub.add_parser("reply", help="answer an agent's question")
    rp.add_argument("msg_id", type=int); rp.add_argument("text"); rp.set_defaults(f=cmd_reply)
    sub.add_parser("review", help="what needs you").set_defaults(f=cmd_review)
    ap = sub.add_parser("approve"); ap.add_argument("id"); ap.set_defaults(f=cmd_approve)
    rj = sub.add_parser("reject"); rj.add_argument("id"); rj.add_argument("reason"); rj.set_defaults(f=cmd_reject)
    rt = sub.add_parser("retry", help="rerun a failed job's step"); rt.add_argument("id"); rt.set_defaults(f=cmd_retry)
    sub.add_parser("pause").set_defaults(f=cmd_pause)
    sub.add_parser("resume").set_defaults(f=cmd_resume)
    sub.add_parser("doctor", help="check setup").set_defaults(f=cmd_doctor)
    db_ = sub.add_parser("dashboard", help="open the local dashboard in your browser")
    db_.add_argument("--port", type=int, default=8765); db_.add_argument("--no-browser", action="store_true")
    db_.set_defaults(f=cmd_dashboard)
    vo = sub.add_parser("voice", help="narrator: setup model, make samples, choose voices")
    vo.add_argument("action", choices=["setup", "samples", "choose", "status"])
    vo.add_argument("--lang", choices=["en", "hi"])
    vo.add_argument("--voice")
    vo.add_argument("--force", action="store_true")
    vo.set_defaults(f=cmd_voice)
    vi = sub.add_parser("visuals", help="visual designer: download the card font")
    vi.add_argument("action", choices=["setup"])
    vi.set_defaults(f=cmd_visuals)
    apx = sub.add_parser("autopilot", help="hourly automation: on/off, tick now, install the hourly task")
    apx.add_argument("action", choices=["on", "off", "tick", "install", "uninstall", "status"])
    apx.add_argument("--focus", help="category to stay in, e.g. space ('' = any)")
    apx.add_argument("--per-week", type=int, help="new Shorts per week (1-14)")
    apx.add_argument("--max-waiting", type=int, help="stop starting new Shorts when this many wait for you (1-10)")
    apx.set_defaults(f=cmd_autopilot)
    sc = sub.add_parser("scout", help="Scout: collect trending Shorts and videos in the niche")
    sc.add_argument("--store", help="folder for the data (the cloud schedule uses this)")
    sc.set_defaults(f=cmd_scout)
    pk = sub.add_parser("picker", help="Picker: choose the top 10 trending Shorts and the best one to remake")
    pk.set_defaults(f=cmd_picker)
    bd = sub.add_parser("breakdown", help="Breakdown: take the best pick apart segment by segment")
    bd.add_argument("--id", help="another video from the latest top 10 instead of the best pick")
    bd.add_argument("--again", action="store_true", help="redo it even if it was already broken down")
    bd.set_defaults(f=cmd_breakdown)
    rm = sub.add_parser("remaker", help="Remaker: write our own better Short from the latest breakdown")
    rm.add_argument("--id", help="remake another broken-down video instead of the latest")
    rm.add_argument("--again", action="store_true", help="write it again even if it exists")
    rm.add_argument("--no-voice", action="store_true", help="no narrator: the on-screen text tells the story")
    rm.set_defaults(f=cmd_remaker)
    nr = sub.add_parser("narrator", help="Narrator: record our Short's voice-over with the approved voices")
    nr.add_argument("--id", help="voice another remade video instead of the latest")
    nr.add_argument("--again", action="store_true", help="record it again even if it exists")
    nr.set_defaults(f=cmd_narrator)
    fo = sub.add_parser("footage", help="Footage scout: licensed NASA/ESA footage for every scene, with credits")
    fo.add_argument("--id", help="another remade video instead of the latest")
    fo.add_argument("--again", action="store_true", help="search again even if footage was already chosen")
    fo.set_defaults(f=cmd_footage)
    ct = sub.add_parser("cutter", aliases=["edit"], help="Editor: cut the finished Short from voice, footage and music")
    ct.add_argument("--id", help="another remade video instead of the latest")
    ct.add_argument("--again", action="store_true", help="cut it again even if it exists")
    ct.set_defaults(f=cmd_cutter)
    rv = sub.add_parser("reviewer", help="Reviewer: watch the finished Short and list what to fix")
    rv.add_argument("--id", help="another remade video instead of the latest")
    rv.add_argument("--again", action="store_true", help="review it again even if this cut was reviewed")
    rv.set_defaults(f=cmd_reviewer)
    fx = sub.add_parser("fixer", help="Fixer: apply the review's fixes, re-cut and re-review until ready")
    fx.add_argument("--id", help="another remade video instead of the latest")
    fx.add_argument("--rounds", type=int, default=2, help="how many fix-and-review rounds at most (default 2)")
    fx.set_defaults(f=cmd_fixer)
    pg = sub.add_parser("packager", help="Packager: title, description with credits, hashtags, tags, pinned comment")
    pg.add_argument("--id", help="another remade video instead of the latest")
    pg.add_argument("--again", action="store_true", help="write it again even if this cut was packaged")
    pg.set_defaults(f=cmd_packager)
    pb = sub.add_parser("publisher", help="Publisher: approve, make the upload kit, record the upload (or API upload)")
    pb.add_argument("action", nargs="?", default="status", choices=["status", "approve", "unapprove", "kit", "done", "upload"])
    pb.add_argument("link", nargs="?", help="for done: the link of the uploaded video")
    pb.add_argument("--id", help="another remade video instead of the latest")
    pb.add_argument("--anyway", action="store_true", help="approve even though the review did not pass")
    pb.add_argument("--live", action="store_true", help="api upload for real (default is a dry run)")
    pb.set_defaults(f=cmd_publisher)
    it = sub.add_parser("intel", help="market scan: scan now, pull the cloud's results, or show them")
    it.add_argument("action", choices=["scan", "pull", "show"])
    it.add_argument("--store", help="folder to keep the data in (default data/intel)")
    it.set_defaults(f=cmd_intel)
    yt = sub.add_parser("youtube", help="connect to your channel (login) or pull fresh data (sync)")
    yt.add_argument("action", choices=["login", "sync", "login-upload"]); yt.set_defaults(f=cmd_youtube)
    a = p.parse_args(argv)
    try:
        a.f(a)
    except KeyError as e:
        sys.exit(str(e).strip("'\""))
