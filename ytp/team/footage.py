"""Footage scout: real NASA / ESA footage for every scene of our Short, with its licence and credit recorded.

1. Claude (no tools) turns each scene into searches NASA and ESA would title their videos by.
2. Code searches NASA's Scientific Visualization Studio, ESA/Hubble and ESA/Webb, opens every result page and
   keeps only clips we may use: free or CC BY 4.0 licence, no copyright holder in the credits, a real HD file,
   not a presented episode.
3. Claude sees the candidates' thumbnails and picks the best clip (and a backup) for every scene.
When the Remaker already wrote the Short around footage (footage mode), steps 1-3 are skipped: its clips are used.
4. Code downloads the picks once into data/footage/, records each licence in data/footage/licences.json, and
   writes data/production/<original id>/footage.json + footage.md with the credits for the description.
"""
from __future__ import annotations

import io
import json
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

from ..agents.base import SAFETY, AgentFailed, Ctx, LLMAgent, SemanticError, atomic_write
from ..media import footage as fs
from ..schemas import FootagePick, FootagePicks, FootageSearch, SceneSearch
from ..signals import http
from . import narrator, remaker

PER_SCENE = 6         # candidates kept per scene
MAX_POOL = 30         # thumbnails shown to Claude at most
MAX_USES = 2          # one clip for at most this many scenes
THUMB_SIDE = 480
SAFE_HOSTS = {"assets.science.nasa.gov", "svs.gsfc.nasa.gov", "science.nasa.gov",
              "cdn.esahubble.org", "esahubble.org", "cdn.esawebb.org", "esawebb.org",
              "images-assets.nasa.gov", "upload.wikimedia.org", "thumb.wikimedia.org"}


def _shrink(data: bytes) -> bytes:
    from PIL import Image
    im = Image.open(io.BytesIO(data))
    im.thumbnail((THUMB_SIDE, THUMB_SIDE))
    buf = io.BytesIO()
    im.convert("RGB").save(buf, "JPEG", quality=82)
    return buf.getvalue()


def _thumb(url: str, out: Path) -> Path | None:
    if out.exists():
        return out
    host = urllib.parse.urlsplit(url).hostname or ""
    if host not in SAFE_HOSTS:
        return None
    try:
        req = urllib.request.Request(url, headers={"User-Agent": http.UA})
        with urllib.request.urlopen(req, timeout=30) as r:
            data = r.read(8 << 20)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(_shrink(data))
        return out
    except Exception:  # noqa: BLE001 - a candidate without a picture is simply not shown
        return None


class FootageScout(LLMAgent):
    name = "footage"
    schema = FootagePicks
    tools: list[str] = []      # sees pictures inside the prompt; searching and downloading is done by code
    max_turns = 3

    # the web parts are attributes so tests can replace them
    search = staticmethod(fs.search)
    fetch = staticmethod(fs.fetch)
    thumb = staticmethod(_thumb)
    download = staticmethod(fs.download)
    fits = staticmethod(fs.fits)

    def run_on(self, ctx: Ctx, video_id: str | None = None, force: bool = False,
               now: datetime | None = None) -> dict:
        now = now or datetime.now(timezone.utc)
        root = ctx.settings.root
        self._media = ctx.settings.media
        if http.CACHE_DIR is None:
            http.CACHE_DIR = root / "data" / "cache"
        r = self._remake(root, video_id)
        vid = r["based_on"]
        d = narrator.production_dir(root, vid)
        if not force and (d / "footage.json").exists():
            return json.loads((d / "footage.json").read_text(encoding="utf-8"))
        self._trace_dir = d / "trace"
        scenes = self._scenes(root, r)
        if r.get("mode") == "footage":
            result = self._planned(ctx, root, vid, r, scenes, now)
            d.mkdir(parents=True, exist_ok=True)
            atomic_write(d / "footage.json", json.dumps(result, indent=2, ensure_ascii=False))
            atomic_write(d / "footage.md", footage_md(result))
            return result
        brief = (root / "agents" / "footage.md").read_text(encoding="utf-8")
        base = [SAFETY, "YOUR BRIEF:\n" + brief]

        # 1. searches
        self._ns = [s["n"] for s in scenes]
        task = {"short": r["title"], "look": r["style"]["look"], "scenes": scenes}
        q, _, _ = self.ask(ctx, "\n\n".join(base + ["STEP 1: write the searches.",
                                                     "TASK INPUT:\n" + json.dumps(task, ensure_ascii=False, indent=1),
                                                     self.output_contract(FootageSearch)]),
                           FootageSearch, self._check_search)

        # 2. candidates (code)
        pool, per_scene = self._candidates(q, d / "thumbs")
        if not pool:
            raise AgentFailed("footage: no usable NASA or ESA clip was found for any scene")
        self._pool = pool

        # 3. picks
        listing = [{"image": i + 1, **c.brief()} for i, c in enumerate(pool.values())]
        task = {"short": r["title"], "scenes": [{**s, "need": next(x.need for x in q.scenes if x.n == s["n"]),
                                                  "best_matches": per_scene.get(s["n"], [])} for s in scenes],
                "candidates (image k is the k-th picture above)": listing}
        picks, _, _ = self.ask(ctx, "\n\n".join(base + ["STEP 2: pick the clips.",
                                                         "TASK INPUT:\n" + json.dumps(task, ensure_ascii=False, indent=1),
                                                         self.output_contract(FootagePicks)]),
                               FootagePicks, self._check_picks, images=[self._thumbs[k] for k in pool])

        # 4. downloads and licences (code)
        result = self._fetch_picks(root, vid, r, scenes, q, picks, now)
        d.mkdir(parents=True, exist_ok=True)
        atomic_write(d / "footage.json", json.dumps(result, indent=2, ensure_ascii=False))
        atomic_write(d / "footage.md", footage_md(result))
        return result

    # ---------------------------------------------------------------- inputs
    @staticmethod
    def _remake(root: Path, video_id: str | None) -> dict:
        if video_id:
            p = remaker.remakes_dir(root) / video_id / "remake.json"
            if not p.exists():
                raise AgentFailed(f"footage: {video_id} has not been remade yet")
            return json.loads(p.read_text(encoding="utf-8"))
        r = remaker.latest(root)
        if r is None:
            raise AgentFailed("footage: the Remaker has not written a Short yet")
        return r

    @staticmethod
    def _scenes(root: Path, r: dict) -> list[dict]:
        """The remake's scenes, re-timed to the recorded voice when the Narrator has run."""
        v = narrator.latest(root, r["based_on"])
        times = {s["n"]: (s["start_s"], s["end_s"]) for s in (v or {}).get("scenes", [])}
        out = []
        for s in r["scenes"]:
            a, b = times.get(s["n"], (s["start_s"], s["end_s"]))
            out.append({"n": s["n"], "start_s": a, "end_s": b, "seconds": round(b - a, 2), "beat": s["beat"],
                        "narration": s["narration"], "on_screen_text": s["on_screen_text"], "visual": s["visual"]})
        return out

    def _planned(self, ctx: Ctx, root: Path, vid: str, r: dict, scenes: list[dict], now: datetime) -> dict:
        """The Remaker chose a clip for every scene from its footage menu: download those, no Claude call."""
        p = remaker.remakes_dir(root) / vid / "menu.json"
        if not p.exists():
            raise AgentFailed(f"footage: the Remaker's footage menu for {vid} is missing; run the Remaker again")
        menu = json.loads(p.read_text(encoding="utf-8"))
        self._pool = {c["key"]: fs.Clip(**remaker._clip_fields(c)) for c in menu["clips"]}
        plan = {s["n"]: s for s in r["scenes"]}
        missing = [n for n, s in plan.items() if s.get("clip") not in self._pool]
        if missing:
            raise AgentFailed(f"footage: scenes {missing} name no clip from the Remaker's menu")
        picks = FootagePicks(picks=[FootagePick(
            n=n, clip=s["clip"], backup=s.get("backup_clip") if s.get("backup_clip") in self._pool else None,
            framing=s.get("framing") or "fill", start=s.get("clip_start") or "start", fit=s.get("clip_fit") or 6,
            why=("written for this clip: " + s["visual"])[:300]) for n, s in sorted(plan.items())])
        q = FootageSearch(scenes=[SceneSearch(n=n, need=s["visual"][:200], queries=menu["queries"][:3])
                                  for n, s in sorted(plan.items())])
        self._files = {}
        out = self._fetch_picks(root, vid, r, scenes, q, picks, now)
        out["chosen_by"] = "remaker"
        empty = [s["n"] for s in out["scenes"] if not s["clip"]]
        if empty:   # a chosen clip and its backup would not download: Claude picks another from the same menu
            usable = {k: c for k, c in self._pool.items() if self._files.get(k, True) is not None}
            thumbs = {c["key"]: Path(c["thumb_file"]) for c in menu["clips"]}
            usable = {k: c for k, c in usable.items() if thumbs[k].exists()}
            if usable:
                full, self._pool = self._pool, usable
                self._ns = empty
                brief = (root / "agents" / "footage.md").read_text(encoding="utf-8")
                task = {"short": r["title"], "scenes": [s for s in scenes if s["n"] in empty],
                        "candidates (image k is the k-th picture above)": [
                            {"image": i + 1, **c.brief()} for i, c in enumerate(usable.values())]}
                again, _, _ = self.ask(ctx, "\n\n".join([SAFETY, "YOUR BRIEF:\n" + brief,
                                                         "The clips chosen for these scenes could not be downloaded. "
                                                         "Pick another clip for each.",
                                                         "TASK INPUT:\n" + json.dumps(task, ensure_ascii=False, indent=1),
                                                         self.output_contract(FootagePicks)]),
                                       FootagePicks, self._check_picks, images=[thumbs[k] for k in usable])
                self._pool = full
                new = {x.n: x for x in again.picks}
                picks.picks = [new.get(x.n, x) for x in picks.picks]
                out = self._fetch_picks(root, vid, r, scenes, q, picks, now)
                out["chosen_by"] = "remaker"
                out["notes"].append(f"scenes {empty}: the Remaker's clips would not download; the Footage scout "
                                    "picked others from the same menu")
        return out

    # ---------------------------------------------------------------- checks
    def _check_search(self, out: FootageSearch) -> FootageSearch:
        got = sorted(s.n for s in out.scenes)
        if got != sorted(self._ns):
            raise SemanticError(f"give searches for exactly these scenes: {self._ns} (you gave {got})")
        for s in out.scenes:
            for q in s.queries:
                if not 1 <= len(q.split()) <= 6:
                    raise SemanticError(f"scene {s.n}: '{q}' must be 2 to 5 plain words")
        return out

    def _check_picks(self, out: FootagePicks) -> FootagePicks:
        problems: list[str] = []
        got = sorted(p.n for p in out.picks)
        if got != sorted(self._ns):
            problems.append(f"pick exactly one clip for each scene {self._ns} (you gave {got})")
        uses: dict[str, int] = {}
        for p in out.picks:
            if p.clip not in self._pool:
                problems.append(f"scene {p.n}: '{p.clip}' is not a candidate key")
            if p.backup is not None and (p.backup not in self._pool or p.backup == p.clip):
                problems.append(f"scene {p.n}: the backup must be a different candidate key, or null")
            uses[p.clip] = uses.get(p.clip, 0) + 1
        over = [k for k, n in uses.items() if n > MAX_USES]
        if over:
            problems.append(f"use one clip for at most {MAX_USES} scenes: {over}")
        if problems:
            raise SemanticError("; ".join(problems))
        out.picks = sorted(out.picks, key=lambda p: p.n)
        return out

    # ---------------------------------------------------------------- search (code)
    def _candidates(self, q: FootageSearch, thumbs_dir: Path) -> tuple[dict[str, fs.Clip], dict[int, list[str]]]:
        seen: dict[str, fs.Clip | None] = {}
        per_scene: dict[int, list[fs.Clip]] = {}
        for s in q.scenes:
            got: list[fs.Clip] = []
            for query in s.queries:
                for url in self.search(query):
                    if url not in seen:
                        try:
                            seen[url] = self.fetch(url)
                        except http.HttpError:
                            seen[url] = None
                    c = seen[url]
                    if c and not c.problem and c.key not in {x.key for x in got}:
                        if not getattr(c, "_sized", False):
                            self.fits(c)
                            c._sized = True
                        if not c.problem:
                            got.append(c)
                if len(got) >= PER_SCENE:
                    break
            per_scene[s.n] = got[:PER_SCENE]
        # round-robin so every scene gets candidates before any scene gets many
        pool: dict[str, fs.Clip] = {}
        self._thumbs: dict[str, Path] = {}
        for i in range(PER_SCENE):
            for s in q.scenes:
                lst = per_scene[s.n]
                if i < len(lst) and lst[i].key not in pool and len(pool) < MAX_POOL:
                    t = self.thumb(lst[i].thumb, thumbs_dir / f"{lst[i].key}.jpg") if lst[i].thumb else None
                    if t:
                        pool[lst[i].key] = lst[i]
                        self._thumbs[lst[i].key] = t
        return pool, {n: [c.key for c in lst if c.key in pool] for n, lst in per_scene.items()}

    # ---------------------------------------------------------------- downloads (code)
    def _fetch_picks(self, root: Path, vid: str, r: dict, scenes: list[dict], q: FootageSearch,
                     picks: FootagePicks, now: datetime) -> dict:
        files: dict[str, Path | None] = self.__dict__.setdefault("_files", {})
        media = self._media

        def get(key: str | None) -> Path | None:
            if key is None:
                return None
            if key not in files:
                try:
                    files[key] = self.download(media, self._pool[key])
                except (http.HttpError, OSError) as e:
                    files[key] = None
                    notes.append(f"could not download {key}: {e}")
            return files[key]

        notes: list[str] = []
        need = {s.n: s.need for s in q.scenes}
        out_scenes, gaps = [], list(picks.gaps)
        for sc, p in zip(scenes, picks.picks):
            key, path = p.clip, get(p.clip)
            if path is None and p.backup:
                key, path = p.backup, get(p.backup)
            if path is None:
                gaps.append(f"scene {sc['n']}: no clip could be downloaded")
            c = self._pool[key]
            out_scenes.append({**{k: sc[k] for k in ("n", "start_s", "end_s", "seconds", "narration")},
                               "need": need[sc["n"]], "clip": key if path else None,
                               "file": path.as_posix() if path else None,
                               "clip_seconds": c.duration_s, "title": c.title, "page": c.page, "source": c.source,
                               "framing": p.framing, "start": p.start, "fit": p.fit, "why": p.why,
                               "backup": p.backup})
            if path and c.duration_s and c.duration_s < sc["seconds"]:
                notes.append(f"scene {sc['n']}: the clip is {c.duration_s:g} s for a {sc['seconds']:g} s scene; "
                             "the editor must slow it or hold its last frame")
        used = [self._pool[k] for k in dict.fromkeys(s["clip"] for s in out_scenes if s["clip"])]
        credits = list(dict.fromkeys(c.credit_line() for c in used))
        return {"at": now.strftime("%Y-%m-%dT%H:%M:%SZ"), "based_on": vid, "title": r["title"],
                "scenes": out_scenes, "gaps": gaps, "notes": notes,
                "credits": credits,
                "description_credit": "Visuals: " + "; ".join(credits) + ". Not endorsed by NASA or ESA.",
                "licences": [{"clip": c.key, "source": c.source, "page": c.page, "licence": c.licence,
                              "credit": c.credit} for c in used],
                "rules": ["drop every clip's own sound (ESA music is not CC BY)",
                          "no NASA or ESA logos; do not imply they endorse the channel",
                          "put description_credit in the video description"],
                "searched": {str(s.n): s.queries for s in q.scenes},
                "candidates": len(self._pool)}


def footage_md(f: dict) -> str:
    lines = [f"# Footage for “{f['title']}”", "", f"{f['candidates']} usable clips were found; "
             f"{len({s['clip'] for s in f['scenes'] if s['clip']})} are used.", "", "## Scenes", ""]
    for s in f["scenes"]:
        lines += [f"### {s['n']}. {s['start_s']:g}–{s['end_s']:g} s (fit {s['fit']}/10)",
                  f"> {s['narration']}", "",
                  f"- Needs: {s['need']}",
                  f"- Clip: [{s['title']}]({s['page']}) → `{s['file']}`" if s["file"] else "- Clip: **none downloaded**",
                  f"- Framing: {s['framing']}, from the {s['start']} · {s['why']}", ""]
    if f["gaps"]:
        lines += ["## Gaps"] + [f"- {g}" for g in f["gaps"]] + [""]
    if f["notes"]:
        lines += ["## Notes"] + [f"- {n}" for n in f["notes"]] + [""]
    lines += ["## Credit for the description", "", f["description_credit"], "", "## Licences"]
    lines += [f"- {x['clip']}: {x['licence']} ([page]({x['page']}))" for x in f["licences"]]
    lines += ["", "## Rules"] + [f"- {x}" for x in f["rules"]] + [""]
    return "\n".join(lines)


def latest(root: Path, vid: str) -> dict | None:
    try:
        return json.loads((narrator.production_dir(root, vid) / "footage.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
