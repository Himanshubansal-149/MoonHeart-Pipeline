"""Free space footage with a licence we can use on a monetised channel, and a record of every clip's credit.

Sources (all checked by hand on 2026-12-23):
- NASA's Scientific Visualization Studio (svs.gsfc.nasa.gov, now served from science.nasa.gov/svs/...).
  NASA media guidelines: free to use, credit NASA, no NASA logo, no implied endorsement. Any page whose
  credits name a copyright holder is skipped.
- ESA/Hubble (esahubble.org) and ESA/Webb (esawebb.org): videos are CC BY 4.0, commercial use allowed with
  a clear credit; their logos and their MUSIC are not covered, so we always drop the clip's audio.
- NASA Image and Video Library (images.nasa.gov): NASA photos and videos, not copyrighted in the US; same NASA
  media guidelines. Items whose text names another copyright holder, and news shows or briefings, are skipped.
- Wikimedia Commons: only files marked public domain, CC0 or CC BY (no ShareAlike, NonCommercial or
  NoDerivatives licence, and no restrictions such as personality or trademark rights). The author is credited.
- NOT esa.int: its videos forbid commercial use without permission.

The library on disk (Settings.media/footage, outside OneDrive), laid out so agents can find things easily:
  footage/README.md          what is where
  footage/index.json         every clip: key, kind, source, title, about, keywords, seconds, size, file, thumb,
                             licence, credit line, page (search this first: those clips need no download)
  footage/licences.json      the licence ledger, keyed by file name
  footage/thumbs/<key>.jpg   one picture of every clip
  footage/<source>/videos/   video clips            sources: nasa-svs, esa-hubble, esa-webb, nasa-library, wikimedia
  footage/<source>/images/   still photos (<key>.jpg) and their 20 s video version (<key>.mp4) for the Editor

Pages are untrusted data: we only read titles, credits, durations and file links from them.
"""
from __future__ import annotations

import html
import json
import re
import subprocess
import time
import urllib.error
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
    "nasa": ("NASA Image and Video Library: not copyrighted in the US; NASA media usage guidelines (credit NASA, "
             "no NASA logo, no implied endorsement)", "https://www.nasa.gov/nasa-brand-center/images-and-media/"),
    "wikimedia": ("see the file's own licence", "https://commons.wikimedia.org/wiki/Commons:Licensing"),
}
FOLDERS = {"svs": "nasa-svs", "esahubble": "esa-hubble", "esawebb": "esa-webb", "nasa": "nasa-library",
           "wikimedia": "wikimedia"}
STILL_SECONDS = 20.0     # a photo becomes a 20 s clip; the Editor's moves (push in, drift) bring it to life
NASA_SEARCH = "https://images-api.nasa.gov/search?q={q}&media_type=video,image&page_size=30"
NASA_ITEM = "https://images-api.nasa.gov/search?nasa_id={id}"
NASA_ASSET = "https://images-api.nasa.gov/asset/{id}"
COMMONS_API = "https://commons.wikimedia.org/w/api.php?"
# NASA library items that are shows, talks or news, not footage
NASA_NOT_BROLL = re.compile(r"this week @ ?nasa|tw@n|briefing|news conference|\bpress\b|interview|talks? |webinar|"
                            r"panel|lecture|podcast|live coverage|launch coverage|town hall|q&a|update:|"
                            r"what'?s up|teaser|trailer|episode|ceremony|awards?|\blogos?\b|\bseal\b|insignia|emblem|mission patch|"
                            r"\bpatch\b|meatball|worm logo", re.I)
# Commons licences we may use on a monetised channel: public domain, CC0, CC BY (any version)
FREE_LICENCE = re.compile(r"^(pd|pd-.*|cc0|cc-zero|cc-by-\d(\.\d)?(-\w+)?)$", re.I)
NOT_FREE_LICENCE = re.compile(r"-sa|-nc|-nd", re.I)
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
FILE_HOSTS = {"assets.science.nasa.gov", "svs.gsfc.nasa.gov", "cdn.esahubble.org", "cdn.esawebb.org",
              "images-assets.nasa.gov", "upload.wikimedia.org", "thumb.wikimedia.org"}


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
    kind: str = "video"      # video | image (a photo: becomes a still clip)
    keywords: list[str] = field(default_factory=list)
    licence_name: str = ""   # per-file licence (Wikimedia); else the source's
    licence_link: str = ""

    @property
    def licence(self) -> str:
        return self.licence_name or LICENCE[self.source][0]

    @property
    def licence_url(self) -> str:
        return self.licence_link or LICENCE[self.source][1]

    def credit_line(self) -> str:
        if self.source == "nasa":
            c = self.credit.strip() or "NASA"
            return c if "nasa" in c.lower() else f"{c} (NASA)"
        if self.source == "wikimedia":
            who = self.credit.strip() or "unknown author"
            return f"{who[:120]}, {self.licence_name or 'public domain'}, via Wikimedia Commons"
        if self.source == "svs":
            return "NASA's Goddard Space Flight Center Scientific Visualization Studio"
        who = "ESA/Hubble" if self.source == "esahubble" else "ESA/Webb"
        c = self.credit
        if not c or len(c) > 160:
            return f"{who}, CC BY 4.0"
        return (c if who.lower() in c.lower().replace(" ", "") else f"{who} ({c})") + ", CC BY 4.0"

    def brief(self) -> dict:
        return {"key": self.key, "source": self.source, "kind": self.kind, "title": self.title,
                "about": self.description[:300], "seconds": self.duration_s, "credit": self.credit[:200]}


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


# ---------------------------------------------------------------- NASA Image and Video Library
NASA_DETAILS = "https://images.nasa.gov/details/"


def nasa_search(query: str, limit: int = 4) -> list[str]:
    """Details-page URLs of NASA library videos and photos matching the words (news shows and talks skipped)."""
    res = http.get_json(NASA_SEARCH.format(q=urllib.parse.quote(query))) or {}
    out = []
    for it in (res.get("collection") or {}).get("items", []):
        d = (it.get("data") or [{}])[0]
        if NASA_NOT_BROLL.search(f"{d.get('title', '')} {' '.join(map(str, d.get('keywords') or []))}"):
            continue
        if d.get("nasa_id"):
            out.append(NASA_DETAILS + urllib.parse.quote(d["nasa_id"]))
        if len(out) >= limit:
            break
    return out


def _https(u: str) -> str:
    return "https://" + u[len("http://"):] if u.startswith("http://") else u


def nasa_fetch(url: str) -> Clip | None:
    nid = urllib.parse.unquote(url[len(NASA_DETAILS):])
    res = http.get_json(NASA_ITEM.format(id=urllib.parse.quote(nid))) or {}
    items = (res.get("collection") or {}).get("items", [])
    if not items:
        return None
    d, links = items[0]["data"][0], items[0].get("links") or []
    kind = "video" if d.get("media_type") == "video" else "image"
    if d.get("media_type") not in ("video", "image"):
        return None
    files = [_https(x["href"]) for x in ((http.get_json(NASA_ASSET.format(id=urllib.parse.quote(nid))) or {})
                                         .get("collection") or {}).get("items", [])]
    if kind == "video":
        order = ["~orig.mp4", "~large.mp4", "~medium.mp4"]
    else:
        order = ["~large.jpg", "~orig.jpg", "~medium.jpg", "~large.png", "~orig.png"]
    best = [f for o in order for f in files if urllib.parse.unquote(f).endswith(o)]
    thumb = next((_https(lk["href"]) for lk in links if lk.get("render") == "image" or lk.get("rel") == "preview"), "")
    credit = (d.get("secondary_creator") or d.get("photographer") or "").strip()
    key = "nasa_" + re.sub(r"[^a-z0-9]+", "-", nid.lower()).strip("-")[:60]
    c = Clip(key=key, source="nasa", page=url, title=_text(d.get("title", nid)),
             description=_text(d.get("description", ""))[:1500], credit=credit, thumb=thumb, files=best,
             kind=kind, keywords=[str(k) for k in (d.get("keywords") or [])][:15])
    text = f"{d.get('description', '')} {credit} {d.get('photographer', '')}"
    if NOT_FREE.search(text) or re.search(r"courtesy of (?!nasa)", text, re.I):
        c.problem = "credits name a copyright holder"
    elif NASA_NOT_BROLL.search(f"{c.title} {' '.join(c.keywords)}"):
        c.problem = "a show, talk or news item, not footage"
    elif not best:
        c.problem = "no usable file"
    return c


# ---------------------------------------------------------------- Wikimedia Commons
COMMONS_FILE = "https://commons.wikimedia.org/wiki/"
_COMMONS_FIELDS = {"prop": "imageinfo", "iiprop": "url|size|mime|extmetadata", "iiurlwidth": "480",
                   "iiextmetadatafilter": "LicenseShortName|License|LicenseUrl|Artist|Credit|Restrictions|"
                                          "ImageDescription|Copyrighted"}
_commons_seen: dict[str, dict] = {}     # search results already carry everything fetch needs


def _commons(params: dict) -> dict:
    """One Commons API call; its search is sometimes 'too busy', so wait and retry (never cache an error)."""
    url = COMMONS_API + urllib.parse.urlencode({"action": "query", "format": "json", **params})
    for wait in (3, 8, 0):
        res = http.get_json(url, ttl_s=0) or {}
        if "error" not in res:
            return res
        if not wait:
            break
        time.sleep(wait)
    return {}


def commons_search(query: str, limit: int = 3) -> list[str]:
    """File-page URLs of free Commons videos and photos matching the words."""
    out = []
    for ft in ("video", "bitmap"):
        res = _commons({"generator": "search", "gsrsearch": f"{query} filetype:{ft}", "gsrnamespace": "6",
                        "gsrlimit": "12", **_COMMONS_FIELDS})
        pages = sorted((res.get("query") or {}).get("pages", {}).values(), key=lambda p: p.get("index", 0))
        n = 0
        for pg in pages:
            u = COMMONS_FILE + urllib.parse.quote(pg["title"].replace(" ", "_"))
            _commons_seen[u] = pg
            if not commons_parse(u, pg).problem:
                out.append(u)
                n += 1
            if n >= limit:
                break
    return out


def commons_fetch(url: str) -> Clip | None:
    pg = _commons_seen.get(url)
    if pg is None:
        title = urllib.parse.unquote(url[len(COMMONS_FILE):]).replace("_", " ")
        res = _commons({"titles": title, **_COMMONS_FIELDS})
        pg = next(iter((res.get("query") or {}).get("pages", {}).values()), None)
    return commons_parse(url, pg) if pg and pg.get("imageinfo") else None


def commons_parse(url: str, pg: dict) -> Clip:
    ii = pg["imageinfo"][0]
    em = {k: _text(str(v.get("value", ""))) for k, v in (ii.get("extmetadata") or {}).items()}
    mime, w, h = ii.get("mime", ""), int(ii.get("width") or 0), int(ii.get("height") or 0)
    kind = "video" if mime.startswith("video/") or mime in ("application/ogg",) else "image"
    lic, short = em.get("License", "").strip(), em.get("LicenseShortName", "").strip()
    orig = ii.get("url", "").split("?", 1)[0]
    if kind == "image":       # the original when it is a sensible size, else Wikimedia's standard 1920 px copy
        thumb480 = ii.get("thumburl", "")
        small = thumb480.replace("/480px-", "/1920px-") if w > 1920 and "/480px-" in thumb480 else ""
        files = [orig, small] if ii.get("size", 0) <= 40_000_000 else [small, orig]
    else:                     # Wikimedia's ready-made 1080p / 720p copies, then the original
        m = re.match(r"(https://upload\.wikimedia\.org/wikipedia/commons/)(\w/\w\w/)([^/]+)$", orig)
        tc = [f"{m.group(1)}transcoded/{m.group(2)}{m.group(3)}/{m.group(3)}.{r}p.vp9.webm"
              for r in (1080, 720) if h >= r] if m else []
        files = tc + [orig]
    files = [f.split("?", 1)[0] for f in files]           # drop Commons' tracking parameters
    c = Clip(key=f"wm_{pg.get('pageid', 0)}", source="wikimedia", page=url,
             title=pg.get("title", "").removeprefix("File:").rsplit(".", 1)[0].replace("_", " "),
             description=em.get("ImageDescription", "")[:1500],
             credit=re.sub(r"[;,.]?\s*music\s*:.*$", "", em.get("Artist", ""), flags=re.I | re.S).strip(" ;,.")[:200],
             thumb=ii.get("thumburl", ""), files=[f for f in files if f], kind=kind,
             licence_name=short or lic, licence_link=em.get("LicenseUrl", ""), duration_s=ii.get("duration"))
    if not FREE_LICENCE.match(lic) or NOT_FREE_LICENCE.search(lic):
        c.problem = f"licence {short or lic or 'unknown'} is not free for a monetised video"
    elif em.get("Restrictions"):
        c.problem = f"restricted: {em['Restrictions'][:80]}"
    elif kind == "image" and not mime.startswith(("image/jpeg", "image/png", "image/tiff", "image/webp")):
        c.problem = "not a photo (drawing or vector)"
    elif kind == "image" and min(w, h) < 1000:
        c.problem = "picture too small"
    elif kind == "video" and h < 720:
        c.problem = "video smaller than 720p"
    return c


# ---------------------------------------------------------------- search and fetch
def search(query: str) -> list[str]:
    """Candidate page URLs for one query: NASA SVS, NASA library, ESA/Hubble, ESA/Webb, then Wikimedia Commons."""
    urls: list[str] = []
    for fn in (lambda: svs_search(query), lambda: nasa_search(query), lambda: esa_search("esahubble", query),
               lambda: esa_search("esawebb", query), lambda: commons_search(query)):
        try:
            urls += fn()
        except (http.HttpError, KeyError, ValueError, TypeError):
            continue   # one site being down (or answering oddly) must not stop the others
    return urls


def fetch(url: str) -> Clip | None:
    if url.startswith(NASA_DETAILS):
        return nasa_fetch(url)
    if url.startswith(COMMONS_FILE):
        return commons_fetch(url)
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


def clip_folder(media: Path, clip: Clip) -> Path:
    return footage_dir(media) / FOLDERS.get(clip.source, clip.source) / ("images" if clip.kind == "image" else "videos")


def probe_seconds(path: Path) -> float | None:
    from .audio import ffmpeg
    r = subprocess.run([ffmpeg(), "-nostdin", "-hide_banner", "-i", str(path)], capture_output=True, text=True,
                       stdin=subprocess.DEVNULL, timeout=60)
    m = re.search(r"Duration:\s*(\d+):(\d+):([\d.]+)", r.stderr)
    return int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3)) if m else None


def download(media: Path, clip: Clip) -> Path:
    """Download the clip once into its source's folder and record its licence. A photo is saved as <key>.jpg and
    turned into a 20 s video (<key>.mp4) the Editor can move over. Returns the video file."""
    d = clip_folder(media, clip)
    d.mkdir(parents=True, exist_ok=True)
    out = d / f"{clip.key}.mp4"
    flat = footage_dir(media) / f"{clip.key}.mp4"          # from before the library had folders
    if not out.exists() and flat.exists():
        flat.replace(out)
    still = None
    if not out.exists():
        problems = []
        for u in clip.files:                      # best first; a file too big or too slow falls back to the next
            if (urllib.parse.urlsplit(u).hostname or "") not in FILE_HOSTS or not http.is_public_http_url(u):
                problems.append("not a file address we trust")
                continue
            n = _size(u)
            if n is not None and n > MAX_BYTES:
                problems.append(f"{n >> 20} MB is too large")
                continue
            ext = Path(urllib.parse.unquote(urllib.parse.urlsplit(u).path)).suffix.lower() or ".bin"
            target = d / f"{clip.key}{ext}" if clip.kind == "image" or ext != ".mp4" else out
            for attempt in range(2):
                try:
                    _get_file(u, target)
                    clip.files = [u]
                    break
                except http.HttpError as e:
                    problems.append(str(e))
                    break
                except OSError as e:          # timeouts and dropped connections: one retry
                    problems.append(f"{type(e).__name__}: {e}")
            if target.exists():
                try:
                    if clip.kind == "image":
                        still = target
                        still_to_clip(target, out)
                    elif target != out:
                        to_mp4(target, out)
                        target.unlink(missing_ok=True)
                except RuntimeError as e:
                    problems.append(str(e))
                    continue
                break
        if not out.exists():
            raise http.HttpError(None, clip.files[0] if clip.files else clip.page,
                                 "; ".join(dict.fromkeys(problems)) or "no file")
    if clip.kind == "image" and still is None:
        still = next((p for p in d.glob(f"{clip.key}.*") if p.suffix != ".mp4"), None)
    clip.duration_s = probe_seconds(out) or clip.duration_s
    record(media, clip, out, still)
    return out


def _ffmpeg(args: list[str]) -> None:
    from .audio import ffmpeg
    r = subprocess.run([ffmpeg(), "-v", "error", "-y", "-nostdin", *args], capture_output=True, text=True,
                       stdin=subprocess.DEVNULL, timeout=600)
    if r.returncode:
        raise RuntimeError(f"ffmpeg failed: {r.stderr.strip()[-300:]}")


def still_to_clip(still: Path, out: Path, seconds: float = STILL_SECONDS) -> Path:
    """A photo as a silent video: at most 3840 px on its long side, even sizes, 30 fps."""
    _ffmpeg(["-loop", "1", "-i", str(still), "-t", f"{seconds}", "-vf",
             "scale='min(3840,iw)':'min(3840,ih)':force_original_aspect_ratio=decrease,"
             "scale=trunc(iw/2)*2:trunc(ih/2)*2,format=yuv420p", "-r", "30", "-c:v", "libx264",
             "-tune", "stillimage", "-crf", "18", "-an", str(out)])
    return out


def to_mp4(src: Path, out: Path) -> Path:
    """A Commons .webm/.ogv video as H.264 mp4 without sound (we never use a clip's audio)."""
    _ffmpeg(["-i", str(src), "-vf", "scale=trunc(iw/2)*2:trunc(ih/2)*2,format=yuv420p", "-c:v", "libx264",
             "-crf", "18", "-an", str(out)])
    return out


def _get_file(url: str, out: Path, waits: tuple[float, ...] = (2, 6, 15)) -> None:
    """Download to a .part file, then rename. 'Too many requests' (429/503): wait as asked (max 30 s), retry."""
    tmp = out.with_suffix(".part")
    req = urllib.request.Request(url, headers={"User-Agent": http.UA})
    try:
        for i in range(len(waits) + 1):
            try:
                with urllib.request.urlopen(req, timeout=120) as r, open(tmp, "wb") as f:
                    got = 0
                    while chunk := r.read(1 << 20):
                        got += len(chunk)
                        if got > MAX_BYTES:
                            raise http.HttpError(None, url, "file too large")
                        f.write(chunk)
                break
            except urllib.error.HTTPError as e:
                if e.code not in (429, 503) or i == len(waits):
                    raise
                ra = (e.headers or {}).get("Retry-After", "")
                time.sleep(min(30.0, float(ra) if ra.replace(".", "", 1).isdigit() else 0) + waits[i])
        tmp.replace(out)
    finally:
        tmp.unlink(missing_ok=True)


def _write_json(p: Path, data) -> None:
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    for wait in (0.1, 0.5, 1.0, 0):
        try:
            tmp.replace(p)
            return
        except PermissionError:
            if not wait:
                raise
            time.sleep(wait)


def _thumb_of(video: Path, out: Path, seconds: float | None) -> str:
    if not out.exists():
        try:
            out.parent.mkdir(parents=True, exist_ok=True)
            _ffmpeg(["-ss", f"{(seconds or 2) / 2:.2f}", "-i", str(video), "-frames:v", "1", "-vf",
                     "scale=480:-2", str(out)])
        except (RuntimeError, OSError, subprocess.SubprocessError):
            return ""
    return out.name


def record(media: Path, clip: Clip, path: Path, still: Path | None = None) -> None:
    """The licence ledger (keyed by file name) and the library index (what each clip shows, where it is)."""
    root = footage_dir(media)
    rel = path.relative_to(root).as_posix() if path.is_relative_to(root) else path.name
    p = root / "licences.json"
    try:
        led = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        led = {}
    led[path.name] = {"source": clip.source, "kind": clip.kind, "path": rel, "page": clip.page, "title": clip.title,
                      "credit": clip.credit, "credit_line": clip.credit_line(), "licence": clip.licence,
                      "licence_url": clip.licence_url, "file_url": clip.files[0] if clip.files else "",
                      "seconds": clip.duration_s, "rules": "drop the clip's audio; no agency logos; "
                      "do not imply NASA, ESA or the author endorse the channel"}
    _write_json(p, led)
    thumb = _thumb_of(path, root / "thumbs" / f"{clip.key}.jpg", clip.duration_s)
    ip = root / "index.json"
    try:
        idx = json.loads(ip.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        idx = {}
    idx[clip.key] = {"key": clip.key, "kind": clip.kind, "source": clip.source,
                     "folder": FOLDERS.get(clip.source, clip.source), "title": clip.title,
                     "about": clip.description[:400], "keywords": clip.keywords, "seconds": clip.duration_s,
                     "file": rel, "still": still.relative_to(root).as_posix() if still and still.is_relative_to(root)
                     else None, "thumb": f"thumbs/{thumb}" if thumb else None, "licence": clip.licence,
                     "licence_url": clip.licence_url, "credit": clip.credit,
                     "credit_line": clip.credit_line(), "page": clip.page}
    _write_json(ip, idx)
    readme = root / "README.md"
    if not readme.exists():
        readme.write_text(README, encoding="utf-8")


def library(media: Path, words: str = "", kind: str | None = None) -> list[dict]:
    """Clips already in the library (no download needed), best match to the words first."""
    try:
        idx = json.loads((footage_dir(media) / "index.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    want = set(re.findall(r"[a-z0-9]+", words.lower())) - {"the", "a", "of", "and", "in", "on", "to"}
    out = []
    for e in idx.values():
        if kind and e.get("kind") != kind or not (footage_dir(media) / e["file"]).exists():
            continue
        text = " ".join([e.get("title", ""), e.get("about", ""), " ".join(e.get("keywords") or [])]).lower()
        score = sum(1 for w in want if w in text)
        if score or not want:
            out.append((score, e))
    return [e for _, e in sorted(out, key=lambda x: -x[0])]


def clip_from_index(e: dict) -> Clip:
    own = e["source"] == "wikimedia"          # Commons files carry their own licence
    return Clip(key=e["key"], source=e["source"], page=e.get("page", ""), title=e.get("title", e["key"]),
                description=e.get("about", ""), credit=e.get("credit", ""), duration_s=e.get("seconds"),
                kind=e.get("kind", "video"), keywords=e.get("keywords") or [],
                licence_name=e.get("licence", "") if own else "", licence_link=e.get("licence_url", "") if own else "")


README = """# MoonHeart footage library

Every clip here is free to use on a monetised channel; its licence and credit are recorded.

- `index.json`: every clip with what it shows (title, about, keywords), kind (video or image), length,
  file path, thumbnail, licence and the credit line for the description. Search this first: these clips
  need no download.
- `licences.json`: the licence ledger, one entry per video file name.
- `thumbs/<key>.jpg`: one picture of each clip.
- `<source>/videos/`: video clips. `<source>/images/`: photos (`<key>.jpg`) and their 20 s video
  version (`<key>.mp4`), which the Editor uses.
- Sources: `nasa-svs` (NASA Scientific Visualization Studio), `nasa-library` (NASA Image and Video
  Library), `esa-hubble`, `esa-webb` (CC BY 4.0, audio never used), `wikimedia` (public domain, CC0 or
  CC BY only).

Rules for every clip: drop its sound, show no agency logos, never suggest NASA, ESA or the author
endorse the channel, and put the credit line in the video description.
"""


def migrate(media: Path, root: Path) -> list[str]:
    """Move clips from the old flat folder into <source>/videos/, and point the Shorts' footage.json at them."""
    fd = footage_dir(media)
    try:
        led = json.loads((fd / "licences.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    moved, where = [], {}
    for name, x in led.items():
        src = x.get("source", "svs")
        old = fd / name
        clip = clip_from_index({"key": Path(name).stem, "source": src, "title": x.get("title", ""),
                                "seconds": x.get("seconds"), "page": x.get("page", ""),
                                "kind": x.get("kind", "video")})
        clip.credit = x.get("credit", "")
        new = clip_folder(media, clip) / name
        if old.exists() and not new.exists():
            new.parent.mkdir(parents=True, exist_ok=True)
            old.replace(new)
            moved.append(f"{name} -> {new.relative_to(fd).as_posix()}")
        if new.exists():
            where[old.as_posix()] = new.as_posix()
            clip.files = [x.get("file_url", "")] if x.get("file_url") else []
            record(media, clip, new)
    for f in (root / "data" / "production").glob("*/footage.json"):
        data = json.loads(f.read_text(encoding="utf-8"))
        changed = False
        for s in data.get("scenes", []):
            if s.get("file") in where:
                s["file"], changed = where[s["file"]], True
        if changed:
            _write_json(f, data)
    for part in fd.glob("*.part"):
        part.unlink(missing_ok=True)
    return moved


def as_dict(c: Clip) -> dict:
    return asdict(c)
