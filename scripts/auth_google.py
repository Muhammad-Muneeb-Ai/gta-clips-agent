"""One-time local helper to generate GOOGLE_REFRESH_TOKEN for Google Drive + YouTube Shorts.

Usage:
  1. Download OAuth Desktop Client JSON from Google Cloud Console as `client_secret.json`.
  2. Run: python scripts/auth_google.py
  3. Approve Google Drive + YouTube permissions in your browser.
  4. Copy the printed GOOGLE_CLIENT_ID, GOOGLE_CLIENT_SECRET, and GOOGLE_REFRESH_TOKEN
     into your GitHub Repository Secrets!
"""

from __future__ import annotations

import json
from pathlib import Path

from google_auth_oauthlib.flow import InstalledAppFlow

SCOPES = [
    "https://www.googleapis.com/auth/drive",
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube.readonly",
]


def main() -> None:
    secret_path = Path("client_secret.json")
    if not secret_path.exists():
        raise SystemExit(
            "ERROR: client_secret.json not found in project root.\n"
            "Download your OAuth 2.0 Desktop Client JSON from Google Cloud Console first."
        )

    flow = InstalledAppFlow.from_client_secrets_file(str(secret_path), SCOPES)
    creds = flow.run_local_server(port=0, access_type="offline", prompt="consent")

    raw = json.loads(secret_path.read_text(encoding="utf-8"))
    info = raw.get("installed") or raw.get("web") or {}

    print("\n================ COPY INTO GITHUB SECRETS ================\n")
    print(f"GOOGLE_CLIENT_ID     = {info.get('client_id', '')}")
    print(f"GOOGLE_CLIENT_SECRET = {info.get('client_secret', '')}")
    print(f"GOOGLE_REFRESH_TOKEN = {creds.refresh_token}")
    print("\n==========================================================\n")


if __name__ == "__main__":
    main()
