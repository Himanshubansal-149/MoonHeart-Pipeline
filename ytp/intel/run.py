"""One scheduled run: scan -> keep relevant -> store -> roll up old data -> analyse -> insights.json.

Used by the cloud schedule (.github/workflows/market-intel.yml, every 3 hours) and by
`python -m ytp intel scan` on the laptop. `pull` brings the cloud's results to the laptop.
"""
from __future__ import annotations

import io
import logging
import subprocess
import zipfile
from datetime import datetime, timezone
from pathlib import Path

from . import analyse, scan, store

log = logging.getLogger("ytp")
BRANCH = "intel-data"


def run_once(d: Path, api_key: str | None, channel_id: str | None = None, now: datetime | None = None) -> dict:
    now = now or datetime.now(timezone.utc)
    status = {"at": now.strftime("%Y-%m-%dT%H:%M:%SZ"), "ok": False}
    try:
        result = scan.scan(api_key or "", channel_id, now=now)
    except scan.ScanError as e:
        status["problem"] = str(e)
        store.write_json(d / "status.json", status)
        return status
    status.update({k: result[k] for k in ("quota_used", "seen", "kept", "errors")})
    if result["kept"]:
        store.save_scan(d, result)       # irrelevant videos were never included
    else:
        status["problem"] = "nothing relevant found this time; nothing stored"
    status["pruned"] = store.prune(d, now, analyse.summarise)
    insights = analyse.analyse(d, now)
    store.write_json(d / "insights.json", insights)
    status["ok"] = bool(result["kept"])
    store.write_json(d / "status.json", status)
    return status


def pull(root: Path, d: Path) -> str:
    """Copy the cloud's latest intel (branch intel-data) into data/intel. Needs git and the GitHub remote."""
    def git(*args, binary=False):
        return subprocess.run(["git", *args], cwd=root, capture_output=True, timeout=120,
                              text=not binary, check=False, stdin=subprocess.DEVNULL,
                              creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    f = git("fetch", "--quiet", "origin", BRANCH)
    if f.returncode != 0:
        msg = (f.stderr or "").strip().splitlines()
        return "could not reach GitHub: " + (msg[-1] if msg else "unknown error")
    z = git("archive", "--format=zip", f"origin/{BRANCH}", binary=True)
    if z.returncode != 0:
        return "the cloud has not stored anything yet"
    import shutil
    for sub in ("scans", "daily"):      # mirror the cloud: it already deleted what aged out
        shutil.rmtree(d / sub, ignore_errors=True)
    n = 0
    with zipfile.ZipFile(io.BytesIO(z.stdout)) as zf:
        for info in zf.infolist():
            name = info.filename
            if info.is_dir() or name.startswith(("/", "\\")) or ".." in Path(name).parts:
                continue
            if not (name.startswith(("scans/", "daily/", "scout/")) or name in ("insights.json", "status.json")):
                continue
            target = d / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(zf.read(info))
            n += 1
    from datetime import datetime, timezone
    d.mkdir(parents=True, exist_ok=True)
    (d / ".pulled_at").write_text(datetime.now(timezone.utc).isoformat(timespec="seconds"), encoding="utf-8")
    return f"pulled {n} files from the cloud"
