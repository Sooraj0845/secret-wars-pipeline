#!/usr/bin/env python3
"""Upload rendered MP4 to YouTube via Data API v3 using OAuth refresh token."""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

ROOT_DIR = Path(__file__).resolve().parent.parent
EPISODES_DIR = ROOT_DIR / "episodes"
OUTPUT_DIR = ROOT_DIR / "output"
SCOPES = ["https://www.googleapis.com/auth/youtube.upload"]


def load_episode(episode_id: str) -> dict[str, Any]:
    path = EPISODES_DIR / f"{episode_id}.json"
    if not path.exists():
        raise FileNotFoundError(f"Episode manifest not found: {path}")
    return json.loads(path.read_text(encoding="utf-8"))


def get_credentials() -> Credentials:
    load_dotenv()
    client_id = os.getenv("YOUTUBE_CLIENT_ID")
    client_secret = os.getenv("YOUTUBE_CLIENT_SECRET")
    refresh_token = os.getenv("YOUTUBE_REFRESH_TOKEN")

    missing = [
        name
        for name, val in [
            ("YOUTUBE_CLIENT_ID", client_id),
            ("YOUTUBE_CLIENT_SECRET", client_secret),
            ("YOUTUBE_REFRESH_TOKEN", refresh_token),
        ]
        if not val
    ]
    if missing:
        raise EnvironmentError(
            f"Missing required YouTube OAuth environment variables: {', '.join(missing)}"
        )

    creds = Credentials(
        token=None,
        refresh_token=refresh_token,
        token_uri="https://oauth2.googleapis.com/token",
        client_id=client_id,
        client_secret=client_secret,
        scopes=SCOPES,
    )
    creds.refresh(Request())
    return creds


def upload_video(episode: dict[str, Any], mp4_path: Path) -> str:
    privacy_status = os.getenv("YOUTUBE_PRIVACY_STATUS", "private")
    creds = get_credentials()
    youtube = build("youtube", "v3", credentials=creds)

    body = {
        "snippet": {
            "title": episode["title"][:100],
            "description": episode.get("description", "")[:5000],
            "tags": episode.get("tags", []),
            "categoryId": "24",  # Entertainment
        },
        "status": {
            "privacyStatus": privacy_status,
            "selfDeclaredMadeForKids": False,
        },
    }

    media = MediaFileUpload(str(mp4_path), mimetype="video/mp4", chunksize=8 * 1024 * 1024, resumable=True)
    request = youtube.videos().insert(part="snippet,status", body=body, media_body=media)

    print(f"[upload_youtube] Uploading {mp4_path} ({privacy_status})...")
    response = None
    while response is None:
        status, response = request.next_chunk()
        if status:
            print(f"[upload_youtube] Progress: {int(status.progress() * 100)}%")

    video_id = response["id"]
    print(f"[upload_youtube] Uploaded successfully: https://youtube.com/watch?v={video_id}")
    return video_id


def main() -> int:
    parser = argparse.ArgumentParser(description="Upload episode MP4 to YouTube.")
    parser.add_argument("--episode", default="ep01", help="Episode ID inside episodes/")
    args = parser.parse_args()

    episode = load_episode(args.episode)
    mp4_path = OUTPUT_DIR / f"{episode['id']}.mp4"
    if not mp4_path.exists():
        raise FileNotFoundError(f"Video file missing: {mp4_path}. Run render_video.py first.")

    upload_video(episode, mp4_path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
