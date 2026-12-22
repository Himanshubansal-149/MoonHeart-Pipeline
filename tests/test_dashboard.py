import http.client
import json
import threading
from http.server import ThreadingHTTPServer

import pytest

from ytp.dashboard import data
from ytp.dashboard.server import make_handler

from .test_pipeline import research_done


# ---------------------------------------------------------------- agent input/output recording
def test_every_llm_exchange_is_recorded(settings, db):
    _, r, _, job = research_done(settings, db)
    traces = sorted((settings.jobs_dir / job.id / "trace").glob("*.json"))
    assert len(traces) == len(r.calls) == 2
    first = json.loads(traces[0].read_text(encoding="utf-8"))
    assert first["agent"] == "research" and first["valid"] is True
    assert first["prompt"] == r.calls[0]["prompt"]          # the exact input
    assert '"candidates"' in first["response"]               # the exact output
    second = json.loads(traces[1].read_text(encoding="utf-8"))
    assert second["resumed_session"] == "sess-1"


def test_rejected_replies_are_recorded_with_the_reason(settings, db):
    from ytp.orchestrator import Orchestrator
    from .conftest import FakeRunner, candidates_output, topics_output
    bad = {"candidates": []}
    o = Orchestrator(settings, db, FakeRunner([bad, candidates_output(), topics_output()]))
    o.run()
    job = db.list_jobs()[0]
    recs = [json.loads(p.read_text(encoding="utf-8")) for p in sorted((settings.jobs_dir / job.id / "trace").glob("*.json"))]
    assert recs[0]["valid"] is False and recs[0]["validation_errors"]
    assert recs[1]["kind"] == "repair" and recs[1]["valid"] is True


# ---------------------------------------------------------------- data layer
def test_overview_and_job_detail(settings, db):
    _, _, _, job = research_done(settings, db)
    o = data.overview(settings, db)
    assert o["pipeline"]["jobs_by_state"] == {"researched": 1}
    assert o["youtube"]["client_file"] is False and o["youtube"]["token_file"] is False
    d = data.job_detail(settings, db, job.id)
    paths = {f["path"] for f in d["files"]}
    assert {"topics.json", "candidates.json"} <= paths and any(p.startswith("trace/") for p in paths)
    assert d["transitions"] and d["runs"][0]["agent"] == "research"
    assert data.job_detail(settings, db, "nope") is None


def test_job_file_cannot_escape_the_job_folder(settings, db):
    _, _, _, job = research_done(settings, db)
    (settings.root / "secrets").mkdir(exist_ok=True)
    (settings.root / "secrets" / "client_secret.json").write_text("{}")
    assert data.job_file(settings, job.id, "topics.json")[1] is True
    for evil in ("../../secrets/client_secret.json", "../../.env", "..\\..\\.env", "/etc/passwd"):
        assert data.job_file(settings, job.id, evil) is None


def test_team_lists_all_nine_agents(settings, db):
    team = data.team(settings, db)
    assert [a["name"] for a in team][:2] == ["research", "script"] and len(team) == 9
    assert "script" in next(a for a in team if a["name"] == "factcheck")["independent_of"]


def test_pause_toggle(settings):
    assert data.set_paused(settings, True) is True and settings.pause_file.exists()
    assert data.set_paused(settings, False) is False


# ---------------------------------------------------------------- server security
@pytest.fixture
def server(settings, db):
    research_done(settings, db)
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(settings))
    t = threading.Thread(target=httpd.serve_forever, daemon=True)
    t.start()
    yield httpd.server_address[1]
    httpd.shutdown()
    httpd.server_close()


def req(port, method, path, headers=None):
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    c.request(method, path, headers=headers or {})
    r = c.getresponse()
    return r.status, r.read()


def test_pages_and_api_work_locally(server):
    assert req(server, "GET", "/")[0] == 200
    status, body = req(server, "GET", "/api/overview")
    assert status == 200 and json.loads(body)["pipeline"]["jobs_total"] == 1
    for path in ("/api/jobs", "/api/team", "/api/messages", "/api/ideas", "/api/logs", "/api/youtube"):
        assert req(server, "GET", path)[0] == 200, path


def test_foreign_host_is_refused(server):
    assert req(server, "GET", "/api/overview", {"Host": "evil.example"})[0] == 403


def test_actions_need_the_custom_header(server, settings):
    assert req(server, "POST", "/api/pause")[0] == 403
    assert not settings.pause_file.exists()
    assert req(server, "POST", "/api/pause", {"X-Ytp-Action": "1"})[0] == 200
    assert settings.pause_file.exists()


def test_sync_without_login_explains_what_to_do(server):
    status, body = req(server, "POST", "/api/youtube/sync", {"X-Ytp-Action": "1"})
    assert status == 401 and "Connect YouTube" in json.loads(body)["error"]


def test_file_endpoint_blocks_traversal(server, settings, db):
    job = db.list_jobs()[0].id
    assert req(server, "GET", f"/api/jobs/{job}/file?path=topics.json")[0] == 200
    assert req(server, "GET", f"/api/jobs/{job}/file?path=../../.env")[0] == 404


def test_login_from_dashboard(server, settings):
    (settings.root / "secrets").mkdir(exist_ok=True)
    assert req(server, "POST", "/api/youtube/login", {"X-Ytp-Action": "1"})[0] == 400   # no client file yet
    (settings.root / "secrets" / "client_secret.json").write_text(json.dumps({"installed": {
        "client_id": "abc.apps.googleusercontent.com", "client_secret": "x", "redirect_uris": ["http://localhost"],
        "auth_uri": "https://accounts.google.com/o/oauth2/auth", "token_uri": "https://oauth2.googleapis.com/token"}}))
    assert req(server, "POST", "/api/youtube/login")[0] == 403                           # header required
    status, body = req(server, "POST", "/api/youtube/login", {"X-Ytp-Action": "1"})
    url = json.loads(body)["url"]
    assert status == 200 and url.startswith("https://accounts.google.com/")
    assert f"127.0.0.1%3A{server}%2Foauth%2Fcallback" in url and "code_challenge" in url
    assert "youtube.readonly" in url and "access_type=offline" in url


def test_callback_rejects_unknown_state_and_cancel(server, settings):
    status, body = req(server, "GET", "/oauth/callback?state=forged&code=abc")
    assert status == 400 and b"Connect YouTube" in body
    assert not (settings.root / "secrets" / "youtube_token.json").exists()
    status, body = req(server, "GET", "/oauth/callback?error=access_denied")
    assert status == 400 and b"Cancel" in body
