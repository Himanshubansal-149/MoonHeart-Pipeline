"""Publisher: gets an approved Short onto the channel, safely, exactly once.

Code only (no Claude). Gates, all required:
- the owner approved THIS cut (approval is tied to the file's fingerprint: any change after approval voids it);
- the package (title, description, credits) was written for this cut;
- the Reviewer passed this cut (`ready`), unless the owner approved it anyway, knowingly;
- it was not published before (same Short or same file), and there is no PAUSE file.

Two ways to publish:
- studio (default, works today): prepares an upload kit (the video with a clear name + every field to paste),
  gives the YouTube Studio upload link and steps; after the owner uploads, `done <link>` checks the video is
  really on the channel and records it.
- api: uploads with the YouTube Data API. Google locks videos uploaded by an unaudited API project to private,
  so it is refused until YTP_UPLOAD_AUDITED=1 in .env, and it is a dry run unless --live is given.
Ledger: data/published.json (one entry per published Short).
"""
from __future__ import annotations

import hashlib
import json
import re
import shutil
from datetime import datetime, timezone
from pathlib import Path

from ..agents.base import AgentFailed, atomic_write
from ..config import Settings
from . import editor, narrator, packager, reviewer

UPLOAD_SCOPES = ["https://www.googleapis.com/auth/youtube.upload",
                 "https://www.googleapis.com/auth/youtube.force-ssl"]
YT_ID = re.compile(r"(?:youtu\.be/|/shorts/|/video/|[?&]v=|^)([\w-]{11})(?:[?&/#]|$)")


def fingerprint(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def ledger_path(s: Settings) -> Path:
    return s.root / "data" / "published.json"


def ledger(s: Settings) -> list[dict]:
    try:
        return json.loads(ledger_path(s).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []


def youtube_id(link: str) -> str | None:
    m = YT_ID.search(link.strip())
    return m.group(1) if m else None


def _slug(title: str) -> str:
    s = re.sub(r"[^\w\s-]", "", title, flags=re.UNICODE).strip().lower()
    return re.sub(r"[\s_-]+", "-", s)[:60].strip("-") or "short"


class Publisher:
    def __init__(self, s: Settings, video_id: str | None = None):
        from .footage import FootageScout
        self.s = s
        r = FootageScout._remake(s.root, video_id)
        self.vid = r["based_on"]
        self.d = narrator.production_dir(s.root, self.vid)
        self.video = self.d / "short.mp4"

    # ---------------------------------------------------------------- state
    def _approval(self) -> dict | None:
        try:
            return json.loads((self.d / "approval.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None

    def status(self) -> dict:
        """Every gate, in plain words, for the dashboard and the CLI."""
        e = editor.latest(self.s.root, self.vid)
        p = packager.latest(self.s.root, self.vid)
        rv = reviewer.latest(self.s.root, self.vid)
        a = self._approval()
        fp = fingerprint(self.video) if self.video.exists() else None
        done = next((x for x in ledger(self.s) if x["based_on"] == self.vid or x.get("sha256") == fp), None)
        reviewed = bool(rv and e and rv.get("edit_at") == e["at"])
        gates = {
            "finished_short": bool(e and fp),
            "packaged": bool(p and e and p.get("edit_at") == e["at"]),
            "review_ready": reviewed and rv["verdict"] == "ready",
            "approved": bool(a and a.get("sha256") == fp),
            "not_published_before": done is None,
            "not_paused": not self.s.pause_file.exists(),
        }
        if gates["approved"] and a.get("anyway"):
            gates["review_ready"] = True          # the owner approved it knowing the review did not pass
        return {"based_on": self.vid, "gates": gates, "ready": all(gates.values()),
                "review_verdict": rv["verdict"] if reviewed else "not reviewed",
                "approval": a, "published": done, "title": p["title"] if p else None,
                "mode": "api" if self.s.upload_audited else "studio", "kit": self._kit()}

    def _kit(self) -> dict | None:
        try:
            return json.loads((self.d / "kit.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None

    def _require(self, *names: str) -> dict:
        st = self.status()
        words = {"finished_short": "there is no finished Short (run the Editor)",
                 "packaged": "the package is missing or older than the Short (run the Packager)",
                 "review_ready": "the Reviewer has not passed this cut (fix it, or approve it anyway)",
                 "approved": "you have not approved this cut (approve it after watching it)",
                 "not_published_before": "it was already published",
                 "not_paused": "the PAUSE file is present"}
        missing = [words[n] for n in names if not st["gates"][n]]
        if missing:
            raise AgentFailed("publisher: " + "; ".join(missing))
        return st

    # ---------------------------------------------------------------- owner approval
    def approve(self, anyway: bool = False, now: datetime | None = None) -> dict:
        st = self._require("finished_short", "packaged", "not_published_before")
        if st["review_verdict"] != "ready" and not anyway:
            raise AgentFailed(f"publisher: the review says '{st['review_verdict']}'. Fix it first, or approve it "
                              "anyway if you have watched it and are happy")
        now = now or datetime.now(timezone.utc)
        a = {"by": "owner", "at": now.strftime("%Y-%m-%dT%H:%M:%SZ"), "sha256": fingerprint(self.video),
             "edit_at": editor.latest(self.s.root, self.vid)["at"], "review_verdict": st["review_verdict"],
             "anyway": bool(anyway and st["review_verdict"] != "ready")}
        atomic_write(self.d / "approval.json", json.dumps(a, indent=2))
        return a

    def unapprove(self) -> None:
        (self.d / "approval.json").unlink(missing_ok=True)

    # ---------------------------------------------------------------- studio mode
    def kit(self) -> dict:
        """The upload kit: the video with a clear name and every field to paste, outside OneDrive."""
        self._require(*self.status()["gates"])
        p = packager.latest(self.s.root, self.vid)
        k = self.s.media / "ready" / self.vid
        k.mkdir(parents=True, exist_ok=True)
        name = f"{_slug(p['title'])}.mp4"
        quiet = self.d / "short_voice_only.mp4"
        if quiet.exists():      # upload the voice-only copy; the song is added in the YouTube app (licensed there)
            shutil.copyfile(quiet, k / name)
            shutil.copyfile(self.video, k / f"{_slug(p['title'])} (preview with our phonk).mp4")
        else:
            shutil.copyfile(self.video, k / name)
        (k / "title.txt").write_text(p["title"], encoding="utf-8")
        (k / "description.txt").write_text(p["description"], encoding="utf-8")
        (k / "tags.txt").write_text(", ".join(p["tags"]), encoding="utf-8")
        (k / "pinned_comment.txt").write_text(p["pinned_comment"], encoding="utf-8")
        ch = self.s.channel_id
        url = f"https://studio.youtube.com/channel/{ch}/videos/upload?d=ud" if ch else "https://studio.youtube.com"
        steps = [
            f"Open {url} (YouTube Studio's upload window).",
            f"Drag in {k / name}.",
            "Title: paste title.txt. Description: paste description.txt (it has the credits).",
            "Audience: choose 'No, it's not made for kids'.",
            "Click 'Show more': paste tags.txt into Tags; Category: Science & Technology; "
            "Altered content: No (see package.md if unsure).",
            "Click Next three times; Visibility: Public (or Schedule). Click Publish.",
            "Copy the video link Studio shows, then click 'I uploaded it' on the dashboard and paste it "
            "(or run: python -m ytp publisher done <link>).",
            "Open the video, post pinned_comment.txt as a comment, then pin it (⋮ → Pin).",
        ]
        if quiet.exists():
            steps = [
                f"Put {name} on your phone: on this PC open drive.google.com, drag the file in; on the phone open "
                "the Google Drive app, tap the file's ⋮ → Download. (It is the voice-only copy: no music.)",
                "Pick the song. For the exact song of a Short you like: open that Short in the YouTube app, tap the "
                "song name at the bottom → 'Use this sound'. Or start a new Short (＋ → Short) and tap 'Add sound' "
                "to search trending phonk.",
                "In the Shorts camera tap the gallery square (bottom left) and choose the downloaded video. Keep "
                "the full length → Done.",
                "Tap the song bar to choose which part plays (start it on the drop).",
                "Tap 'Volume': Original sound (our voice) 100%, Added sound about 30-40%, so the voice stays clear.",
                "Tap Next. Caption: paste title.txt. Audience: 'No, it's not made for kids'. Visibility: Public. "
                "Tap 'Upload Short'.",
                "On the PC: open YouTube Studio → Content → this Short → Details. Paste description.txt (it has the "
                "credits NASA/ESA require) and tags.txt (Show more → Tags). Category: Science & Technology. Save.",
                "Copy the Short's link, then click 'I uploaded it' on the dashboard and paste it "
                "(or run: python -m ytp publisher done <link>).",
                "Open the Short, post pinned_comment.txt as a comment, then pin it (⋮ → Pin).",
            ]
        out = {"folder": str(k), "video": str(k / name), "studio": url, "steps": steps,
               "mode": "phone_add_sound" if quiet.exists() else "studio"}
        atomic_write(self.d / "kit.json", json.dumps(out, indent=2, ensure_ascii=False))
        return out

    def done(self, link: str, now: datetime | None = None, check=None) -> dict:
        """Record the owner's upload after checking the video is on our channel."""
        yid = youtube_id(link)
        if not yid:
            raise AgentFailed("publisher: that is not a YouTube video link")
        self._require("approved", "not_published_before")
        found = (check or self._check_on_channel)(yid)
        if found is not None and found.get("channel_id") and self.s.channel_id \
                and found["channel_id"] != self.s.channel_id:
            raise AgentFailed("publisher: that video is on another channel, not yours")
        return self._record(yid, "studio", found, now)

    def _check_on_channel(self, yid: str) -> dict | None:
        """Read-only check with the dashboard's existing sign-in; None when not signed in."""
        try:
            from googleapiclient.discovery import build

            from ..youtube.auth import NeedsLogin, credentials
            yt = build("youtube", "v3", credentials=credentials(self.s), cache_discovery=False)
        except Exception:  # noqa: BLE001 - not signed in: the upload is recorded as unchecked
            return None
        try:
            items = yt.videos().list(part="snippet,status", id=yid).execute().get("items", [])
        except Exception:  # noqa: BLE001
            return None
        if not items:
            raise AgentFailed("publisher: YouTube has no video with that link (yet); check the link")
        sn, st = items[0]["snippet"], items[0]["status"]
        return {"channel_id": sn.get("channelId"), "title": sn.get("title"), "privacy": st.get("privacyStatus")}

    def _record(self, yid: str, how: str, found: dict | None, now: datetime | None) -> dict:
        now = now or datetime.now(timezone.utc)
        p = packager.latest(self.s.root, self.vid)
        entry = {"based_on": self.vid, "youtube_id": yid, "url": f"https://www.youtube.com/shorts/{yid}",
                 "title": p["title"] if p else "", "sha256": fingerprint(self.video), "how": how,
                 "checked_on_channel": found is not None, "privacy": (found or {}).get("privacy"),
                 "at": now.strftime("%Y-%m-%dT%H:%M:%SZ")}
        items = ledger(self.s)
        if any(x["youtube_id"] == yid or x["based_on"] == self.vid for x in items):
            raise AgentFailed("publisher: this Short is already recorded as published")
        atomic_write(ledger_path(self.s), json.dumps(items + [entry], indent=2, ensure_ascii=False))
        return entry

    # ---------------------------------------------------------------- api mode
    def upload(self, live: bool = False, service=None, now: datetime | None = None) -> dict:
        st = self._require(*self.status()["gates"])
        p = packager.latest(self.s.root, self.vid)
        body = {"snippet": p["upload"]["snippet"], "status": p["upload"]["status"]}
        if not live:
            return {"dry_run": True, "would_upload": str(self.video), "body": body,
                    "note": "nothing was sent; add --live to upload"}
        if not self.s.upload_audited:
            raise AgentFailed("publisher: Google locks videos uploaded by an unaudited API project to private. "
                              "Use studio mode, or set YTP_UPLOAD_AUDITED=1 after Google approves the audit")
        if service is None:
            service = self._upload_service()
        from googleapiclient.http import MediaFileUpload
        req = service.videos().insert(part="snippet,status", body=body,
                                      media_body=MediaFileUpload(str(self.video), mimetype="video/mp4",
                                                                 chunksize=8 << 20, resumable=True))
        res = None
        while res is None:
            _, res = req.next_chunk()
        yid = res["id"]
        entry = self._record(yid, "api", {"privacy": body["status"]["privacyStatus"]}, now)
        try:
            service.commentThreads().insert(part="snippet", body={"snippet": {
                "videoId": yid, "topLevelComment": {"snippet": {"textOriginal": p["pinned_comment"]}}}}).execute()
            entry["comment"] = "posted (pin it in Studio: the API cannot pin)"
        except Exception as ex:  # noqa: BLE001 - the upload itself worked
            entry["comment"] = f"not posted: {type(ex).__name__}"
        return {**entry, "gates": st["gates"]}

    def _upload_service(self):
        from google.oauth2.credentials import Credentials
        from googleapiclient.discovery import build
        tf = self.s.root / "secrets" / "youtube_upload_token.json"
        if not tf.exists():
            raise AgentFailed("publisher: upload permission not granted yet: run python -m ytp youtube login-upload")
        creds = Credentials.from_authorized_user_info(json.loads(tf.read_text(encoding="utf-8")), UPLOAD_SCOPES)
        return build("youtube", "v3", credentials=creds, cache_discovery=False)


def login_upload(s: Settings) -> str:
    """One-time: grant upload permission (stored apart from the read-only sign-in)."""
    from google_auth_oauthlib.flow import InstalledAppFlow

    from ..youtube.auth import client_file
    flow = InstalledAppFlow.from_client_secrets_file(str(client_file(s)), UPLOAD_SCOPES)
    creds = flow.run_local_server(host="localhost", port=0, open_browser=True, prompt="consent",
                                  success_message="Upload permission granted. You can close this tab.")
    (s.root / "secrets" / "youtube_upload_token.json").write_text(creds.to_json(), encoding="utf-8")
    return "upload permission granted"
