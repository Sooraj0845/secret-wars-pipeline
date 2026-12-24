#!/usr/bin/env python3
"""One-time local OAuth helper to generate a YouTube Data API v3 refresh token.

Place your Google Cloud Console OAuth Desktop App JSON as `client_secret.json`
in the repository root, then run:
    python scripts/get_refresh_token.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from google_auth_oauthlib.flow import InstalledAppFlow

SCOPES = ["https://www.googleapis.com/auth/youtube.upload"]
ROOT_DIR = Path(__file__).resolve().parent.parent
CLIENT_SECRET_PATH = ROOT_DIR / "client_secret.json"


def main() -> int:
    if not CLIENT_SECRET_PATH.exists():
        print(
            f"Error: {CLIENT_SECRET_PATH} not found.\n"
            "Download your OAuth 2.0 Desktop client JSON from Google Cloud Console "
            "and save it as client_secret.json in the repo root.",
            file=sys.stderr,
        )
        return 1

    flow = InstalledAppFlow.from_client_secrets_file(str(CLIENT_SECRET_PATH), SCOPES)
    creds = flow.run_local_server(port=0, prompt="consent", access_type="offline")

    secret_data = json.loads(CLIENT_SECRET_PATH.read_text(encoding="utf-8"))
    client_info = secret_data.get("installed") or secret_data.get("web") or {}

    print("\n=== Copy these values into GitHub Repository Secrets ===\n")
    print(f"YOUTUBE_CLIENT_ID={client_info.get('client_id', creds.client_id)}")
    print(f"YOUTUBE_CLIENT_SECRET={client_info.get('client_secret', creds.client_secret)}")
    print(f"YOUTUBE_REFRESH_TOKEN={creds.refresh_token}")
    print("\nKeep these secret. Never commit client_secret.json or your refresh token.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
