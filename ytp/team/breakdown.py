"""Breakdown: take the Picker's best Short apart, segment by segment, for the Remaker.

Inputs are only what we may use: the official API data the Scout already holds (title, description, tags,
numbers) and YouTube's own public thumbnail frames (the cover plus frames at about 1/4, 1/2 and 3/4 of the
video). No video or audio is downloaded. Claude sees the frames inside its prompt and has no tools at all.
Code checks the answer: segments cover the whole Short, every claim names its evidence, guesses are not
called certain, music is only reusable with a quoted licence, and visuals stay animated (no real photos).
Output: data/breakdowns/<video id>/breakdown.json + report.md, and data/breakdowns/latest.json.
"""
from __future__ import annotations

import io
import json
import re
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ..agents.base import SAFETY, AgentFailed, Ctx, LLMAgent, SemanticError, atomic_write
from ..schemas import BreakdownOutput
from . import picker, scout

FRAME_HOST = "https://i.ytimg.com/vi/"
# (label, vertical full-size name, fallback name); YouTube serves these for every public video
FRAMES = [("the cover image the creator chose (time unknown)", "oardefault", "hqdefault"),
          ("about 1/4 of the way through", "oar1", "hq1"),
          ("about 1/2 of the way through", "oar2", "hq2"),
          ("about 3/4 of the way through", "oar3", "hq3")]
MAX_BYTES = 3_000_000
MAX_SIDE = 960

NOT_ANIMATED = re.compile(
    r"\b(real|actual|nasa|esa|stock|telescope|hubble|webb|archive)\s+(photo\w*|footage|images?|pictures?|video\w*|clips?)"
    r"|\bstock footage\b|\bphotographs?\b|\bscreenshots?\b|\bre-?upload"
    r"|\b(their|original|creator'?s|this creator'?s)\s+(footage|clips?|video|artwork|images?)", re.I)


def reference_item(root: Path, vid: str) -> dict | None:
    """One of the owner's reference Shorts (refrence/reference_videos.json), shaped like a Picker pick."""
    try:
        refs = json.loads((root / "refrence" / "reference_videos.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    r = next((x for x in refs if x.get("id") == vid), None)
    if r is None:
        return None
    m = re.fullmatch(r"PT(?:(\d+)M)?(?:(\d+)S)?", r.get("duration") or "")
    seconds = int(m.group(1) or 0) * 60 + int(m.group(2) or 0) if m else 0
    views, subs = int(r.get("views") or 0), int((r.get("channel") or {}).get("subs") or 0)
    return {"id": vid, "url": r.get("url") or f"https://www.youtube.com/shorts/{vid}", "title": r["title"],
            "channel": (r.get("channel") or {}).get("name", ""), "seconds": seconds or 30,
            "description": r.get("description", ""), "tags": r.get("tags", []), "published": r.get("published"),
            "numbers": {"views": views, "likes": int(r.get("likes") or 0), "comments": int(r.get("comments") or 0),
                        "channel_subs": subs, "views_per_sub": round(views / subs, 1) if subs else None},
            "why_it_works": "the owner chose it as a reference Short: the style they want",
            "our_better_version": None}


def lookup_item(api_key: str | None, vid: str) -> dict | None:
    """Any public Short the owner names, read from the YouTube Data API (one unit), shaped like a Picker pick."""
    if not api_key or not re.fullmatch(r"[\w-]{11}", vid):
        return None
    import urllib.request

    from ..intel.scan import duration_s
    from ..signals import http
    url = ("https://www.googleapis.com/youtube/v3/videos?part=snippet,contentDetails,statistics&id=" + vid
           + "&key=" + api_key)
    try:   # a plain request: the address holds the API key, so it is never cached, logged or put in an error
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": http.UA}), timeout=30) as r:
            items = json.loads(r.read().decode("utf-8")).get("items", [])
    except Exception:  # noqa: BLE001
        raise AgentFailed("breakdown: YouTube did not answer the lookup for that Short; try again later") from None
    if not items:
        return None
    sn, st = items[0]["snippet"], items[0].get("statistics", {})
    views = int(st.get("viewCount") or 0)
    return {"id": vid, "url": f"https://www.youtube.com/shorts/{vid}", "title": sn.get("title", ""),
            "channel": sn.get("channelTitle", ""), "seconds": duration_s(items[0]["contentDetails"].get("duration")) or 30,
            "description": sn.get("description", ""), "tags": sn.get("tags", []), "published": sn.get("publishedAt"),
            "numbers": {"views": views, "likes": int(st.get("likeCount") or 0),
                        "comments": int(st.get("commentCount") or 0)},
            "why_it_works": "the owner chose this Short to remake", "our_better_version": None}


def breakdowns_dir(root: Path) -> Path:
    return root / "data" / "breakdowns"


def _get(url: str, timeout: int = 15) -> bytes | None:
    assert url.startswith(FRAME_HOST)
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (thumbnail fetch)"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            data = r.read(MAX_BYTES + 1)
    except (urllib.error.URLError, TimeoutError, OSError):
        return None
    if len(data) > MAX_BYTES or not data.startswith(b"\xff\xd8\xff"):
        return None
    return data


def _shrink(data: bytes) -> bytes:
    """Keep the pictures small: enough to read on-screen text, cheap to send."""
    try:
        from PIL import Image
        im = Image.open(io.BytesIO(data))
        if max(im.size) <= MAX_SIDE:
            return data
        im.thumbnail((MAX_SIDE, MAX_SIDE))
        buf = io.BytesIO()
        im.convert("RGB").save(buf, "JPEG", quality=85)
        return buf.getvalue()
    except Exception:  # noqa: BLE001 - a frame we cannot shrink is still usable as is
        return data


def fetch_frames(video_id: str, out_dir: Path) -> list[dict]:
    """Download the public thumbnail frames once; returns [{n, label, file, url}] for those that exist."""
    if not re.fullmatch(r"[\w-]{11}", video_id):
        raise ValueError("bad video id")
    out_dir.mkdir(parents=True, exist_ok=True)
    got = []
    for label, name, fallback in FRAMES:
        n = len(got) + 1
        path = out_dir / f"frame{n}.jpg"
        for nm in (name, fallback):
            url = f"{FRAME_HOST}{video_id}/{nm}.jpg"
            if not path.exists():
                data = _get(url)
                if data is None:
                    continue
                atomic_write_bytes(path, _shrink(data))
            got.append({"n": n, "label": label, "file": path.name, "url": url})
            break
    return got


def atomic_write_bytes(path: Path, data: bytes) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_bytes(data)
    tmp.replace(path)


NEGATION = re.compile(r"\b(no|not|never|without|avoid\w*|instead of|rather than|nor|zero|free of|replac\w+)\b[^.;:!?]*$", re.I)


def _negated(text: str, pos: int) -> bool:
    """'no real photos, no stock footage' states our rule; it is not a plan to use them."""
    return bool(NEGATION.search(text[max(0, pos - 60):pos]))


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip().lower()


class BreakdownAgent(LLMAgent):
    name = "breakdown"
    schema = BreakdownOutput
    tools: list[str] = []
    max_turns = 4
    api_key: str | None = None

    def target(self, root: Path, video_id: str | None) -> tuple[dict, list[dict]]:
        picks = picker.latest(root)
        if picks is None:
            raise AgentFailed("breakdown: the Picker has not chosen a best Short yet")
        top = picks["top10"]
        if video_id is None:
            return picks["best"], [t for t in top if t["id"] != picks["best"]["id"]]
        it = (next((t for t in top if t["id"] == video_id), None) or reference_item(root, video_id)
              or lookup_item(self.api_key, video_id))
        if it is None:
            raise AgentFailed(f"breakdown: {video_id} is not in the latest top 10 or the owner's reference Shorts")
        return it, [t for t in top if t["id"] != video_id]

    def run_on(self, ctx: Ctx, video_id: str | None = None, force: bool = False,
               now: datetime | None = None) -> dict:
        now = now or datetime.now(timezone.utc)
        root = ctx.settings.root
        self.api_key = ctx.settings.youtube_api_key
        it, others = self.target(root, video_id)
        vid = it["id"]
        d = breakdowns_dir(root) / vid
        if not force and (d / "breakdown.json").exists():
            return json.loads((d / "breakdown.json").read_text(encoding="utf-8"))
        frames = fetch_frames(vid, d / "frames")
        if len(frames) < 2:
            raise AgentFailed("breakdown: could not get the Short's frames from YouTube; try again later")
        cat = scout.load(ctx.settings.intel_dir).get("items", {})
        full = cat.get(vid, {})
        self._vid, self._seconds, self._n_frames = vid, float(it["seconds"]), len(frames)
        self._description = full.get("description") or it.get("description") or ""
        task = {
            "video": {"id": vid, "title": it["title"], "channel": it["channel"], "seconds": it["seconds"],
                      "published": it.get("published"), "description": self._description[:3000],
                      "tags": (full.get("tags") or it.get("tags") or [])[:30], "numbers": it["numbers"],
                      "why_the_picker_chose_it": it.get("why_it_works"), "picker_idea": it.get("our_better_version")},
            "frame_map (the images above, in order)": [f"frame {f['n']}: {f['label']}" for f in frames],
            "other_top_picks (for comparison)": [{"title": t["title"], "seconds": t["seconds"],
                                                  "views": t["numbers"]["views"], "hook": t.get("hook")}
                                                 for t in others],
            "owner_reference_shorts (the style the owner wants)": picker.references(root),
        }
        brief = (root / "agents" / "breakdown.md").read_text(encoding="utf-8")
        prompt = "\n\n".join([SAFETY, "YOUR BRIEF:\n" + brief,
                              "TASK INPUT:\n" + json.dumps(task, ensure_ascii=False, indent=1),
                              self.output_contract()])
        self._trace_dir = d / "trace"
        out, _, _ = self.ask(ctx, prompt, BreakdownOutput, self.check_breakdown,
                             images=[d / "frames" / f["file"] for f in frames])
        result = {"at": now.strftime("%Y-%m-%dT%H:%M:%SZ"), "video": {
                      "id": vid, "title": it["title"], "channel": it["channel"], "seconds": it["seconds"],
                      "url": it.get("url") or f"https://www.youtube.com/shorts/{vid}", "numbers": it["numbers"]},
                  "frames": frames, **out.model_dump(exclude={"self_check"})}
        text = json.dumps(result, indent=2, ensure_ascii=False)
        atomic_write(d / "breakdown.json", text)
        atomic_write(d / "report.md", report(result))
        atomic_write(breakdowns_dir(root) / "latest.json", text)
        return result

    def check_breakdown(self, out: BreakdownOutput) -> Any:
        problems = []
        if out.video_id != self._vid:
            problems.append(f"video_id must be {self._vid}")
        segs = sorted(out.segments, key=lambda s: s.start_s)
        if segs[0].start_s > 1.0:
            problems.append("the first segment must start at 0 s")
        if segs[0].beat != "hook":
            problems.append("the first segment must be the hook")
        for a, b in zip(segs, segs[1:]):
            if abs(b.start_s - a.end_s) > 1.0:
                problems.append(f"segments must join with no gap or overlap ({a.end_s}s then {b.start_s}s)")
                break
        for s in segs:
            if s.end_s <= s.start_s:
                problems.append(f"a segment ends before it starts ({s.start_s}s-{s.end_s}s)")
        slack = max(2.0, 0.15 * self._seconds)
        if abs(segs[-1].end_s - self._seconds) > slack:
            problems.append(f"segments must cover the whole Short: it is {self._seconds:g} s long, "
                            f"yours end at {segs[-1].end_s:g} s")
        sections = [("segment", s.evidence, s.confidence) for s in segs] + [
            ("speech", out.speech.evidence, out.speech.confidence), ("music", out.music.evidence, out.music.confidence)]
        for where, ev, conf in sections:
            for e in ev:
                if e.startswith("frame ") and int(e[6:]) > self._n_frames:
                    problems.append(f"there are only {self._n_frames} frames; '{e}' does not exist")
            if conf == "high" and set(ev) <= {"inferred"}:
                problems.append(f"{where}: confidence 'high' needs evidence you saw or read, not 'inferred'")
        for s in segs:
            if s.on_screen_text and not any(e.startswith("frame ") for e in s.evidence):
                problems.append("on_screen_text must be read from a frame: cite the frame or leave it empty")
                break
        for c in out.claims:
            if c.seen_in.startswith("frame ") and int(c.seen_in[6:]) > self._n_frames:
                problems.append(f"claim cites '{c.seen_in}', which does not exist")
        desc = _norm(self._description)
        if out.music.reuse == "yes_licence_shown":
            q = _norm(out.music.licence_quote)
            if not q or q not in desc or not out.music.credited_track:
                problems.append("music reuse needs the track name and the exact licence words from the description; "
                                "otherwise set reuse to 'no'")
        if out.music.credited_track and _norm(out.music.credited_track)[:25] not in desc:
            problems.append("credited_track must be named in the description; leave it empty if it is not")
        ours = [out.remake.visual_style, out.remake.angle, *out.remake.keep, *out.remake.change,
                *(s.our_improvement for s in segs)]
        bad = sorted({m.group(0) for t in ours for m in NOT_ANIMATED.finditer(t) if not _negated(t, m.start())})
        if bad:
            problems.append(f"our version must be animated or generated only, never real or borrowed images: "
                            f"remove {bad}")
        if problems:
            raise SemanticError("; ".join(problems))
        out.segments = segs
        return out


def report(b: dict) -> str:
    """A plain-language report for the owner."""
    v, sc = b["video"], b["scores"]
    lines = [f"# Breakdown: {v['title']}", "",
             f"{v['channel']} · {v['seconds']} s · {v['numbers']['views']:,} views · {v['url']}", "",
             b["summary"], "", f"**Format:** {b['format']}", "",
             f"**Scores (out of 10):** hook {sc['hook']} · visuals {sc['visuals']} · script {sc['script']} · "
             f"sound {sc['sound']} · packaging {sc['packaging']}", "", "## Segment by segment", ""]
    for s in b["segments"]:
        lines += [f"### {s['start_s']:g}–{s['end_s']:g} s · {s['beat']} · quality {s['quality']}/10",
                  f"- What happens: {s['what_happens']}"]
        if s["on_screen_text"]:
            lines.append(f"- On screen: “{s['on_screen_text']}”")
        lines += [f"- Narration: {s['narration']}", f"- Music and sound: {s['music_and_sound']}",
                  f"- Visual: {s['visual']}", f"- Works: {s['what_works']}", f"- Weak: {s['weakness']}",
                  f"- Ours: {s['our_improvement']}",
                  f"- Evidence: {', '.join(s['evidence'])} ({s['confidence']} confidence)", ""]
    sp, mu = b["speech"], b["music"]
    lines += ["## Speech", f"{sp['voice']}. Lines: {sp['style_of_lines']} ({sp['confidence']} confidence)", "",
              "## Music", f"{mu['style']} ({mu['confidence']} confidence). Reuse: "
              + ("yes, licence shown: " + mu["licence_quote"] if mu["reuse"] == "yes_licence_shown"
                 else "no, we use our own royalty-free music"), ""]
    if b["claims"]:
        lines += ["## Claims it makes"] + [f"- {c['claim']} → **{c['verdict']}**" + (f" ({c['note']})" if c["note"] else "")
                                           for c in b["claims"]] + [""]
    r = b["remake"]
    lines += ["## Why it went viral"] + [f"- {x}" for x in b["why_it_went_viral"]] + [""]
    lines += ["## What it shares with the reference Shorts"] + [f"- {x}" for x in b["shared_with_references"]] + [""]
    lines += ["## Weaknesses"] + [f"- {x}" for x in b["weaknesses"]] + [""]
    lines += ["## Our version", r["angle"], "", f"Target length: {r['target_seconds']} s", "",
              f"Visual style: {r['visual_style']}", "", "Keep:"] + [f"- {x}" for x in r["keep"]]
    lines += ["", "Change:"] + [f"- {x}" for x in r["change"]] + ["", "Title ideas:"] + [f"- {x}" for x in r["title_ideas"]]
    lines += ["", "## What we could not see or hear"] + [f"- {x}" for x in b["unknowns"]] + [""]
    return "\n".join(lines)


def latest(root: Path) -> dict | None:
    try:
        return json.loads((breakdowns_dir(root) / "latest.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
