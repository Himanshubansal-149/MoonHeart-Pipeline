"""Openly licensed images, licence checked per file before use.

Sources (free, no key):
- NASA Image and Video Library: NASA media is generally not copyrighted. Items that name a non-NASA owner
  (copyright, ©, agency/press photos, "courtesy of") are refused, as are logos/insignia.
- Wikimedia Commons: only Public domain, CC0, CC BY and CC BY-SA files. NC, ND, fair use and unknown
  licences are refused. Attribution is recorded for the video description.
Downloaded bytes are untrusted: size-capped and opened with Pillow before use.
"""
from __future__ import annotations

import html
import io
import re
import urllib.parse
import urllib.request

from PIL import Image

from ..signals import http

MAX_BYTES = 25 * 1024 * 1024
MIN_WIDTH = 1200
NASA_BLOCK = re.compile(r"©|copyright|getty|associated press|\bap photo|reuters|courtesy of|all rights reserved|"
                        r"\blogo\b|insignia|meatball", re.I)
COMMONS_OK = re.compile(r"^(public domain|pd\b.*|cc0.*|cc[- ]by(-sa)?[- ]\d(\.\d)?.*)$", re.I)
COMMONS_BAD = re.compile(r"\bnc\b|\bnd\b|non-?commercial|no ?deriv|fair use|copyrighted", re.I)


def _clean(s: str | None) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s or ""))).strip()


def nasa(query: str, limit: int = 12) -> list[dict]:
    d = http.get_json("https://images-api.nasa.gov/search?" + urllib.parse.urlencode(
        {"q": query, "media_type": "image"}), ttl_s=7 * 86400)
    out = []
    for it in (d or {}).get("collection", {}).get("items", [])[:limit]:
        m = (it.get("data") or [{}])[0]
        text = " ".join(str(m.get(k) or "") for k in ("title", "description", "photographer", "secondary_creator",
                                                       "keywords"))
        if NASA_BLOCK.search(text):
            continue
        nid = m.get("nasa_id")
        if not nid:
            continue
        credit = "NASA" + (f"/{m['center']}" if m.get("center") else "") + \
                 (f"/{_clean(m['photographer'])}" if m.get("photographer") else "")
        out.append({"source": "nasa", "id": nid, "title": _clean(m.get("title"))[:120],
                    "page": f"https://images.nasa.gov/details/{urllib.parse.quote(nid)}",
                    "licence": "NASA media: not copyrighted (public domain in the US)",
                    "licence_url": "https://www.nasa.gov/nasa-brand-center/images-and-media/",
                    "attribution": f"Image: {credit}", "attribution_required": False, "_nasa_id": nid})
    return out


def nasa_url(c: dict) -> str | None:
    d = http.get_json(f"https://images-api.nasa.gov/asset/{urllib.parse.quote(c['_nasa_id'])}", ttl_s=30 * 86400)
    hrefs = [i.get("href", "") for i in (d or {}).get("collection", {}).get("items", [])]
    for tag in ("~large.jpg", "~orig.jpg", "~large.png", "~orig.png", "~medium.jpg"):
        for h in hrefs:
            if h.endswith(tag):
                return h.replace("http://", "https://", 1)
    return None


def commons(query: str, limit: int = 12) -> list[dict]:
    d = http.get_json("https://commons.wikimedia.org/w/api.php?" + urllib.parse.urlencode({
        "action": "query", "generator": "search", "gsrsearch": f"{query} filetype:bitmap", "gsrnamespace": "6",
        "gsrlimit": str(limit), "prop": "imageinfo", "iiprop": "url|extmetadata|size", "iiurlwidth": "1920",
        "format": "json"}), ttl_s=7 * 86400)
    pages = sorted((d or {}).get("query", {}).get("pages", {}).values(), key=lambda p: p.get("index", 99))
    out = []
    for p in pages:
        ii = (p.get("imageinfo") or [{}])[0]
        meta = {k: _clean((v or {}).get("value")) for k, v in (ii.get("extmetadata") or {}).items()}
        lic = meta.get("LicenseShortName", "")
        if not COMMONS_OK.match(lic) or COMMONS_BAD.search(lic) or ii.get("width", 0) < MIN_WIDTH:
            continue
        if meta.get("NonFree", "").lower() == "true":
            continue
        artist = meta.get("Artist") or "unknown author"
        out.append({"source": "commons", "id": p.get("title", ""), "title": p.get("title", "")[5:125],
                    "page": ii.get("descriptionurl", ""), "licence": lic, "licence_url": meta.get("LicenseUrl", ""),
                    "attribution": f"{p.get('title', '')[5:]}: {artist[:120]}, {lic}",
                    "attribution_required": meta.get("AttributionRequired", "").lower() == "true" or "BY" in lic.upper(),
                    "_url": ii.get("thumburl") or ii.get("url")})
    return out


def search(source: str, query: str) -> list[dict]:
    try:
        return nasa(query) if source == "nasa" else commons(query)
    except Exception:
        return []


def download(c: dict) -> Image.Image | None:
    url = nasa_url(c) if c["source"] == "nasa" else c.get("_url")
    if not url or not http.is_public_http_url(url):
        return None
    req = urllib.request.Request(url, headers={"User-Agent": http.UA})
    try:
        with urllib.request.urlopen(req, timeout=40) as r:
            data = r.read(MAX_BYTES + 1)
        if len(data) > MAX_BYTES:
            return None
        img = Image.open(io.BytesIO(data))
        img.load()
        if img.width < MIN_WIDTH * 0.8:
            return None
        c["file_url"] = url
        return img.convert("RGB")
    except Exception:
        return None


def find(source: str, query: str, used: set[str]) -> tuple[Image.Image, dict] | None:
    """First acceptable image not already used in this video; tries the other source if needed."""
    for src in (source, "commons" if source == "nasa" else "nasa"):
        for c in search(src, query)[:8]:
            if c["id"] in used:
                continue
            img = download(c)
            if img is not None:
                used.add(c["id"])
                return img, {k: v for k, v in c.items() if not k.startswith("_")}
    return None
