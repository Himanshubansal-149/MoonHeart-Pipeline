"""OAuth for the owner's channel.

`python -m ytp youtube login` opens Google's sign-in page once; the refresh token is stored in
secrets/youtube_token.json (gitignored) and never printed. Scopes are read-only for now: the
dashboard only reads. Uploading (phase 3) will ask for one more permission at that time.
"""
from __future__ import annotations

import json
from pathlib import Path

from ..config import Settings

SCOPES = [
    "https://www.googleapis.com/auth/youtube.readonly",
    "https://www.googleapis.com/auth/yt-analytics.readonly",
]


class NeedsLogin(RuntimeError):
    """No usable token: the owner must run `python -m ytp youtube login`."""


def client_file(s: Settings) -> Path:
    return s.root / "secrets" / "client_secret.json"


def token_file(s: Settings) -> Path:
    return s.root / "secrets" / "youtube_token.json"


def login(s: Settings) -> str:
    from google_auth_oauthlib.flow import InstalledAppFlow

    if not client_file(s).exists():
        raise NeedsLogin(f"missing {client_file(s)}: download the OAuth desktop client JSON first")
    flow = InstalledAppFlow.from_client_secrets_file(str(client_file(s)), SCOPES)
    creds = flow.run_local_server(
        host="localhost", port=0, open_browser=True, prompt="consent",
        authorization_prompt_message="Opening Google sign-in in your browser...",
        success_message="MoonHeart pipeline is connected. You can close this tab.",
    )
    token_file(s).write_text(creds.to_json(), encoding="utf-8")
    return "signed in"


def credentials(s: Settings):
    from google.auth.exceptions import RefreshError
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials

    tf = token_file(s)
    if not tf.exists():
        raise NeedsLogin("not connected yet")
    creds = Credentials.from_authorized_user_info(json.loads(tf.read_text(encoding="utf-8")), SCOPES)
    if not creds.valid:
        if not creds.refresh_token:
            raise NeedsLogin("token has no refresh token; sign in again")
        try:
            creds.refresh(Request())
        except RefreshError as e:  # e.g. Testing-mode tokens expire after 7 days
            raise NeedsLogin(f"sign-in expired ({e.__class__.__name__}); sign in again") from None
        tf.write_text(creds.to_json(), encoding="utf-8")
    return creds


def status(s: Settings) -> dict:
    return {"client_file": client_file(s).exists(), "token_file": token_file(s).exists()}
