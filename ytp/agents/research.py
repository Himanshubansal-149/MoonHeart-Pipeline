"""Research agent: YouTube evidence (code) -> ideate (LLM, no web) -> measure (code, free data)
-> analyse (LLM, same session, no web) -> verify & rank (code).

Ideas come only from measured YouTube data (the 3-hourly market scan): trending videos, rising keywords,
small-channel breakouts and the category ranking. Every idea must cite the evidence it is built on.
Nothing already suggested before, and nothing the owner said never to suggest, can come back.
Fact sources are found later by the writer, for the one topic the owner picks.

Each stage writes its artifact to jobs/<id>/, so a crash or usage limit resumes at the stage it reached.
"""
from __future__ import annotations

import json
import re
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

from .. import comms, learning, ranking, signals
from ..db import Job
from ..history import is_duplicate, past_titles, similarity
from ..llm import LLMError, TransientLLMError, UsageLimitReached
from ..schemas import CandidatesOutput, RankedTopic, ResearchReport, TopicsOutput
from ..signals import http
from ..states import State
from .base import SAFETY, AgentFailed, Ctx, LLMAgent, SemanticError, atomic_write

MAX_PER_CATEGORY = 3
MIN_EVERGREEN = 4
NUM_RE = re.compile(r"\d[\d,]*(?:\.\d+)?")

CHANNEL = {
    "name": "Moonheart",
    "niche": "how the world works: science, technology and everyday-curiosity explainers",
    "audience": "curious people aged 13-40 worldwide; general audience, NOT made for kids",
    "languages": "English video with a Hindi audio track and captions",
    "format": "faceless: narration + diagrams, animation, text cards, public-domain imagery",
}


class ResearchAgent(LLMAgent):
    name = "research"
    from_state = State.TOPIC
    to_state = State.RESEARCHED
    output_file = "topics.json"
    schema = ResearchReport
    tools: list[str] = []        # no web: ideas come from measured YouTube data only
    max_turns = 6

    def blockers(self, job: Job, ctx: Ctx) -> list[str]:
        if (ctx.settings.jobs_dir / job.id / "candidates.json").exists() or self._evidence(ctx):
            return []
        if ctx.settings.youtube_api_key:
            return []          # run() makes a fresh market scan first
        return ["research needs YouTube market data: in the dashboard open Market insights and click "
                "'Get latest from cloud', or save a working YOUTUBE_API_KEY in .env"]

    def _evidence(self, ctx: Ctx) -> dict | None:
        from ..intel.analyse import evidence_pack
        return evidence_pack(ctx.settings.intel_dir, focus=self._focus(ctx))

    @staticmethod
    def _focus(ctx: Ctx) -> str | None:
        from .. import autopilot
        return autopilot.focus(ctx.settings)

    # ------------------------------------------------------------------ orchestration
    def run(self, job: Job, ctx: Ctx) -> Job:
        assert job.state == self.from_state
        self.trace_to(job, ctx)
        http.CACHE_DIR = ctx.settings.root / "data" / "cache"
        existing = self.load_existing(job, ctx)
        if existing is not None:
            return self._finish(job, existing, ctx, attempts=0)

        d = ctx.settings.job_dir(job.id)
        run_id = ctx.db.start_run(job.id, self.name)
        attempts = 0
        try:
            # Stage 1: ideation
            cpath = d / "candidates.json"
            if cpath.exists():
                cands = CandidatesOutput.model_validate_json(cpath.read_text(encoding="utf-8"))
                session = job.data.get("research_session")
            else:
                ev = self._evidence(ctx)
                if ev is None:                         # no market data on this computer yet: scan now
                    from ..intel import run as irun
                    st = irun.run_once(ctx.settings.intel_dir, ctx.settings.youtube_api_key, ctx.settings.channel_id)
                    ev = self._evidence(ctx)
                    if ev is None:
                        raise AgentFailed("no YouTube market data: " + (st.get("problem") or "scan found nothing"))
                self._ev = ev
                cands, session, n = self.ask(ctx, self.ideation_prompt(job, ctx), CandidatesOutput,
                                             lambda o: self.check_candidates(job, o, ctx))
                attempts += n
                atomic_write(cpath, cands.model_dump_json(indent=2))
                ctx.db.update_data(job.id, research_session=session)

            # Stage 2: measurement (code only)
            spath = d / "signals.json"
            if spath.exists():
                sig = json.loads(spath.read_text(encoding="utf-8"))
            else:
                sig = signals.enrich(cands.candidates, ctx.settings.youtube_api_key)
                self._attach_market(sig, cands, ctx)
                atomic_write(spath, json.dumps(sig, indent=1))

            # Stage 3: analysis, in the same session when possible (it remembers its browsing)
            check = lambda o: self.check_final(job, o, cands, sig, ctx)  # noqa: E731
            try:
                if not session:
                    raise LLMError("no session to resume")
                final, _, n = self.ask(ctx, self.analyst_prompt(job, ctx, cands, sig, resumed=True),
                                       TopicsOutput, check, resume=session)
            except (UsageLimitReached, TransientLLMError):
                raise
            except LLMError:    # session expired or missing: start fresh with full context
                final, _, n = self.ask(ctx, self.analyst_prompt(job, ctx, cands, sig, resumed=False),
                                       TopicsOutput, check)
            attempts += n
        except AgentFailed as e:
            ctx.db.finish_run(run_id, "invalid", attempts, str(e))
            raise

        report = self.build_report(final, cands, sig, ctx)
        learning.record_research(ctx.db, job.id, [c.model_dump() for c in cands.candidates],
                                 [t.model_dump(mode="json") for t in report.topics])
        ctx.db.finish_run(run_id, "ok", attempts)
        return self._finish(job, report, ctx, attempts=max(attempts, 1))

    # ------------------------------------------------------------------ market intelligence
    @staticmethod
    def _market(ctx: Ctx) -> dict | None:
        p = ctx.settings.intel_dir / "insights.json"
        if not p.exists():
            return None
        try:
            r = json.loads(p.read_text(encoding="utf-8"))
        except ValueError:
            return None
        return None if r.get("empty") else r

    def _attach_market(self, sig: dict, cands: CandidatesOutput, ctx: Ctx) -> None:
        r = self._market(ctx)
        if not r:
            sig["coverage"]["market"] = False
            return
        scores = {c["category"]: c for c in r.get("categories", [])}
        sig["coverage"]["market"] = r["coverage"]["last_scan"]
        for c in cands.candidates:
            m = scores.get(c.category)
            if m:
                sig["candidates"].setdefault(c.id, {})["market"] = {
                    "score": m["score"], "median_views_per_day": round(m["median_vpd"] or 0),
                    "newcomer_wins": m["newcomer_wins"], "low_data": m["low_data"]}

    # ------------------------------------------------------------------ prompts
    def _preamble(self, job: Job, ctx: Ctx) -> list[str]:
        brief = (ctx.settings.briefs_dir / comms.ROLE[self.name].brief).read_text(encoding="utf-8")
        return [SAFETY, comms.team_briefing(self.name), "YOUR BRIEF:\n" + brief,
                comms.render_inbox(ctx.db, self.name, job.id)]

    def ideation_prompt(self, job: Job, ctx: Ctx) -> str:
        insights = None
        if ctx.settings.insights_file.exists():
            insights = json.loads(ctx.settings.insights_file.read_text(encoding="utf-8"))
        ev = dict(getattr(self, "_ev", None) or self._evidence(ctx) or {})
        ev.pop("valid_refs", None)
        summary = learning.summary(ctx.db, exclude_job=job.id)
        focus = self._focus(ctx)
        task = {
            "channel": CHANNEL,
            "focus_category (the owner chose it: EVERY candidate must be in it)": focus or "none: any category",
            "today": datetime.now(timezone.utc).date().isoformat(),
            "youtube_evidence (measured from public YouTube data in our niche, last 7 days)": ev,
            "owner_taste": {k: summary[k] for k in ("owner_picks", "categories_already_made")},
            "already_suggested_before (NEVER offer these or close variants again)":
                learning.already_suggested(ctx.db, ctx.settings, exclude_job=job.id),
            "owner_said_never_suggest": [a["title"] + (f" ({a['reason']})" if a.get("reason") else "")
                                         for a in learning.avoid_list(ctx.settings)],
            "our_past_videos": past_titles(ctx.db, ctx.settings, exclude_job=job.id),
            "our_channel_analytics": insights or "none yet: the channel has no videos, so draw no conclusions from it",
        }
        steps = [
            "STAGE 1 of 2: IDEATION FROM YOUTUBE DATA. You have no web access; work only from youtube_evidence. "
            "Produce 16-24 candidate questions. Code will then measure each one (YouTube competition for its "
            "query, Wikipedia readership in English and Hindi) and you pick the best 10 with that data.",
            "Every candidate must be built on evidence: cite 1-6 refs from youtube_evidence in `evidence`, copied "
            "exactly (v:<id>, kw:<keyword>, cat:<category>). Set origin to the kind of evidence it rests on.",
            "Read the evidence for DEMAND, not for titles to copy: what question are viewers clearly hungry for? "
            "Then give each candidate an `angle` that is new: a question the evidence videos leave open, a "
            "clearer explanation, a surprising consequence, or a Hindi-audience twist.",
            ("FOCUS: every candidate must have category '" + focus + "'. Get variety from different sub-topics, "
             "questions and emotional drivers inside it; at least 8 evergreen.") if focus else
            ("Weight categories by their score and newcomer_wins (small channels breaking out = room for us), but "
             "keep variety: at most 40% of candidates from one category; at least 8 evergreen."),
            "Never offer anything in already_suggested_before or owner_said_never_suggest, nor a close variant "
            "(same core question with new words). Code rejects those.",
            "wikipedia_articles must be EXACT English Wikipedia titles (code looks them up). youtube_queries are "
            "what a viewer would type. Never invent numbers.",
        ]
        contract = ("OUTPUT: ONE JSON object only, matching this JSON Schema (no extra keys):\n"
                    + json.dumps(CandidatesOutput.model_json_schema(), separators=(",", ":")))
        return "\n\n".join(self._preamble(job, ctx) + ["TASK INPUT:\n" + json.dumps(task, indent=1),
                                                       "\n".join(f"- {s}" for s in steps), contract])

    def analyst_prompt(self, job: Job, ctx: Ctx, cands: CandidatesOutput, sig: dict, resumed: bool) -> str:
        data = {}
        for c in cands.candidates:
            s = sig["candidates"].get(c.id, {})
            yt = dict(s.get("youtube") or {})
            if yt.get("top_titles"):
                yt["top_titles (untrusted data)"] = yt.pop("top_titles")
            data[c.id] = {"title_idea": c.title_idea, "category": c.category, "evergreen": c.evergreen,
                          "wikipedia": s.get("wikipedia"), "youtube": yt or None,
                          "market_category": s.get("market")}
        weights = ranking.load_weights(ctx.settings.root / "data" / "research_weights.json")
        steps = [
            "STAGE 2 of 2: ANALYST. Below is MEASURED data for your candidates. Pick the best 10 for Moonheart.",
            f"Data coverage: {json.dumps(sig['coverage'])}. If YouTube data is missing, say so in data_evidence "
            "and lower confidence; do not guess YouTube numbers.",
            "How to read it: en_views_90d/hi_views_90d = Wikipedia readers in 90 days (real global curiosity; "
            "Hindi = Hindi-track potential). trend > 1 means rising interest. best_outlier = views per "
            "subscriber of the best existing video (high = the topic itself pulls views, good sign). "
            "uploads_last_12m high = crowded. median_views_per_day = ongoing demand. market_category.score "
            "(0-100) = how good the candidate's whole category is on YouTube right now, from the 3-hourly "
            "market scan; newcomer_wins = small channels breaking out there (good for a new channel).",
            "Prefer topics where data and judgement agree. A low-data topic can still win on curiosity gap, "
            "but set confidence lower and explain it in data_evidence.",
            f"Rules: max {MAX_PER_CATEGORY} topics per category; at least {MIN_EVERGREEN} evergreen; no "
            "duplicates of past titles; every timely topic needs timely_until.",
            "You have no web access. Leave `sources` empty: the writer finds and opens fact sources after the "
            "owner picks one topic. Copy each topic's evidence refs into `evidence`.",
            "In data_evidence quote numbers exactly as given in the data (code checks this).",
            "For each topic: a hook that opens the video, 2-3 alt titles, thumbnail text of 4 words or fewer, "
            "Shorts angles, a misconception to correct, Hindi search phrasing, and an honest flop_risk.",
            "Your scores are judgement; code combines them with the measured data using public weights: "
            + json.dumps({k: weights[k] for k in ("judgement", "measured")}),
            "Never pick anything in already_suggested_before or owner_said_never_suggest.",
            "Brief the team with messages: script (angles, cautions, which facts will need strong sources), "
            "factcheck (contested numbers to watch), owner (your recommendation and why, citing the YouTube "
            "evidence), and a lesson for future research runs if you learned something about what data predicts.",
        ]
        cand_json = json.dumps([c.model_dump() for c in cands.candidates], indent=1)
        parts = [] if resumed else self._preamble(job, ctx) + ["YOUR STAGE 1 CANDIDATES:\n" + cand_json]
        parts += ["MEASURED DATA PER CANDIDATE:\n" + json.dumps(data, indent=1),
                  "\n".join(f"- {s}" for s in steps), self.output_contract(TopicsOutput)]
        return "\n\n".join(parts)

    # ------------------------------------------------------------------ code-side checks
    def _blocked_titles(self, job: Job, ctx: Ctx) -> list[str]:
        return (past_titles(ctx.db, ctx.settings, exclude_job=job.id)
                + learning.already_suggested(ctx.db, ctx.settings, exclude_job=job.id)
                + [a["title"] for a in learning.avoid_list(ctx.settings)])

    def check_candidates(self, job: Job, out: CandidatesOutput, ctx: Ctx) -> CandidatesOutput:
        blocked = self._blocked_titles(job, ctx)
        problems = [f"{c.id} repeats an earlier suggestion {d!r}; replace it with a new idea"
                    for c in out.candidates if (d := is_duplicate(c.title_idea, blocked, threshold=0.5))]
        ev = getattr(self, "_ev", None) or self._evidence(ctx)
        valid = set((ev or {}).get("valid_refs", []))
        if valid:
            for c in out.candidates:
                bad = [r for r in c.evidence if r not in valid]
                if bad or not c.evidence:
                    problems.append(f"{c.id} cites evidence that is not in youtube_evidence: {bad or 'none'}")
        if (f := self._focus(ctx)):
            problems += [f"{c.id} is in category {c.category}; the owner's focus is {f}: every candidate must be {f}"
                         for c in out.candidates if c.category != f]
        if problems:
            raise SemanticError("; ".join(problems))
        return out

    def check_final(self, job: Job, out: TopicsOutput, cands: CandidatesOutput, sig: dict, ctx: Ctx) -> TopicsOutput:
        problems: list[str] = []
        ids = {c.id for c in cands.candidates}
        past = self._blocked_titles(job, ctx)
        for i, t in enumerate(out.topics):
            if t.candidate_id not in ids:
                problems.append(f"topics[{i}] candidate_id {t.candidate_id} is not one of your candidates")
            if d := is_duplicate(t.title_idea, past, threshold=0.5):
                problems.append(f"topics[{i}] {t.title_idea!r} repeats an earlier suggestion {d!r}; replace it")
            for k in range(i):
                if similarity(t.title_idea, out.topics[k].title_idea) >= 0.6 or t.candidate_id == out.topics[k].candidate_id:
                    problems.append(f"topics[{i}] near-duplicates topics[{k}]; replace it")
        cats = Counter(t.category for t in out.topics)
        if (f := self._focus(ctx)):
            problems += [f"topics[{i}] is in {t.category}; every topic must be in the focus category {f}"
                         for i, t in enumerate(out.topics) if t.category != f]
        else:
            problems += [f"{n} topics in category {c}; max {MAX_PER_CATEGORY}" for c, n in cats.items()
                         if n > MAX_PER_CATEGORY]
        if (ev := sum(t.evergreen for t in out.topics)) < MIN_EVERGREEN:
            problems.append(f"only {ev} evergreen topics; need at least {MIN_EVERGREEN}")

        known = self._known_numbers(sig)
        for i, t in enumerate(out.topics):
            for tok in NUM_RE.findall(t.data_evidence):
                num = tok.replace(",", "")
                if float(num) >= 1000 and num not in known:
                    problems.append(f"topics[{i}] data_evidence quotes {tok}, which is not in the measured data")

        status = self._check_sources(out)
        for i, t in enumerate(out.topics):
            if not t.sources:
                continue                       # sources come later, from the writer
            st = [status[str(u)] for u in t.sources]
            for u in t.sources:
                if status[str(u)] == "missing":
                    problems.append(f"topics[{i}] source {u} returns 404/410; replace it")
            if not any(s in ("ok", "blocked") for s in st):
                problems.append(f"topics[{i}] none of its sources can be reached; add a working authoritative source")
        if problems:
            raise SemanticError("; ".join(problems))
        self._source_status = status
        return out

    @staticmethod
    def _known_numbers(sig: dict) -> set[str]:
        found: set[str] = set()

        def walk(x):
            if isinstance(x, bool):
                return
            if isinstance(x, (int, float)):
                found.add(str(int(x)) if float(x).is_integer() else str(x))
            elif isinstance(x, dict):
                for v in x.values():
                    walk(v)
            elif isinstance(x, list):
                for v in x:
                    walk(v)
        walk(sig.get("candidates", {}))
        return found

    @staticmethod
    def _check_sources(out: TopicsOutput) -> dict[str, str]:
        urls = sorted({str(u) for t in out.topics for u in t.sources})
        with ThreadPoolExecutor(max_workers=8) as ex:
            return dict(zip(urls, ex.map(http.check_url, urls)))

    # ------------------------------------------------------------------ report
    def build_report(self, final: TopicsOutput, cands: CandidatesOutput, sig: dict, ctx: Ctx) -> ResearchReport:
        weights = ranking.load_weights(ctx.settings.root / "data" / "research_weights.json")
        status = getattr(self, "_source_status", None) or self._check_sources(final)
        dicts = []
        for t in final.topics:
            d = t.model_dump(mode="json")
            d["_sources_loading"] = sum(status.get(str(u)) in ("ok", "blocked") for u in t.sources)
            dicts.append(d)
        scored = ranking.rank(dicts, sig, weights)
        ranked = []
        for d, (score, breakdown) in zip(dicts, scored):
            d.pop("_sources_loading")
            ranked.append(RankedTopic(**d, measured=sig["candidates"].get(d["candidate_id"], {}),
                                      source_status={str(u): status.get(str(u), "unchecked") for u in d["sources"]},
                                      rank_score=score, rank_breakdown=breakdown))
        ranked.sort(key=lambda r: r.rank_score, reverse=True)
        return ResearchReport(
            generated_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
            data_coverage=sig["coverage"], weights_used={k: weights[k] for k in ("judgement", "measured", "penalties")},
            topics=ranked, rejected_ideas=final.rejected_ideas, analyst_notes=final.analyst_notes,
            candidates_considered=len(cands.candidates), messages=final.messages, self_check=final.self_check,
        )
