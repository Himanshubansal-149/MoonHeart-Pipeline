"""Reviewer: watches the finished Short before the owner does and says what must be fixed.

1. Code measures what can be measured: length, size, loudness and peaks, unexpected black or frozen
   moments, a licence record for every clip, our own music, and the credits.
2. Claude (no tools) sees frames from every scene, each with its time, spoken words and headline, and
   reviews them like a viewer: text baked into the footage, pictures that do not match the line,
   hard-to-read text, bad framing, dull or glitchy moments. Every issue comes with a fix the Fixer can apply.
3. The verdict is the stricter of Claude's and the measurements': ready, fix, or redo.
Output: data/production/<id>/review.json + review.md + the frames it looked at (review/).
"""
from __future__ import annotations

import json
import re
import subprocess
from datetime import datetime, timezone
from pathlib import Path

from ..agents.base import SAFETY, AgentFailed, Ctx, LLMAgent, SemanticError, atomic_write
from ..media import shorts_edit as se
from ..schemas import ReviewOutput
from . import editor, footage, narrator

MAX_FRAMES = 16
FRAME_W = 540
RANK = {"ready": 0, "fix": 1, "redo": 2}
MAX_SECONDS = 60.0


def grab_frame(video: Path, at: float, out: Path) -> Path:
    out.parent.mkdir(parents=True, exist_ok=True)
    se.run([se.ffmpeg(), "-v", "error", "-y", "-ss", f"{at:.2f}", "-i", str(video), "-frames:v", "1",
            "-vf", f"scale={FRAME_W}:-2", "-q:v", "3", str(out)])
    return out


def scan(video: Path) -> dict:
    """Black and frozen stretches, integrated loudness and true peak, in two quick FFmpeg passes."""
    def stderr(args: list[str]) -> str:
        p = subprocess.run([se.ffmpeg(), "-nostdin", "-hide_banner", "-i", str(video), *args, "-f", "null", "-"],
                           capture_output=True, text=True, encoding="utf-8", errors="replace",
                           stdin=subprocess.DEVNULL, timeout=900, creationflags=se.NO_WINDOW)
        return p.stderr
    return parse_scan(stderr(["-an", "-vf", "blackdetect=d=0.25:pic_th=0.92:pix_th=0.10,freezedetect=n=0.003:d=1.5"]),
                      stderr(["-vn", "-af", "ebur128=peak=true:framelog=quiet"]))


def parse_scan(v: str, a: str) -> dict:
    black = [(float(s), float(e)) for s, e in re.findall(r"black_start:([\d.]+) black_end:([\d.]+)", v)]
    fs = [float(x) for x in re.findall(r"freeze_start: ([\d.]+)", v)]
    fe = [float(x) for x in re.findall(r"freeze_end: ([\d.]+)", v)]
    frozen = list(zip(fs, fe + [None] * (len(fs) - len(fe))))
    i = re.findall(r"I:\s*(-?[\d.]+) LUFS", a)
    tp = re.findall(r"Peak:\s*(-?[\d.inf]+) dBFS", a)
    return {"black": black, "frozen": frozen, "lufs": float(i[-1]) if i else None,
            "true_peak": float(tp[-1]) if tp and tp[-1] not in ("-inf", "inf") else None}


def _overlap(a: tuple[float, float], b: tuple[float, float]) -> float:
    return max(0.0, min(a[1], b[1]) - max(a[0], b[0]))


class Reviewer(LLMAgent):
    name = "reviewer"
    schema = ReviewOutput
    tools: list[str] = []      # sees the frames inside the prompt; nothing else
    max_turns = 3

    grab = staticmethod(grab_frame)
    measure = staticmethod(scan)
    probe = staticmethod(se.probe)

    def run_on(self, ctx: Ctx, video_id: str | None = None, force: bool = False,
               now: datetime | None = None) -> dict:
        now = now or datetime.now(timezone.utc)
        root = ctx.settings.root
        r = footage.FootageScout._remake(root, video_id)
        vid = r["based_on"]
        d = narrator.production_dir(root, vid)
        e = editor.latest(root, vid)
        video = d / "short.mp4"
        if e is None or not video.exists():
            raise AgentFailed("reviewer: there is no finished Short yet (run the Editor)")
        if not force and (d / "review.json").exists():
            old = json.loads((d / "review.json").read_text(encoding="utf-8"))
            if old.get("edit_at") == e["at"]:
                return old                      # this exact cut was already reviewed
        v = narrator.latest(root, vid) or {}
        self._trace_dir = d / "trace"

        # 1. measurements (code)
        code = self.code_checks(ctx, video, e, v)

        # 2. frames (code) and the review (Claude)
        frames = self.sample(video, e, v, d / "review")
        self._frames = {f["k"]: f for f in frames}
        self._ns = sorted({s["n"] for s in v.get("scenes", [])} or {p["n"] for p in e["plan"]["scenes"]})
        task = {"short": r["title"], "length_s": e["seconds"], "edit_idea": e["plan"]["idea"],
                "intended_effects": self._intended(e, v),
                "frames (frame k is the k-th picture above)": [{k: f[k] for k in ("k", "t", "scene", "spoken_now",
                                                                                     "headline")} for f in frames],
                "scenes": [{"n": s["n"], "start_s": s["start_s"], "end_s": s["end_s"],
                            "line": " ".join(w["w"] for ln in v.get("lines", []) if ln["scene"] == s["n"]
                                             for w in ln["words"]),
                            "clip": next((c.get("title") for c in (footage.latest(root, vid) or {}).get("scenes", [])
                                          if c["n"] == s["n"]), None)} for s in v.get("scenes", [])],
                "measurements": [c for c in code if not c["ok"]] or "all measurements passed"}
        brief = (root / "agents" / "reviewer.md").read_text(encoding="utf-8")
        prompt = "\n\n".join([SAFETY, "YOUR BRIEF:\n" + brief,
                              "TASK INPUT:\n" + json.dumps(task, ensure_ascii=False, indent=1),
                              self.output_contract()])
        out, _, _ = self.ask(ctx, prompt, ReviewOutput, self.check_review, images=[Path(f["file"]) for f in frames])

        # 3. the stricter verdict wins
        verdict = out.verdict
        failed = [c for c in code if not c["ok"]]
        if any(c["severity"] == "high" for c in failed) and verdict == "ready":
            verdict = "fix"
        result = {"at": now.strftime("%Y-%m-%dT%H:%M:%SZ"), "based_on": vid, "title": r["title"],
                  "edit_at": e["at"], "verdict": verdict, "claude_verdict": out.verdict,
                  **out.model_dump(mode="json", exclude={"self_check", "verdict"}),
                  "measurements": code, "frames": [{**f, "file": Path(f["file"]).name} for f in frames]}
        text = json.dumps(result, indent=2, ensure_ascii=False)
        atomic_write(d / "review.json", text)
        atomic_write(d / "review.md", review_md(result))
        return json.loads(text)

    # ---------------------------------------------------------------- measurements
    @staticmethod
    def _intended(e: dict, v: dict) -> list[dict]:
        """Where the edit goes dark on purpose, so a black frame there is not a glitch."""
        times = {s["n"]: (s["start_s"], s["end_s"]) for s in v.get("scenes", [])}
        words = {}
        for ln in v.get("lines", []):
            for w in ln["words"]:
                words.setdefault(ln["scene"], []).append(w)
        out = []
        for p in e["plan"]["scenes"]:
            a, b = times.get(p["n"], (0, 0))
            if p["exit"] == "black_at_word" and p.get("black_word"):
                t = next((w["start_s"] for w in words.get(p["n"], [])
                          if editor._norm(w["w"]) == editor._norm(p["black_word"])), None)
                if t is not None:
                    out.append({"from_s": round(t, 2), "to_s": b, "what": f"cut to black on '{p['black_word']}'"})
            if p["exit"] == "fade_out":
                out.append({"from_s": round(b - 0.8, 2), "to_s": b, "what": "fade to black"})
            if p["enter"] == "fade_in":
                out.append({"from_s": a, "to_s": round(a + 0.8, 2), "what": "fade in from black"})
        return out

    def code_checks(self, ctx: Ctx, video: Path, e: dict, v: dict) -> list[dict]:
        checks: list[dict] = []

        def add(name: str, ok: bool, severity: str, detail: str) -> None:
            checks.append({"check": name, "ok": bool(ok), "severity": severity, "detail": detail})

        w, h, dur = self.probe(video)
        m = self.measure(video)
        add("vertical 1080x1920", (w, h) == (se.W, se.H), "high", f"{w}x{h}")
        add("length matches the voice", abs(dur - e["seconds"]) <= 0.3, "high",
            f"video {dur:.2f} s, voice {e['seconds']:.2f} s")
        add(f"at most {MAX_SECONDS:g} seconds", dur <= MAX_SECONDS, "high", f"{dur:.1f} s")
        lufs, tp = m["lufs"], m["true_peak"]
        add("loudness about -14 LUFS", lufs is not None and abs(lufs + 14) <= 2, "medium", f"{lufs} LUFS")
        add("no clipping (true peak under -1 dBTP)", tp is None or tp <= -1.0, "medium", f"true peak {tp} dBTP")
        planned = [(x["from_s"] - 0.3, x["to_s"] + 0.3) for x in self._intended(e, v)]
        odd_black = [(a, b) for a, b in m["black"] if b - a > 0.4 and
                     sum(_overlap((a, b), p) for p in planned) < 0.7 * (b - a)]
        add("no unplanned black screens", not odd_black, "high",
            "; ".join(f"{a:.1f}-{b:.1f} s" for a, b in odd_black) or "none")
        frozen = [(a, b if b is not None else dur) for a, b in m["frozen"]]
        add("nothing frozen for over 1.5 s", not frozen, "medium",
            "; ".join(f"{a:.1f}-{b:.1f} s" for a, b in frozen) or "none")
        try:
            led = json.loads((ctx.settings.media / "footage" / "licences.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            led = {}
        clips = sorted({c["clip"] for c in e["cuts"]})
        missing = [c for c in clips if not led.get(c, {}).get("licence")]
        add("every clip has a licence record", not missing, "high", ", ".join(missing) or f"{len(clips)} clips recorded")
        try:
            lib = json.loads((ctx.settings.root / "data" / "music" / "library.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            lib = []
        ours = any(i.get("file") == f"production/{e['based_on']}/music.wav" and
                   str(i.get("licence", "")).startswith("our own work") for i in lib)
        add("music is our own (no copyright claims)", ours, "high", "our phonk" if ours else "not in the music library")
        add("credits for the description", bool(e.get("credits")), "high", e.get("credits") or "missing")
        return checks

    # ---------------------------------------------------------------- frames
    def sample(self, video: Path, e: dict, v: dict, out_dir: Path) -> list[dict]:
        cuts = e["cuts"]
        times: list[float] = []
        for c in cuts:
            a, b = c["start_s"], c["end_s"]
            times += [a + (b - a) / 2] if b - a <= 3.5 else [a + 0.3 * (b - a), a + 0.75 * (b - a)]
        if len(times) > MAX_FRAMES:
            times = [c["start_s"] + (c["end_s"] - c["start_s"]) / 2 for c in cuts][:MAX_FRAMES]
        scenes = v.get("scenes", [])
        words = [(ln["scene"], w) for ln in v.get("lines", []) for w in ln["words"]]
        heads = {p["n"]: p["headline"] for p in e["plan"]["scenes"]}
        frames = []
        for k, t in enumerate(sorted(times), 1):
            n = next((s["n"] for s in scenes if s["start_s"] <= t < s["end_s"]), scenes[-1]["n"] if scenes else 1)
            said = [w["w"] for _, w in words if w["start_s"] <= t][-3:]
            f = self.grab(video, t, out_dir / f"f{k:02d}.jpg")
            frames.append({"k": k, "t": round(t, 2), "scene": n, "spoken_now": " ".join(said),
                           "headline": heads.get(n, ""), "file": str(f)})
        return frames

    # ---------------------------------------------------------------- Claude's review
    def check_review(self, out: ReviewOutput) -> ReviewOutput:
        problems: list[str] = []
        got = sorted(s.n for s in out.scenes)
        if got != self._ns:
            problems.append(f"review exactly these scenes once each: {self._ns} (you gave {got})")
        high = False
        for s in out.scenes:
            for i in s.issues:
                f = self._frames.get(i.frame)
                if f is None:
                    problems.append(f"scene {s.n}: frame {i.frame} does not exist (1 to {len(self._frames)})")
                elif f["scene"] != s.n:
                    problems.append(f"scene {s.n}: frame {i.frame} belongs to scene {f['scene']}")
                if i.fix == "replace_clip" and not (i.search and 1 <= len(i.search.split()) <= 6):
                    problems.append(f"scene {s.n}: replace_clip needs `search` of 2 to 5 words")
                if i.fix == "crop_edge" and not i.edge:
                    problems.append(f"scene {s.n}: crop_edge needs `edge`")
                if i.fix == "change_headline" and not (i.new_headline and
                                                       len([w for w in i.new_headline.split() if re.search(r"\w", w)]) <= 5):
                    problems.append(f"scene {s.n}: change_headline needs `new_headline` of 1 to 5 words")
                high = high or i.severity == "high"
        if high and out.verdict == "ready":
            problems.append("a Short with a high-severity issue cannot be `ready`; use `fix` or `redo`")
        if problems:
            raise SemanticError("; ".join(problems))
        out.scenes = sorted(out.scenes, key=lambda s: s.n)
        return out


def review_md(r: dict) -> str:
    icon = {"ready": "✅ Ready", "fix": "🛠️ Needs fixes", "redo": "❌ Redo"}[r["verdict"]]
    sc = r["scores"]
    lines = [f"# Review: {r['title']}", "", f"**{icon}**" + (f" (Claude said {r['claude_verdict']}; the measurements "
             "are stricter)" if r["claude_verdict"] != r["verdict"] else ""), "", r["summary"], "",
             f"Best moment: {r['best_moment']}", "",
             f"Scores: hook {sc['hook']}, visuals {sc['visuals']}, story {sc['story']}, "
             f"text and captions {sc['text_and_captions']}, pacing {sc['pacing']} (out of 10)", ""]
    if r["top_fixes"]:
        lines += ["## Top fixes"] + [f"{i}. {x}" for i, x in enumerate(r["top_fixes"], 1)] + [""]
    lines += ["## Scene by scene", ""]
    for s in r["scenes"]:
        lines.append(f"### Scene {s['n']}: {s['score']}/10" + ("" if s["matches_line"] else " · picture does not match the line"))
        for i in s["issues"]:
            fix = {"replace_clip": f"replace the clip (search “{i['search']}”)", "crop_edge": f"crop the {i['edge']} edge",
                   "change_headline": f"headline → “{i['new_headline']}”", "change_look": "change the look",
                   "none": "note only"}[i["fix"]]
            lines.append(f"- **{i['severity']}** {i['kind'].replace('_', ' ')} (frame {i['frame']}): {i['what']} → {fix}")
        if not s["issues"]:
            lines.append("- no issues")
        lines.append("")
    lines += ["## Measurements"] + [f"- {'✅' if c['ok'] else '⚠️'} {c['check']}: {c['detail']}" for c in r["measurements"]]
    return "\n".join(lines) + "\n"


def latest(root: Path, vid: str) -> dict | None:
    try:
        return json.loads((narrator.production_dir(root, vid) / "review.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
