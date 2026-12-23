"""Local dashboard: `python -m ytp dashboard` -> http://127.0.0.1:8765

Security: listens on 127.0.0.1 only; refuses requests whose Host is not local (blocks DNS
rebinding); actions need a custom header that other websites cannot send without a CORS
preflight, which this server never grants; files are served only from inside jobs/<id>/.
Secrets (.env, secrets/) are never read or served.
"""
from __future__ import annotations

import json
import mimetypes
import re
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

from ..config import Settings, load_settings
from ..db import DB
from ..intel.scan import ScanError
from . import data, views

HERE = Path(__file__).resolve().parent
LOCAL_HOSTS = {"127.0.0.1", "localhost"}
ACTION_HEADER = "X-Ytp-Action"


def make_handler(s: Settings):
    sync_lock = threading.Lock()
    intel_lock = threading.Lock()

    class Handler(BaseHTTPRequestHandler):
        server_version = "ytp-dashboard"

        def log_message(self, *args):  # keep the console quiet
            pass

        # ---- helpers
        def _local(self) -> bool:
            host = (self.headers.get("Host") or "").rsplit(":", 1)[0].strip("[]")
            return host in LOCAL_HOSTS

        def _send_file(self, p, ctype: str) -> None:
            """Stream a file with HTTP Range support, so the video player can seek in a long render."""
            size = p.stat().st_size
            start, end = 0, size - 1
            rng = self.headers.get("Range", "")
            m = re.match(r"bytes=(\d*)-(\d*)$", rng.strip())
            if m and (m.group(1) or m.group(2)):
                if m.group(1):
                    start = int(m.group(1))
                    end = min(int(m.group(2)), size - 1) if m.group(2) else size - 1
                else:
                    start = max(0, size - int(m.group(2)))
                if start > end or start >= size:
                    self.send_response(416)
                    self.send_header("Content-Range", f"bytes */{size}")
                    self.end_headers()
                    return
                self.send_response(206)
                self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
            else:
                self.send_response(200)
            self.send_header("Content-Type", ctype)
            self.send_header("Accept-Ranges", "bytes")
            self.send_header("Content-Length", str(end - start + 1))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            with open(p, "rb") as f:
                f.seek(start)
                left = end - start + 1
                while left > 0:
                    chunk = f.read(min(1 << 20, left))
                    if not chunk:
                        break
                    try:
                        self.wfile.write(chunk)
                    except (ConnectionError, OSError):
                        return
                    left -= len(chunk)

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

        def _redirect(self, where: str) -> None:
            self.send_response(303)
            self.send_header("Location", where)
            self.send_header("Content-Length", "0")
            self.end_headers()

        def _page(self, title: str, msg: str, code: int = 200) -> None:
            import html
            body = (f"<!DOCTYPE html><meta charset=utf-8><title>{html.escape(title)}</title>"
                    "<body style='background:#070b1f;color:#e8ecff;font:16px Segoe UI,sans-serif;padding:40px'>"
                    f"<h2>{html.escape(title)}</h2><p>{html.escape(msg)}</p>"
                    "<p><a style='color:#6fb6ff' href='/#overview'>Back to the dashboard</a></p>")
            self._send(code, body.encode("utf-8"), "text/html; charset=utf-8")

        def _oauth_callback(self, q: dict) -> None:
            from ..youtube.auth import NeedsLogin, finish_web_login
            if q.get("error"):
                reason = q["error"][0]
                msg = ("You clicked Cancel or closed Google's page." if reason == "access_denied"
                       else f"Google said: {reason}.")
                return self._page("Not connected", msg + " Click Connect YouTube to try again.", 400)
            state, code = (q.get("state") or [""])[0], (q.get("code") or [""])[0]
            if not state or not code:
                return self._page("Not connected", "Google's reply was incomplete. Try again.", 400)
            try:
                finish_web_login(s, state, code)
            except NeedsLogin as e:
                return self._page("Not connected", str(e), 400)
            except Exception as e:
                return self._page("Not connected", f"{e.__class__.__name__}: {e}", 500)
            if sync_lock.acquire(blocking=False):      # pull the data straight away
                try:
                    from ..youtube.sync import sync
                    sync(s)
                except Exception:
                    pass                               # the YouTube tab shows any problem
                finally:
                    sync_lock.release()
            return self._redirect("/#channel")

        # ---- routes
        def do_GET(self):
            if not self._local():
                return self._send(403, b"forbidden", "text/plain")
            u = urlparse(self.path)
            parts = [unquote(p) for p in u.path.strip("/").split("/") if p]
            try:
                if parts == ["oauth", "callback"]:
                    return self._oauth_callback(parse_qs(u.query))
                if not parts:
                    return self._send(200, (HERE / "index.html").read_bytes(), "text/html; charset=utf-8")
                if parts[0] != "api":
                    return self._send(404, b"not found", "text/plain")
                db = self._db()
                route = parts[1:] or [""]
                simple = {"home": lambda: views.home(s, db), "market": lambda: views.market(s),
                          "deepdives": lambda: views.deepdives(s), "autopilot": lambda: views.autopilot_view(s, db),
                          "voices": lambda: views.voices(s), "shorts": lambda: views.shorts(s), "remake": lambda: views.remake(s),
                          "channel": lambda: views.channel(s), "agents": lambda: views.agents(s, db),
                          "projects": lambda: views.projects(s, db), "conversation": lambda: views.conversation(db)}
                if len(route) == 1 and route[0] in simple:
                    return self._json(simple[route[0]]())
                if len(route) == 3 and route[:2] == ["voices", "sample"]:
                    p = views.voice_sample_file(s, route[2])
                    return self._send(200, p.read_bytes(), "audio/wav") if p else self._json({"error": "no such sample"}, 404)
                if len(route) == 3 and route[0] == "production":
                    hit = views.production_file(s, route[1], route[2])
                    return self._send_file(*hit) if hit else self._json({"error": "no such file"}, 404)
                if len(route) == 2 and route[0] == "deepdives":
                    a = views.deepdive_get(s, route[1])
                    return self._json(a) if a else self._json({"error": "no such analysis"}, 404)
                if len(route) == 2 and route[0] == "projects":
                    p = views.project(s, db, route[1])
                    return self._json(p) if p else self._json({"error": "that video project no longer exists"}, 404)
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
                    return self._send_file(p, mimetypes.guess_type(p.name)[0] or "application/octet-stream")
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

        def _action(self, route: str, body: dict):
            """New dashboard actions. Returns None when the route is not one of them."""
            parts = route.split("/")
            try:
                if route == "api/run":
                    return self._json({"result": views.start_pipeline(s)})
                if route == "api/intel/pull":
                    from ..intel import run as irun
                    return self._json({"result": irun.pull(s.root, s.intel_dir)})
                if route == "api/intel/scan":
                    from ..intel import run as irun
                    if not intel_lock.acquire(blocking=False):
                        return self._json({"error": "a scan is already running"}, 409)
                    try:
                        fresh = load_settings(s.root)        # picks up a key saved in .env just now
                        st = irun.run_once(s.intel_dir, fresh.youtube_api_key, fresh.channel_id)
                    finally:
                        intel_lock.release()
                    if st.get("problem") and not st.get("ok"):
                        return self._json({"error": st["problem"]}, 400)
                    return self._json({"result": f"kept {st['kept']} of {st['seen']} videos"})
                if route == "api/deepdive":
                    if not intel_lock.acquire(blocking=False):
                        return self._json({"error": "another YouTube analysis is running"}, 409)
                    try:
                        return self._json(views.deepdive_run(s, str(body.get("topic", "")), str(body.get("hindi", ""))))
                    except ScanError as e:
                        return self._json({"error": str(e)}, 400)
                    finally:
                        intel_lock.release()
                if route in ("api/scout/run", "api/picker/run", "api/breakdown/run", "api/remaker/run", "api/narrator/run",
                             "api/footage/run", "api/cutter/run",
                             "api/reviewer/run", "api/fixer/run",
                             "api/packager/run"):
                    return self._json({"result": views.team_run(s, route.split("/")[1])})
                if route in ("api/publisher/approve", "api/publisher/unapprove", "api/publisher/kit",
                             "api/publisher/done"):
                    out = views.publish_action(s, route.rsplit("/", 1)[1], body)
                    return self._json(out, 400 if "error" in out else 200)
                if route == "api/voice/choose":
                    return self._json({"result": views.voice_choose(s, body)})
                if route == "api/autopilot":
                    return self._json({"result": views.autopilot_save(s, body)})
                if route == "api/autopilot/tick":
                    return self._json({"result": views.autopilot_tick_now(s)})
                if route == "api/avoid":
                    views.avoid(s, str(body.get("title", "")), str(body.get("reason", "")))
                    return self._json({"result": "it will never be suggested again"})
                if len(parts) == 4 and parts[1] == "projects" and parts[3] == "discard":
                    views.discard(s, self._db(), parts[2], str(body.get("reason", "")))
                    return self._json({"result": "discarded; click Run agents now for fresh research"})
                if len(parts) == 4 and parts[1] == "projects" and parts[3] in ("pick", "note", "retry"):
                    db = self._db()
                    if parts[3] == "pick":
                        return self._json({"result": views.pick(s, db, parts[2], int(body.get("n", 0)),
                                                                str(body.get("why", ""))[:500])})
                    if parts[3] == "note":
                        views.note(db, parts[2], str(body.get("text", "")))
                    else:
                        views.retry(db, parts[2])
                    return self._json({"result": "saved"})
                if len(parts) == 4 and parts[1] == "messages" and parts[3] == "reply":
                    views.reply(self._db(), int(parts[2]), str(body.get("text", "")))
                    return self._json({"result": "sent"})
            except (ValueError, KeyError) as e:
                return self._json({"error": str(e).strip("'")}, 400)
            return None

        def do_POST(self):
            if not self._local() or self.headers.get(ACTION_HEADER) != "1":
                return self._send(403, b"forbidden", "text/plain")
            route = urlparse(self.path).path.strip("/")
            try:
                length = min(int(self.headers.get("Content-Length") or 0), 20_000)
                body = json.loads(self.rfile.read(length) or b"{}") if length else {}
            except ValueError:
                return self._json({"error": "bad request"}, 400)
            try:
                handled = self._action(route, body)
                if handled is not None:
                    return handled
                if route == "api/pause":
                    return self._json({"paused": data.set_paused(s, True)})
                if route == "api/resume":
                    return self._json({"paused": data.set_paused(s, False)})
                if route == "api/youtube/login":
                    from ..youtube.auth import NeedsLogin, start_web_login
                    port = self.server.server_address[1]
                    try:
                        url = start_web_login(s, f"http://127.0.0.1:{port}/oauth/callback")
                    except NeedsLogin as e:
                        return self._json({"error": str(e)}, 400)
                    return self._json({"url": url})
                if route == "api/youtube/logout":
                    from ..youtube.auth import logout
                    logout(s)
                    return self._json({"ok": True})
                if route == "api/youtube/sync":
                    from ..youtube.auth import NeedsLogin
                    from ..youtube.sync import sync
                    if not sync_lock.acquire(blocking=False):
                        return self._json({"error": "a sync is already running"}, 409)
                    try:
                        snap = sync(s)
                        return self._json({"ok": True, "synced_at": snap["synced_at"], "errors": snap["errors"]})
                    except NeedsLogin as e:
                        return self._json({"error": f"{e}. Click Connect YouTube."}, 401)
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

    def keep_pulling():                     # cloud results arrive every 3 h; check every 30 min
        from ..intel import run as irun
        stop = threading.Event()
        while not stop.wait(0 if not keep_pulling.started else 1800):
            keep_pulling.started = True
            try:
                irun.pull(s.root, s.intel_dir)
            except Exception:               # offline or no GitHub remote yet: try again later
                pass
    keep_pulling.started = False
    threading.Thread(target=keep_pulling, daemon=True).start()
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()
