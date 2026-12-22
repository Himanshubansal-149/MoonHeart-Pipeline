"""On-disk layout of market intelligence (default data/intel/, or the cloud's checkout of the
`intel-data` branch):

  scans/YYYY-MM-DD/HHMMZ.json.gz   one scan: only relevant videos + counts of what was discarded
  daily/YYYY-MM-DD.json            compact day summary, made when raw scans age out
  insights.json                    latest analysis (what the dashboard and agents read)
  status.json                      last run: when, how much quota, any problem

Retention: raw scans kept RAW_DAYS, then rolled into a daily summary and deleted; daily summaries
kept DAILY_DAYS. Videos that are not relevant are never written at all.
"""
from __future__ import annotations

import gzip
import json
import os
import shutil
from datetime import datetime, timedelta, timezone
from pathlib import Path

RAW_DAYS = 14
DAILY_DAYS = 365


def default_dir(root: Path) -> Path:
    return root / "data" / "intel"


def _atomic(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_bytes(data)
    os.replace(tmp, path)


def write_json(path: Path, obj) -> None:
    _atomic(path, json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))


def read_json(path: Path, default=None):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def parse_at(s: str) -> datetime:
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


def save_scan(d: Path, scan: dict) -> Path:
    at = parse_at(scan["at"])
    p = d / "scans" / at.strftime("%Y-%m-%d") / (at.strftime("%H%M") + "Z.json.gz")
    _atomic(p, gzip.compress(json.dumps(scan, ensure_ascii=False, separators=(",", ":")).encode("utf-8")))
    return p


def load_scans(d: Path, since: datetime) -> list[dict]:
    out = []
    root = d / "scans"
    if not root.exists():
        return out
    for day in sorted(root.iterdir()):
        try:
            if datetime.fromisoformat(day.name).replace(tzinfo=timezone.utc) < since - timedelta(days=1):
                continue
        except ValueError:
            continue
        for f in sorted(day.glob("*.json.gz")):
            try:
                scan = json.loads(gzip.decompress(f.read_bytes()).decode("utf-8"))
            except (OSError, ValueError, EOFError):
                continue
            if parse_at(scan["at"]) >= since:
                out.append(scan)
    return out


def load_daily(d: Path, since: datetime) -> list[dict]:
    root = d / "daily"
    if not root.exists():
        return []
    out = []
    for f in sorted(root.glob("*.json")):
        try:
            if datetime.fromisoformat(f.stem).replace(tzinfo=timezone.utc) >= since:
                rec = read_json(f)
                if rec:
                    out.append(rec)
        except ValueError:
            continue
    return out


def prune(d: Path, now: datetime, summarise) -> dict:
    """Roll raw scan days older than RAW_DAYS into daily summaries, then delete them.
    `summarise(list_of_scans) -> dict` comes from analyse.py. Returns what was done."""
    done = {"rolled_days": 0, "deleted_daily": 0}
    raw_cut = (now - timedelta(days=RAW_DAYS)).date()
    root = d / "scans"
    if root.exists():
        for day in sorted(root.iterdir()):
            try:
                dd = datetime.fromisoformat(day.name).date()
            except ValueError:
                continue
            if dd >= raw_cut:
                continue
            scans = []
            for f in sorted(day.glob("*.json.gz")):
                try:
                    scans.append(json.loads(gzip.decompress(f.read_bytes()).decode("utf-8")))
                except (OSError, ValueError, EOFError):
                    pass
            if scans:
                write_json(d / "daily" / f"{day.name}.json", summarise(scans, day.name))
            shutil.rmtree(day, ignore_errors=True)
            done["rolled_days"] += 1
    daily_cut = (now - timedelta(days=DAILY_DAYS)).date()
    for f in sorted((d / "daily").glob("*.json")) if (d / "daily").exists() else []:
        try:
            if datetime.fromisoformat(f.stem).date() < daily_cut:
                f.unlink()
                done["deleted_daily"] += 1
        except ValueError:
            continue
    return done
