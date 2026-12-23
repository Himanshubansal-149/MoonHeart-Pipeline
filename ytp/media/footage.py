"""Free space footage with a licence we can use on a monetised channel, and a record of every clip's credit.

Sources (all checked by hand on 2026-12-23):
- NASA's Scientific Visualization Studio (svs.gsfc.nasa.gov, now served from science.nasa.gov/svs/...).
  NASA media guidelines: free to use, credit NASA, no NASA logo, no implied endorsement. Any page whose
  credits name a copyright holder is skipped.
- ESA/Hubble (esahubble.org) and ESA/Webb (esawebb.org): videos are CC BY 4.0, commercial use allowed with
  a clear credit; their logos and their MUSIC are not covered, so we always drop the clip's audio.
- NOT esa.int: its videos forbid commercial use without permission.

Pages are untrusted data: we only read titles, credits, durations and file links from them.
"""
from __future__ import annotations

import html
import json
import re
import subprocess
import urllib.parse
import urllib.request
from dataclasses import asdict, dataclass, field
from pathlib import Path

from ..signals import http

SVS_SEARCH = "https://science.nasa.gov/wp-json/wp/v2/search?search={q}&per_page=20"
ESA = {"esahubble": "https://esahubble.org", "esawebb": "https://esawebb.org"}
ESA_CDN = {"esahubble": "https://cdn.esahubble.org", "esawebb": "https://cdn.esawebb.org"}
LICENCE = {
    "svs": ("NASA media usage guidelines (free to use with credit; no NASA logo, no implied endorsement)",
            "https://www.nasa.gov/nasa-brand-center/images-and-media/"),
    "esahubble": ("CC BY 4.0 (videos; music not included)", "https://esahubble.org/copyright/"),
    "esawebb": ("CC BY 4.0 (videos; music not included)", "https://esawebb.org/copyright/"),
}
# credits that mean someone else owns part of the clip
NOT_FREE = re.compile(r"©|\(c\)\s*\d{4}|copyright|all rights reserved|used with permission|under licen[cs]e|"
                      r"shutterstock|getty|istock|pond5|adobe stock|storyblocks|artgrid", re.I)
# episodes with presenters, interviews or heavy titles: not usable as B-roll
NOT_BROLL = re.compile(r"hubblecast|webbcast|esocast|trailer|documentary|interview|episode|podcast|"
                       r"press conference|briefing|q&a|webinar", re.I)
# SVS file variants we never want (domes, 360, stereo, labelled or print stills)
BAD_VARIANT = re.compile(r"dome|fisheye|equirect|360|_vr|stereo|sbs|_print|preview|thumb|searchweb|captions?|"
                         r"label|_text|_date|annotat", re.I)
MAX_BYTES = 300 * 1024 * 1024   # 4K when it is small enough, else HD: a Short uses only seconds of a clip
FILE_HOSTS = {"assets.science.nasa.gov", "svs.gsfc.nasa.gov", "cdn.esahubble.org", "cdn.esawebb.org"}


@dataclass
class Clip:
    key: str                 # svs5570, esahubble_heic1301a ...
    source: str              # svs | esahubble | esawebb
    page: str
    title: str
    description: str = ""
    credit: str = ""
    thumb: str = ""
    files: list[str] = field(default_factory=list)   # best first
    duration_s: float | None = None
    problem: str = ""        # why it cannot be used ("" = usable)

    @property
    def licence(self) -> str:
        return LICENCE[self.source][0]

    def credit_line(self) -> str:
        if self.source == "svs":
            return "NASA's Goddard Space Flight Center Scientific Visualization Studio"
        who = "ESA/Hubble" if self.source == "esahubble" else "ESA/Webb"
        c = self.credit
        if not c or len(c) > 160:
            return f"{who}, CC BY 4.0"
        return (c if who.lower() in c.lower().replace(" ", "") else f"{who} ({c})") + ", CC BY 4.0"

    def brief(self) -> dict:
        return {"key": self.key, "source": self.source, "title": self.title, "about": self.description[:300],
                "seconds": self.duration_s, "credit": self.credit[:200]}


def _text(fragment: str) -> str:
    t = re.sub(r"<br\s*/?>", "; ", fragment)
    t = re.sub(r"<[^>]+>", " ", t)
    t = re.sub(r"\s+", " ", html.unescape(t))
    t = re.sub(r"\(\s+", "(", re.sub(r"\s+\)", ")", t))
    return re.sub(r"(\w)\(", r"\1 (", t).strip(" ;")


def _meta(page: str, prop: str) -> str:
    m = re.search(rf'<meta[^>]+(?:property|name)="{re.escape(prop)}"[^>]+content="([^"]*)"', page)
    return html.unescape(m.group(1)).strip() if m else ""


# ---------------------------------------------------------------- NASA SVS
def svs_search(query: str, limit: int = 4) -> list[str]:
    """Page URLs of SVS visualisations matching the words."""
    res = http.get_json(SVS_SEARCH.format(q=urllib.parse.quote(query))) or []
    urls = [r.get("url", "") for r in res if isinstance(r, dict)]
    return [u for u in urls if "/svs/" in u][:limit]


def _res(name: str) -> tuple[int, int]:
    m = re.search(r"(\d{3,4})p(\d{2})?", name)
    if m:
        return int(m.group(1)), int(m.group(2) or 30)
    m = re.search(r"(\d{3,4})x(\d{3,4})", name)
    if m:
        return int(m.group(2)), 30
    return (2160, 30) if re.search(r"4k|uhd", name, re.I) else (720, 30)   # unnamed: assume HD, rank last


def svs_files(page: str) -> list[str]:
    """The page's video files, best first: one animation, 4K before HD, 30 fps before 60, unlabelled only."""
    urls = sorted(set(re.findall(r'https://assets\.science\.nasa\.gov/content/dam/science/cds/svs/[^"\'\s<>]+?\.mp4',
                                 page)))
    good = [u for u in urls if not BAD_VARIANT.search(u.rsplit("/", 1)[-1])]
    good = [u for u in good if _res(u.rsplit("/", 1)[-1])[0] <= 2160]
    if not good:
        return []

    def base(u: str) -> str:
        return re.sub(r"[_\-.]?(\d{3,4}p\d{0,2}|\d{3,4}x\d{3,4}|4k|uhd)", "", u.rsplit("/", 1)[-1], flags=re.I)

    groups: dict[str, list[str]] = {}
    for u in good:
        groups.setdefault(base(u), []).append(u)

    def rank(u: str) -> tuple:
        h, fps = _res(u.rsplit("/", 1)[-1])
        return (-h, abs(fps - 30))

    # the page's main animation first (its sharpest), then its other versions as smaller fallbacks
    order = sorted(groups.values(), key=lambda g: (-max(_res(u.rsplit("/", 1)[-1])[0] for u in g), len(g)))
    return [u for g in order for u in sorted(g, key=rank)]


def svs_parse(url: str, page: str) -> Clip:
    m = re.search(r'data-legacy-id="(\d+)"', page) or re.search(r"visualization ID\s*(?:<[^>]+>)?\s*#(\d+)", page)
    sid = m.group(1) if m else re.sub(r"\W+", "", url.rstrip("/").rsplit("/", 1)[-1])[:30]
    title = _meta(page, "og:title").replace(" - NASA Science", "") or sid
    h = re.search(r'<h2[^>]*id="section_credits"[^>]*>', page)
    i, j = (h.end() if h else -1), page.find("This page was originally published")
    credits = _text(page[i:j]) if 0 <= i < j else ""
    credits = re.sub(r"^Credits\s*", "", credits)
    caps = [c for c in re.findall(r'"caption":"([^"]{10,300})"', page) if c != "NASA Science"]
    desc = _meta(page, "description")
    desc = (caps[0] if caps else "") + (" " + desc if desc and desc != "NASA Science"
                                        and "credits" not in desc.lower() else "")
    c = Clip(key=f"svs{sid}", source="svs", page=url, title=title, description=desc.strip(),
             credit=credits[:400], thumb=_meta(page, "og:image"), files=svs_files(page))
    if NOT_FREE.search(credits):
        c.problem = "credits name a copyright holder"
    elif not c.files:
        c.problem = "no HD video file"
    return c


# ---------------------------------------------------------------- ESA/Hubble and ESA/Webb
def esa_search(source: str, query: str, limit: int = 3) -> list[str]:
    page = http.get_text(f"{ESA[source]}/videos/?search={urllib.parse.quote(query)}") or ""
    ids = []
    for vid in re.findall(r'href="/videos/([a-z0-9_\-]+)/"><span class="title">', page):
        if vid not in ids:
            ids.append(vid)
    return [f"{ESA[source]}/videos/{v}/" for v in ids[:limit]]


def _seconds(s: str) -> float | None:
    m = re.search(r"Duration:\s*([^<]{1,40})", s)
    if not m:
        return None
    t = m.group(1)
    mins = re.search(r"(\d+)\s*m", t)
    secs = re.search(r"(\d+)\s*s", t)
    if not (mins or secs):
        return None
    return (int(mins.group(1)) * 60 if mins else 0) + (int(secs.group(1)) if secs else 0)


def esa_parse(source: str, url: str, page: str) -> Clip:
    vid = url.rstrip("/").rsplit("/", 1)[-1]
    h1 = re.search(r"<h1[^>]*>(.*?)</h1>", page, re.S)
    title = _text(h1.group(1)) if h1 else vid
    cr = re.search(r'<div class="credit">(.*?)</div>', page, re.S)
    credit = _text(cr.group(1)) if cr else ""
    # drop the music line: we never use the clip's sound, and the music is not CC BY
    credit = "; ".join(p for p in credit.split("; ") if not p.lower().startswith("music"))
    desc = ""
    if h1:
        para = re.search(r"<p>(.*?)</p>", page[h1.end():], re.S)
        desc = _text(para.group(1)) if para else ""
    cdn = ESA_CDN[source]
    files = [f"{cdn}/archives/videos/{fmt}/{vid}.{ext}"
             for fmt, ext in (("ultra_hd", "mp4"), ("hd_1080p25_screen", "mp4"), ("hd_and_apple", "m4v"))
             if f"/archives/videos/{fmt}/{vid}.{ext}" in page]
    c = Clip(key=f"{source}_{vid}", source=source, page=url, title=title, description=desc[:400],
             credit=credit[:400], thumb=f"{cdn}/archives/videos/videoframe/{vid}.jpg", files=files,
             duration_s=_seconds(_text(page)))
    if NOT_FREE.search(credit):
        c.problem = "credits name a copyright holder"
    elif NOT_BROLL.search(vid + " " + title):
        c.problem = "a presented episode, not footage"
    elif not files:
        c.problem = "no HD video file"
    elif c.duration_s is not None and c.duration_s < 4:
        c.problem = "shorter than 4 seconds"
    return c


# ---------------------------------------------------------------- search and fetch
def search(query: str) -> list[str]:
    """Candidate page URLs for one query, NASA first, then ESA/Hubble, then ESA/Webb."""
    urls: list[str] = []
    for fn in (lambda: svs_search(query), lambda: esa_search("esahubble", query),
               lambda: esa_search("esawebb", query)):
        try:
            urls += fn()
        except http.HttpError:
            continue   # one site being down must not stop the others
    return urls


def fetch(url: str) -> Clip | None:
    page = http.get_text(url)
    if not page:
        return None
    host = urllib.parse.urlsplit(url).hostname or ""
    if host.endswith("science.nasa.gov") or host.endswith("svs.gsfc.nasa.gov"):
        return svs_parse(url, page)
    for src, base in ESA.items():
        if host == urllib.parse.urlsplit(base).hostname:
            return esa_parse(src, url, page)
    return None


def _size(url: str) -> int | None:
    """The file's size in bytes: HEAD (twice), then a one-byte ranged GET. None if the server will not say."""
    for method, extra in (("HEAD", {}), ("HEAD", {}), ("GET", {"Range": "bytes=0-0"})):
        req = urllib.request.Request(url, method=method, headers={"User-Agent": http.UA, **extra})
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                total = (r.headers.get("Content-Range") or "").rpartition("/")[2]
                n = total if r.status == 206 else r.headers.get("Content-Length")
                if n and n.isdigit():
                    return int(n)
        except Exception:  # noqa: BLE001 - try the next way; unknown size is allowed and checked while downloading
            continue
    return None


def fits(clip: Clip) -> Clip:
    """Keep only files we can download (size unknown is allowed); a clip with none left is marked unusable."""
    if clip.problem:
        return clip
    ok = [u for u in clip.files if (n := _size(u)) is None or n <= MAX_BYTES]
    if not ok:
        clip.problem = "every file is too large"
    clip.files = ok
    return clip


def footage_dir(media: Path) -> Path:
    """`media` is Settings.media: data/ by default, or YTP_MEDIA_DIR (outside OneDrive)."""
    return media / "footage"


def probe_seconds(path: Path) -> float | None:
    from .audio import ffmpeg
    r = subprocess.run([ffmpeg(), "-nostdin", "-hide_banner", "-i", str(path)], capture_output=True, text=True,
                       stdin=subprocess.DEVNULL, timeout=60)
    m = re.search(r"Duration:\s*(\d+):(\d+):([\d.]+)", r.stderr)
    return int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3)) if m else None


def download(media: Path, clip: Clip) -> Path:
    """Download the clip once (largest file under MAX_BYTES), and record its licence in data/footage/licences.json."""
    d = footage_dir(media)
    d.mkdir(parents=True, exist_ok=True)
    out = d / f"{clip.key}.mp4"
    if not out.exists():
        problems = []
        for u in clip.files:                      # best first; a file too big or too slow falls back to the next
            if (urllib.parse.urlsplit(u).hostname or "") not in FILE_HOSTS or not http.is_public_http_url(u):
                problems.append("not a NASA/ESA file address")
                continue
            n = _size(u)
            if n is not None and n > MAX_BYTES:
                problems.append(f"{n >> 20} MB is too large")
                continue
            for attempt in range(2):
                try:
                    _get_file(u, out)
                    clip.files = [u]
                    break
                except http.HttpError as e:
                    problems.append(str(e))
                    break
                except OSError as e:          # timeouts and dropped connections: one retry
                    problems.append(f"{type(e).__name__}: {e}")
            if out.exists():
                break
        if not out.exists():
            raise http.HttpError(None, clip.files[0] if clip.files else clip.page,
                                 "; ".join(dict.fromkeys(problems)) or "no file")
    clip.duration_s = probe_seconds(out) or clip.duration_s
    record(media, clip, out)
    return out


def _get_file(url: str, out: Path) -> None:
    tmp = out.with_suffix(".part")
    req = urllib.request.Request(url, headers={"User-Agent": http.UA})
    try:
        with urllib.request.urlopen(req, timeout=120) as r, open(tmp, "wb") as f:
            got = 0
            while chunk := r.read(1 << 20):
                got += len(chunk)
                if got > MAX_BYTES:
                    raise http.HttpError(None, url, "file too large")
                f.write(chunk)
        tmp.replace(out)
    finally:
        tmp.unlink(missing_ok=True)


def record(media: Path, clip: Clip, path: Path) -> None:
    p = footage_dir(media) / "licences.json"
    try:
        led = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        led = {}
    led[path.name] = {"source": clip.source, "page": clip.page, "title": clip.title, "credit": clip.credit,
                      "credit_line": clip.credit_line(), "licence": clip.licence,
                      "licence_url": LICENCE[clip.source][1], "file_url": clip.files[0] if clip.files else "",
                      "seconds": clip.duration_s, "rules": "drop the clip's audio; no agency logos; "
                      "do not imply NASA or ESA endorse the channel"}
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(led, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(p)


def as_dict(c: Clip) -> dict:
    return asdict(c)
