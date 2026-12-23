"""Small, safe HTTP layer for free data sources.

- Generic User-Agent (no personal details).
- Disk cache (24 h) so reruns and resumes cost nothing; API keys are stripped from cache keys.
- URLs that come from model output are checked so they cannot point at local/private addresses.
"""
from __future__ import annotations

import hashlib
import ipaddress
import json
import socket
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

UA = "MoonheartResearch/0.2 (local research pipeline; python-urllib)"
SECRET_PARAMS = {"key", "api_key", "access_token"}
CACHE_DIR: Path | None = None   # set by the research agent to data/cache
MIN_INTERVAL_S = 1.0             # polite pacing per host (Wikimedia rate-limits bursts)
_last_call: dict[str, float] = {}
_lock = threading.Lock()


def _pace(url: str) -> None:
    host = urllib.parse.urlsplit(url).hostname or ""
    with _lock:
        wait = _last_call.get(host, 0) + MIN_INTERVAL_S - time.time()
        if wait > 0:
            time.sleep(wait)
        _last_call[host] = time.time()


class HttpError(Exception):
    def __init__(self, status: int | None, url: str, msg: str = ""):
        super().__init__(f"HTTP {status} for {redact(url)} {msg}".strip())
        self.status = status


def redact(url: str) -> str:
    p = urllib.parse.urlsplit(url)
    q = [(k, "REDACTED" if k.lower() in SECRET_PARAMS else v) for k, v in urllib.parse.parse_qsl(p.query)]
    return urllib.parse.urlunsplit(p._replace(query=urllib.parse.urlencode(q)))


def _cache_path(url: str) -> Path | None:
    if CACHE_DIR is None:
        return None
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    return CACHE_DIR / (hashlib.sha256(redact(url).encode()).hexdigest()[:32] + ".json")


def get_json(url: str, ttl_s: int = 86400, timeout: int = 20) -> Any:
    cp = _cache_path(url)
    if cp and cp.exists() and time.time() - cp.stat().st_mtime < ttl_s:
        return json.loads(cp.read_text(encoding="utf-8"))
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
    for attempt in range(4):
        _pace(url)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                data = json.loads(r.read().decode("utf-8"))
            break
        except urllib.error.HTTPError as e:
            if e.code == 404:
                data = None
                break
            if e.code in (429, 500, 502, 503) and attempt < 3:
                retry_after = e.headers.get("Retry-After") if e.headers else None
                delay = float(retry_after) if retry_after and retry_after.isdigit() else 3 * 2 ** attempt
                time.sleep(min(delay, 30))
                continue
            raise HttpError(e.code, url) from None
        except (urllib.error.URLError, TimeoutError, socket.timeout) as e:
            if attempt < 3:
                time.sleep(2)
                continue
            raise HttpError(None, url, str(getattr(e, "reason", e))) from None
    if cp:
        cp.write_text(json.dumps(data), encoding="utf-8")
    return data


def get_text(url: str, ttl_s: int = 86400, timeout: int = 30) -> str | None:
    """A web page as text (cached like get_json); None if it does not exist."""
    cp = _cache_path("text:" + url)
    if cp and cp.exists() and time.time() - cp.stat().st_mtime < ttl_s:
        return json.loads(cp.read_text(encoding="utf-8"))
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    text = None
    for attempt in range(3):
        _pace(url)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                text = r.read().decode("utf-8", "replace")
            break
        except urllib.error.HTTPError as e:
            if e.code in (404, 410):
                break
            if e.code in (429, 500, 502, 503, 520) and attempt < 2:
                time.sleep(3 * 2 ** attempt)
                continue
            raise HttpError(e.code, url) from None
        except (urllib.error.URLError, TimeoutError, socket.timeout) as e:
            if attempt < 2:
                time.sleep(2)
                continue
            raise HttpError(None, url, str(getattr(e, "reason", e))) from None
    if cp:
        cp.write_text(json.dumps(text), encoding="utf-8")
    return text


def is_public_http_url(url: str) -> bool:
    p = urllib.parse.urlsplit(url)
    if p.scheme not in ("http", "https") or not p.hostname:
        return False
    try:
        infos = socket.getaddrinfo(p.hostname, None)
    except socket.gaierror:
        return False
    for info in infos:
        ip = ipaddress.ip_address(info[4][0])
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast:
            return False
    return True


def check_url(url: str, timeout: int = 12) -> str:
    """'ok' (loads), 'blocked' (exists but refuses bots), 'missing' (404/410), 'error' (unreachable/unsafe)."""
    cp = _cache_path("check:" + url)
    if cp and cp.exists() and time.time() - cp.stat().st_mtime < 86400:
        return json.loads(cp.read_text(encoding="utf-8"))
    if not is_public_http_url(url):
        status = "error"
    else:
        req = urllib.request.Request(url, headers={"User-Agent": UA, "Range": "bytes=0-4095"})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                r.read(4096)
            status = "ok"
        except urllib.error.HTTPError as e:
            status = "missing" if e.code in (404, 410) else "blocked" if e.code in (401, 403, 405, 406, 429, 451) \
                else "ok" if e.code == 416 else "error"
        except Exception:
            status = "error"
    if cp:
        cp.write_text(json.dumps(status), encoding="utf-8")
    return status
