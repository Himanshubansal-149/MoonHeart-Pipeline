"""Fixer: applies the Reviewer's fixes, re-cuts the Short and has it reviewed again, until it is ready.

Every medium or high issue becomes an action:
- replace_clip: new footage for the scene. Code searches NASA/ESA with the Reviewer's words and adds every clip
  already in our licensed library; Claude (no tools) picks from the thumbnails, avoiding baked-in text.
  Code downloads it, records its licence and updates footage.json and the credits.
- crop_edge: that edge of the scene's frame is cropped away (a date stamp, a label).
- change_headline / change_look: the scene's headline or colour look is overridden.
- an unplanned black screen measured by the Reviewer: a darkening look on those scenes goes back to natural.
Then the Editor re-cuts with its previous plan (no new Claude call) and the Reviewer reviews the new cut.
At most MAX_ROUNDS rounds. Output: data/production/<id>/fixes.json (overrides + every round's log).
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from ..agents.base import SAFETY, AgentFailed, Ctx, LLMAgent, SemanticError, atomic_write
from ..media import footage as fs
from ..schemas import FootagePicks
from ..signals import http
from . import editor, footage, narrator, reviewer

MAX_ROUNDS = 2
PER_SEARCH = 4
MAX_POOL = 30
MIN_FIT = 5            # a replacement must fit at least this well, or the scene keeps its clip
ACT_ON = {"medium", "high"}
NEXT_LOOK = {"darken": "natural", "drain_colour": "natural", "natural": "punch", "punch": "natural",
             "warm": "natural", "cool": "natural"}


class Fixer(LLMAgent):
    name = "fixer"
    schema = FootagePicks
    tools: list[str] = []      # sees thumbnails in the prompt; searching, downloading and rendering are code
    max_turns = 3

    search = staticmethod(fs.search)
    fetch = staticmethod(fs.fetch)
    fits = staticmethod(fs.fits)
    download = staticmethod(fs.download)
    thumb = staticmethod(footage._thumb)
    grab = staticmethod(reviewer.grab_frame)
    editor_cls = editor.ShortsEditor
    reviewer_cls = reviewer.Reviewer

    def run_on(self, ctx: Ctx, video_id: str | None = None, now: datetime | None = None,
               max_rounds: int = MAX_ROUNDS) -> dict:
        now = now or datetime.now(timezone.utc)
        root = ctx.settings.root
        if http.CACHE_DIR is None:
            http.CACHE_DIR = root / "data" / "cache"
        r = footage.FootageScout._remake(root, video_id)
        vid = r["based_on"]
        d = narrator.production_dir(root, vid)
        self._trace_dir = d / "trace"
        log = self._load(d)
        self._looked = {int(n) for n, o in log["overrides"].items() if o.get("look")}
        status = "ready"
        for rnd in range(1, max_rounds + 1):
            e = editor.latest(root, vid)
            if e is None:
                raise AgentFailed("fixer: there is no edited Short yet (run the Editor)")
            rv = reviewer.latest(root, vid)
            if rv is None or rv.get("edit_at") != e["at"]:
                rv = self.reviewer_cls().run_on(ctx, video_id=vid, now=now)
            if rv["verdict"] == "ready":
                status = "ready"
                break
            actions, skipped = self.actions(rv, e)
            if not actions:
                status = "stuck"
                log["rounds"].append({"round": len(log["rounds"]) + 1, "at": _iso(now), "before": rv["verdict"],
                                      "applied": [], "skipped": skipped, "after": rv["verdict"],
                                      "note": "nothing the Fixer can apply; the owner must decide"})
                break
            applied = self.apply(ctx, d, vid, actions, log, skipped)
            atomic_write(d / "fixes.json", json.dumps(log, indent=2, ensure_ascii=False))
            if not applied:               # everything failed or was too weak: re-cutting would change nothing
                status = "stuck"
                log["rounds"].append({"round": len(log["rounds"]) + 1, "at": _iso(now), "before": rv["verdict"],
                                      "applied": [], "skipped": skipped, "after": rv["verdict"],
                                      "note": "no fix could be applied; the owner must decide"})
                break
            self.editor_cls().run_on(ctx, video_id=vid, force=True, now=now, reuse_plan=True)
            after = self.reviewer_cls().run_on(ctx, video_id=vid, force=True, now=now)
            log["rounds"].append({"round": len(log["rounds"]) + 1, "at": _iso(now), "before": rv["verdict"],
                                  "applied": applied, "skipped": skipped, "after": after["verdict"],
                                  "scores_after": after["scores"]})
            atomic_write(d / "fixes.json", json.dumps(log, indent=2, ensure_ascii=False))
            status = after["verdict"]
            if status == "ready":
                break
        log["status"] = status
        log["at"] = _iso(now)
        log["based_on"] = vid
        text = json.dumps(log, indent=2, ensure_ascii=False)
        atomic_write(d / "fixes.json", text)
        return json.loads(text)

    @staticmethod
    def _load(d: Path) -> dict:
        try:
            log = json.loads((d / "fixes.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            log = {}
        return {"overrides": log.get("overrides", {}), "rejected": log.get("rejected", {}),
                "broken": log.get("broken", []),
                "rounds": log.get("rounds", []), "status": log.get("status", "")}

    # ---------------------------------------------------------------- what to do
    def actions(self, rv: dict, e: dict) -> tuple[dict[int, dict], list[str]]:
        """Per scene: {"replace": [searches], "why": [...], "edges": [...], "headline": str, "look": str}."""
        plan = {p["n"]: p for p in e["plan"]["scenes"]}
        acts: dict[int, dict] = {}
        skipped: list[str] = []
        for s in rv["scenes"]:
            for i in s["issues"]:
                if i["severity"] not in ACT_ON or i["fix"] == "none":
                    if i["severity"] in ACT_ON:
                        skipped.append(f"scene {s['n']}: {i['what']} (no fix given)")
                    continue
                a = acts.setdefault(s["n"], {"replace": [], "why": [], "edges": []})
                if i["fix"] == "replace_clip" and i.get("search"):
                    a["replace"].append(i["search"])
                    a["why"].append(i["what"])
                elif i["fix"] == "crop_edge" and i.get("edge"):
                    a["edges"].append(i["edge"])
                elif i["fix"] == "change_headline" and i.get("new_headline"):
                    a["headline"] = i["new_headline"]
                elif i["fix"] == "change_look" and s["n"] in plan and s["n"] not in self._looked:
                    a["look"] = NEXT_LOOK[plan[s["n"]]["look"]]   # once per scene: no flip-flopping
        # a measured black screen that was not planned: undo darkening looks on the scenes it falls in
        times = {p["n"]: (c["start_s"], c["end_s"]) for p, c in zip(e["plan"]["scenes"], e["cuts"])}
        for m in rv.get("measurements", []):
            if m["check"] == "no unplanned black screens" and not m["ok"]:
                for span in m["detail"].split("; "):
                    try:
                        a0, b0 = (float(x.rstrip(" s")) for x in span.split("-"))
                    except ValueError:
                        continue
                    for n, (s0, s1) in times.items():
                        if a0 < s1 and b0 > s0 and plan[n]["look"] in ("darken", "drain_colour"):
                            acts.setdefault(n, {"replace": [], "why": [], "edges": []})["look"] = "natural"
        for n, a in acts.items():
            if a["replace"]:
                a["edges"] = []           # a new clip makes the old crop fix pointless
        return {n: a for n, a in acts.items() if a["replace"] or a["edges"] or a.get("headline") or a.get("look")}, skipped

    # ---------------------------------------------------------------- doing it
    def apply(self, ctx: Ctx, d: Path, vid: str, acts: dict[int, dict], log: dict, skipped: list[str]) -> list[str]:
        applied: list[str] = []
        ov = log["overrides"]
        for n, a in sorted(acts.items()):
            o = ov.setdefault(str(n), {})
            for edge in a["edges"]:
                if edge not in o.setdefault("crop_edges", []):
                    o["crop_edges"].append(edge)
                    applied.append(f"scene {n}: crop the {edge} edge")
            if a.get("headline"):
                o["headline"] = a["headline"]
                applied.append(f"scene {n}: headline → {a['headline']}")
            if a.get("look"):
                o["look"] = a["look"]
                applied.append(f"scene {n}: look → {a['look']}")
        replace = {n: a for n, a in acts.items() if a["replace"]}
        if replace:
            applied += self.replace_clips(ctx, d, vid, replace, log, skipped)
        return applied

    def _library(self, media: Path, thumbs: Path) -> dict[str, tuple[fs.Clip, Path]]:
        """Clips we already hold with a recorded licence: free to reuse, no download."""
        try:
            led = json.loads((fs.footage_dir(media) / "licences.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        out = {}
        for name, x in led.items():
            path = fs.footage_dir(media) / x.get("path", name)
            if not path.exists() or not x.get("licence"):
                continue
            key = Path(name).stem
            c = fs.Clip(key=key, source=x.get("source", "svs"), page=x.get("page", ""), title=x.get("title", key),
                        credit=x.get("credit", ""), duration_s=x.get("seconds"))
            t = thumbs / f"{key}.jpg"
            if not t.exists():
                try:
                    self.grab(path, (x.get("seconds") or 10) / 2, t)
                except (RuntimeError, OSError):
                    continue
            out[key] = (c, path)
        return out

    def replace_clips(self, ctx: Ctx, d: Path, vid: str, replace: dict[int, dict], log: dict,
                      skipped: list[str]) -> list[str]:
        root, media = ctx.settings.root, ctx.settings.media
        f = footage.latest(root, vid) or {"scenes": []}
        current = {s["n"]: s.get("clip") for s in f["scenes"]}
        for n in replace:
            if current.get(n):
                rej = log["rejected"].setdefault(str(n), [])
                if current[n] not in rej:
                    rej.append(current[n])
        thumbs = d / "thumbs"
        lib = self._library(media, thumbs)
        pool: dict[str, fs.Clip] = {k: c for k, (c, _) in lib.items()}
        images: dict[str, Path] = {k: thumbs / f"{k}.jpg" for k in lib}
        for n, a in replace.items():
            for q in a["replace"]:
                try:
                    urls = self.search(q)[:PER_SEARCH * 3]
                except http.HttpError:
                    continue
                for u in urls:
                    if len(pool) >= MAX_POOL:
                        break
                    try:
                        c = self.fetch(u)
                    except http.HttpError:
                        continue
                    if not c or c.problem or c.key in pool or c.key in log.get("broken", []):
                        continue
                    self.fits(c)
                    t = self.thumb(c.thumb, thumbs / f"{c.key}.jpg") if not c.problem and c.thumb else None
                    if t:
                        pool[c.key], images[c.key] = c, t
        self._pool = pool
        self._need = sorted(replace)
        self._rejected = {int(k): set(v) for k, v in log["rejected"].items()}
        self._neighbours = {n: {current.get(n - 1), current.get(n + 1)} - {None} for n in replace}
        listing = [{"image": i + 1, "in_our_library": k in lib, **c.brief()} for i, (k, c) in enumerate(pool.items())]
        task = {"scenes_to_fix": [{"n": n, "line": next((s.get("narration", "") for s in f["scenes"] if s["n"] == n), ""),
                                   "reviewer_said": a["why"], "searched": a["replace"],
                                   "do_not_use": sorted(self._rejected.get(n, []))} for n, a in sorted(replace.items())],
                "candidates (image k is the k-th picture above)": listing}
        brief = (root / "agents" / "fixer.md").read_text(encoding="utf-8")
        prompt = "\n\n".join([SAFETY, "YOUR BRIEF:\n" + brief,
                              "TASK INPUT:\n" + json.dumps(task, ensure_ascii=False, indent=1),
                              self.output_contract(FootagePicks)])
        picks, _, _ = self.ask(ctx, prompt, FootagePicks, self.check_picks, images=[images[k] for k in pool])
        done: list[str] = []
        by_n = {s["n"]: s for s in f["scenes"]}
        for p in picks.picks:
            if p.fit < MIN_FIT:
                skipped.append(f"scene {p.n}: the best replacement only fits {p.fit}/10, so the scene keeps its clip "
                               f"(needs footage like: {', '.join(replace[p.n]['replace'])})")
                continue
            path, key = None, None
            for k in (p.clip, p.backup):
                if not k:
                    continue
                if k in lib:
                    path, key = lib[k][1], k
                    break
                try:
                    path, key = self.download(media, pool[k]), k
                    break
                except (http.HttpError, OSError) as ex:
                    skipped.append(f"scene {p.n}: could not download {k}: {ex}")
                    if k not in log.setdefault("broken", []):
                        log["broken"].append(k)     # never offered again
            if path is None:
                skipped.append(f"scene {p.n}: no replacement clip could be fetched")
                continue
            c = pool[key]
            s = by_n.setdefault(p.n, {"n": p.n})
            s.setdefault("replaced", []).append(s.get("clip"))
            s.update({"clip": key, "file": path.as_posix(), "title": c.title, "page": c.page, "source": c.source,
                      "clip_seconds": c.duration_s, "framing": p.framing, "start": p.start, "fit": p.fit,
                      "why": p.why, "backup": p.backup})
            log["overrides"].get(str(p.n), {}).pop("crop_edges", None)
            done.append(f"scene {p.n}: new clip “{c.title}” (fit {p.fit}/10)")
        f["scenes"] = sorted(by_n.values(), key=lambda s: s["n"])
        self._recredit(media, f)
        atomic_write(d / "footage.json", json.dumps(f, indent=2, ensure_ascii=False))
        return done

    def check_picks(self, out: FootagePicks) -> FootagePicks:
        problems: list[str] = []
        got = sorted(p.n for p in out.picks)
        if got != self._need:
            problems.append(f"pick exactly one clip for each scene {self._need} (you gave {got})")
        for p in out.picks:
            for k in (p.clip, p.backup):
                if k is not None and k not in self._pool:
                    problems.append(f"scene {p.n}: '{k}' is not a candidate key")
                elif k in self._rejected.get(p.n, set()):
                    problems.append(f"scene {p.n}: '{k}' was already rejected for this scene; pick another")
            if p.backup == p.clip:
                problems.append(f"scene {p.n}: the backup must differ from the clip")
            near = {p.clip, p.backup} & self._neighbours.get(p.n, set())
            if near:
                problems.append(f"scene {p.n}: {sorted(near)} is already used by the scene next to it; vary the Short")
        if problems:
            raise SemanticError("; ".join(problems))
        return out

    @staticmethod
    def _recredit(media: Path, f: dict) -> None:
        """The description credit always matches the clips actually used."""
        try:
            led = json.loads((fs.footage_dir(media) / "licences.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            led = {}
        used = [Path(s["file"]).name for s in f["scenes"] if s.get("file")]
        lines = list(dict.fromkeys(led[u]["credit_line"] for u in used if led.get(u, {}).get("credit_line")))
        if lines:
            f["credits"] = lines
            f["description_credit"] = "Visuals: " + "; ".join(lines) + ". Not endorsed by NASA or ESA."
        f["licences"] = [{"clip": Path(u).stem, "source": led[u].get("source"), "page": led[u].get("page"),
                          "licence": led[u].get("licence"), "credit": led[u].get("credit")}
                         for u in dict.fromkeys(used) if u in led]


def _iso(t: datetime) -> str:
    return t.strftime("%Y-%m-%dT%H:%M:%SZ")


def latest(root: Path, vid: str) -> dict | None:
    try:
        return json.loads((narrator.production_dir(root, vid) / "fixes.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
