"""Packager: the title, description, hashtags, tags and pinned comment around our finished Short.

Claude (no tools) writes the creative part in MoonHeart's voice. Code checks it (length, no clickbait caps,
not the original's words, no NASA/ESA in the title, no numbers the Short does not say, never a line the
owner rejected) and assembles the description with the parts that must always be there: the footage credits
and "not endorsed" line, our own music, AI narration, and the sources of the Short's facts.
It also prepares the exact upload settings for the Publisher (category, not made for kids, private).
Output: data/production/<id>/package.json + package.md (copy-paste ready).
"""
from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path

from ..agents.base import SAFETY, AgentFailed, Ctx, LLMAgent, SemanticError, atomic_write
from ..schemas import PackageOutput
from . import breakdown, editor, footage, narrator, remaker, reviewer

CATEGORY_SCIENCE_TECH = "28"
MAX_DESCRIPTION = 5000
MAX_TAG_CHARS = 450
EMOJI = re.compile(r"[\U0001F300-\U0001FAFF\u2600-\u27BF]")
AGENCY = re.compile(r"\b(nasa|esa)\b", re.I)
HYPE = re.compile(r"you won'?t believe|gone wrong|must watch|shocking|insane|100%|\(not clickbait\)", re.I)


def _words(s: str) -> list[str]:
    return re.findall(r"[a-z0-9']+", s.lower())


def _grams(s: str, n: int) -> set[tuple[str, ...]]:
    w = _words(s)
    return {tuple(w[i:i + n]) for i in range(len(w) - n + 1)}


def rejected_lines(root: Path) -> list[str]:
    """Lines the owner rejected (brand/rejected_copy.txt, one per line): never used again."""
    p = root / "brand" / "rejected_copy.txt"
    try:
        return [x.strip() for x in p.read_text(encoding="utf-8").splitlines() if x.strip() and not x.startswith("#")]
    except OSError:
        return []


class Packager(LLMAgent):
    name = "packager"
    schema = PackageOutput
    tools: list[str] = []
    max_turns = 3

    def run_on(self, ctx: Ctx, video_id: str | None = None, force: bool = False,
               now: datetime | None = None) -> dict:
        now = now or datetime.now(timezone.utc)
        root = ctx.settings.root
        r = footage.FootageScout._remake(root, video_id)
        vid = r["based_on"]
        d = narrator.production_dir(root, vid)
        e = editor.latest(root, vid)
        if e is None or not (d / "short.mp4").exists():
            raise AgentFailed("packager: there is no finished Short yet (run the Editor)")
        if not force and (d / "package.json").exists():
            old = json.loads((d / "package.json").read_text(encoding="utf-8"))
            if old.get("edit_at") == e["at"]:
                return old
        self._trace_dir = d / "trace"
        v = narrator.latest(root, vid) or {}
        rv = reviewer.latest(root, vid)
        b = breakdown.latest(root)
        orig = r["original"]
        self._original = [orig.get("title", "")] + ([b["video"].get("title", "")] if b and b["video"]["id"] == vid else [])
        self._spoken = " ".join(ln["text"] for ln in v.get("lines", [])) or " ".join(s["narration"] for s in r["scenes"])
        self._rejected = rejected_lines(root)
        brand = root / "brand" / "CHANNEL_DESCRIPTION.md"
        task = {"channel": ctx.settings.channel_name or "MoonHeart",
                "channel_description (the voice to write in)": brand.read_text(encoding="utf-8") if brand.exists() else "",
                "our_short": {"working_title": r["title"], "logline": r["logline"], "spoken_script": self._spoken,
                              "headlines": [p["headline"] for p in e["plan"]["scenes"]], "seconds": e["seconds"],
                              "loops": r["loops"]},
                "original_short (do not copy)": {"title": orig.get("title"), "url": orig.get("url")},
                "trending_tags_in_the_niche": self._trend_tags(root),
                "rejected_lines": self._rejected}
        brief = (root / "agents" / "packager.md").read_text(encoding="utf-8")
        prompt = "\n\n".join([SAFETY, "YOUR BRIEF:\n" + brief,
                              "TASK INPUT:\n" + json.dumps(task, ensure_ascii=False, indent=1),
                              self.output_contract()])
        out, _, _ = self.ask(ctx, prompt, PackageOutput, self.check_package)

        f = footage.latest(root, vid) or {}
        description = self.describe(out, r, f, e)
        result = {"at": now.strftime("%Y-%m-%dT%H:%M:%SZ"), "based_on": vid, "edit_at": e["at"],
                  "review_verdict": rv["verdict"] if rv and rv.get("edit_at") == e["at"] else "not reviewed",
                  **out.model_dump(mode="json", exclude={"self_check", "messages"}),
                  "description": description,
                  "upload": {"snippet": {"title": out.title, "description": description, "tags": out.tags,
                                         "categoryId": CATEGORY_SCIENCE_TECH, "defaultLanguage": "en",
                                         "defaultAudioLanguage": "en"},
                             "status": {"privacyStatus": "private", "selfDeclaredMadeForKids": False,
                                        "containsSyntheticMedia": False, "embeddable": True,
                                        "license": "youtube"},
                             "file": "short.mp4"},
                  "owner_checks": [
                      "Altered or synthetic content: set to No. The narrator is an AI voice that imitates no real "
                      "person, and the footage is real NASA/ESA visualisation. Switch it to Yes if any scene could "
                      "be mistaken for a real event.",
                      "Not made for kids: the channel's audience is 13 to 40.",
                      "Pin the pinned comment after the upload."]}
        text = json.dumps(result, indent=2, ensure_ascii=False)
        atomic_write(d / "package.json", text)
        atomic_write(d / "package.md", package_md(result))
        return json.loads(text)

    @staticmethod
    def _trend_tags(root: Path) -> list[str]:
        """Tags the Picker's top 10 trending Shorts use: a hint of what viewers search for."""
        from . import picker
        tags: list[str] = []
        for t in (picker.latest(root) or {}).get("top10", []):
            tags += [x for x in t.get("tags", []) if isinstance(x, str)]
        return list(dict.fromkeys(tags))[:30]

    # ---------------------------------------------------------------- checks
    def check_package(self, out: PackageOutput) -> PackageOutput:
        problems: list[str] = []
        t = out.title
        if len(EMOJI.findall(t)) > 1:
            problems.append("the title may have at most one emoji")
        letters = re.sub(r"[^A-Za-z]", "", t)
        if letters and sum(c.isupper() for c in letters) / len(letters) > 0.6:
            problems.append("the title must not be in capitals")
        if HYPE.search(t + " " + out.opening):
            problems.append("no clickbait phrases (you won't believe, shocking, insane...)")
        if AGENCY.search(t):
            problems.append("never NASA or ESA in the title: they do not endorse us")
        orig = set().union(*(_grams(x, 4) for x in self._original if x)) if self._original else set()
        if _grams(t, 4) & orig or any(_words(t) == _words(x) for x in self._original if x):
            problems.append("the title copies the original Short's words; write our own")
        spoken = set(re.findall(r"\d+", self._spoken))
        extra = sorted(set(re.findall(r"\d+", t + " " + out.opening)) - spoken)
        if extra:
            problems.append(f"numbers {extra} are not in the Short; do not add facts")
        tags = [h for h in out.hashtags]
        if not any(h.lower() == "#shorts" for h in tags):
            problems.append("hashtags must include #Shorts")
        bad = [h for h in tags if not re.fullmatch(r"#[A-Za-z0-9_]{2,30}", h)]
        if bad:
            problems.append(f"hashtags must be # plus letters or numbers, no spaces: {bad}")
        if any(h.lower() in ("#nasa", "#esa") for h in tags):
            problems.append("no #NASA or #ESA hashtag: they do not endorse us")
        if len({h.lower() for h in tags}) != len(tags):
            problems.append("hashtags must not repeat")
        if any("#" in x or len(x) > 30 for x in out.tags):
            problems.append("tags are plain phrases of at most 30 characters, no #")
        if len(",".join(out.tags)) > MAX_TAG_CHARS:
            problems.append(f"tags must total at most {MAX_TAG_CHARS} characters")
        if not out.pinned_comment.rstrip().endswith("?"):
            problems.append("the pinned comment must be a question")
        low = " ".join([t, out.opening, out.pinned_comment]).lower()
        reused = [x for x in self._rejected if x.lower() in low]
        if reused:
            problems.append(f"these lines were rejected by the owner; never use them: {reused[:3]}")
        if problems:
            raise SemanticError("; ".join(problems))
        return out

    # ---------------------------------------------------------------- the description (code)
    @staticmethod
    def describe(out: PackageOutput, r: dict, f: dict, e: dict) -> str:
        """The song is added in the YouTube app at upload, and YouTube labels it itself: no music line here."""
        credit = f.get("description_credit") or e.get("credits") or ""
        if not credit:
            raise AgentFailed("packager: the footage credit is missing; run the Footage scout again")
        parts = [out.opening.strip(), "", " ".join(out.hashtags), "", credit]
        if r.get("voice_over") is not False:
            parts.append("Narration: AI voice.")
        if r.get("facts"):
            parts += ["", "Sources:"] + [f"• {x['source_name']}: {x['source_url']}" for x in r["facts"]]
        text = "\n".join(parts).strip()
        if len(text) > MAX_DESCRIPTION:
            raise AgentFailed("packager: the description is too long for YouTube")
        return text


def package_md(p: dict) -> str:
    lines = [f"# Package: {p['title']}", "",
             f"Review verdict: **{p['review_verdict']}**" + ("" if p["review_verdict"] == "ready" else
                                                             " (fix the Short before posting)"), "",
             "## Title", "", p["title"], "", "Other options: " + " · ".join(p["title_options"]), "",
             "## Description", "", "```", p["description"], "```", "",
             "## Tags", "", ", ".join(p["tags"]), "", "## Pinned comment", "", p["pinned_comment"], "",
             "## Upload settings", "",
             "- Category: Science & Technology", "- Audience: not made for kids",
             "- Visibility: private until you approve", "", "## Check before posting"]
    lines += [f"- {x}" for x in p["owner_checks"]]
    return "\n".join(lines) + "\n"


def latest(root: Path, vid: str) -> dict | None:
    try:
        return json.loads((narrator.production_dir(root, vid) / "package.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
