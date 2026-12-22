"""Local dashboard: `python -m ytp dashboard` -> http://127.0.0.1:8765

Security: listens on 127.0.0.1 only; refuses requests whose Host is not local (blocks DNS
rebinding); actions need a custom header that other websites cannot send without a CORS
preflight, which this server never grants; files are served only from inside jobs/<id>/.
Secrets (.env, secrets/) are never read or served.
"""
from __future__ import annotations

import json
import mimetypes
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

from ..config import Settings, load_settings
from ..db import DB
from . import data

HERE = Path(__file__).resolve().parent
LOCAL_HOSTS = {"127.0.0.1", "localhost"}
ACTION_HEADER = "X-Ytp-Action"


def make_handler(s: Settings):
    sync_lock = threading.Lock()

    class Handler(BaseHTTPRequestHandler):
        server_version = "ytp-dashboard"

        def log_message(self, *args):  # keep the console quiet
            pass

        # ---- helpers
        def _local(self) -> bool:
            host = (self.headers.get("Host") or "").rsplit(":", 1)[0].strip("[]")
            return host in LOCAL_HOSTS

        def _send(self, code: int, body: bytes, ctype: str) -> None:
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Security-Policy",
                             "default-src 'self'; img-src 'self' https://*.ggpht.com https://*.ytimg.com "
                             "https://*.googleusercontent.com data:; style-src 'self' 'unsafe-inline'; "
                             "script-src 'self' 'unsafe-inline'; media-src 'self'")
            self.end_headers()
            self.wfile.write(body)

        def _json(self, obj, code: int = 200) -> None:
            self._send(code, json.dumps(obj, ensure_ascii=False, default=str).encode("utf-8"),
                       "application/json; charset=utf-8")

        def _db(self) -> DB:
            return DB(s.db_path)

        # ---- routes
        def do_GET(self):
            if not self._local():
                return self._send(403, b"forbidden", "text/plain")
            u = urlparse(self.path)
            parts = [unquote(p) for p in u.path.strip("/").split("/") if p]
            try:
                if not parts:
                    return self._send(200, (HERE / "index.html").read_bytes(), "text/html; charset=utf-8")
                if parts[0] != "api":
                    return self._send(404, b"not found", "text/plain")
                db = self._db()
                route = parts[1:] or [""]
                if route == ["overview"]:
                    return self._json(data.overview(s, db))
                if route == ["youtube"]:
                    return self._json(data.youtube(s))
                if route == ["jobs"]:
                    return self._json(data.jobs(db))
                if len(route) == 2 and route[0] == "jobs":
                    d = data.job_detail(s, db, route[1])
                    return self._json(d) if d else self._json({"error": "no such job"}, 404)
                if len(route) == 3 and route[0] == "jobs" and route[2] == "file":
                    rel = (parse_qs(u.query).get("path") or [""])[0]
                    hit = data.job_file(s, route[1], rel)
                    if not hit:
                        return self._json({"error": "no such file"}, 404)
                    p, is_text = hit
                    if is_text:
                        return self._send(200, p.read_bytes(), "text/plain; charset=utf-8")
                    return self._send(200, p.read_bytes(),
                                      mimetypes.guess_type(p.name)[0] or "application/octet-stream")
                if route == ["messages"]:
                    return self._json(data.messages(db))
                if route == ["ideas"]:
                    return self._json(data.ideas(db))
                if route == ["team"]:
                    return self._json(data.team(s, db))
                if route == ["logs"]:
                    return self._json(data.logs(s))
                return self._json({"error": "unknown endpoint"}, 404)
            except Exception as e:  # show errors in the UI rather than dropping the connection
                return self._json({"error": f"{e.__class__.__name__}: {e}"}, 500)

        def do_POST(self):
            if not self._local() or self.headers.get(ACTION_HEADER) != "1":
                return self._send(403, b"forbidden", "text/plain")
            route = urlparse(self.path).path.strip("/")
            try:
                if route == "api/pause":
                    return self._json({"paused": data.set_paused(s, True)})
                if route == "api/resume":
                    return self._json({"paused": data.set_paused(s, False)})
                if route == "api/youtube/sync":
                    from ..youtube.auth import NeedsLogin
                    from ..youtube.sync import sync
                    if not sync_lock.acquire(blocking=False):
                        return self._json({"error": "a sync is already running"}, 409)
                    try:
                        snap = sync(s)
                        return self._json({"ok": True, "synced_at": snap["synced_at"], "errors": snap["errors"]})
                    except NeedsLogin as e:
                        return self._json({"error": f"{e}. Run: python -m ytp youtube login"}, 401)
                    finally:
                        sync_lock.release()
                return self._json({"error": "unknown action"}, 404)
            except Exception as e:
                return self._json({"error": f"{e.__class__.__name__}: {e}"}, 500)

    return Handler


def serve(port: int = 8765, open_browser: bool = True, settings: Settings | None = None) -> None:
    s = settings or load_settings()
    httpd = ThreadingHTTPServer(("127.0.0.1", port), make_handler(s))
    url = f"http://127.0.0.1:{httpd.server_address[1]}/"
    print(f"MoonHeart dashboard: {url}   (Ctrl+C to stop)")
    if open_browser:
        threading.Timer(0.5, lambda: webbrowser.open(url)).start()
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()
