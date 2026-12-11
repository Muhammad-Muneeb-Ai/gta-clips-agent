"""One-time helper to exchange a TikTok OAuth authorization code for Access + Refresh tokens.

Usage:
  1. Set TIKTOK_CLIENT_KEY, TIKTOK_CLIENT_SECRET, and TIKTOK_REDIRECT_URI in .env
  2. Run: python scripts/auth_tiktok.py
  3. Open the printed URL in your browser, approve TikTok, copy the `code=` param, and paste it here.
"""

from __future__ import annotations

import os
import urllib.parse

import requests
from dotenv import load_dotenv

load_dotenv()

AUTH_URL = "https://www.tiktok.com/v2/auth/authorize/"
TOKEN_URL = "https://open.tiktokapis.com/v2/oauth/token/"
SCOPES = "user.info.basic,video.upload,video.publish"


def main() -> None:
    client_key = os.getenv("TIKTOK_CLIENT_KEY", "").strip()
    client_secret = os.getenv("TIKTOK_CLIENT_SECRET", "").strip()
    redirect_uri = os.getenv("TIKTOK_REDIRECT_URI", "https://localhost/callback").strip()

    if not client_key or not client_secret:
        raise SystemExit("ERROR: Set TIKTOK_CLIENT_KEY and TIKTOK_CLIENT_SECRET in your .env file first.")

    params = {
        "client_key": client_key,
        "scope": SCOPES,
        "response_type": "code",
        "redirect_uri": redirect_uri,
        "state": "gta_clips_vi_auth",
    }
    url = f"{AUTH_URL}?{urllib.parse.urlencode(params)}"
    print("\n1) Open this URL in your browser and approve TikTok:\n")
    print(url)
    code = input("\n2) Paste the `code` value from the redirected URL here: ").strip()

    resp = requests.post(
        TOKEN_URL,
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        data={
            "client_key": client_key,
            "client_secret": client_secret,
            "code": code,
            "grant_type": "authorization_code",
            "redirect_uri": redirect_uri,
        },
        timeout=30,
    )
    data = resp.json()
    if not resp.ok or not data.get("access_token"):
        raise SystemExit(f"TikTok token exchange failed: {data}")

    print("\n================ COPY INTO GITHUB SECRETS ================\n")
    print(f"TIKTOK_CLIENT_KEY    = {client_key}")
    print(f"TIKTOK_CLIENT_SECRET = {client_secret}")
    print(f"TIKTOK_ACCESS_TOKEN  = {data.get('access_token', '')}")
    print(f"TIKTOK_REFRESH_TOKEN = {data.get('refresh_token', '')}")
    print("\n==========================================================\n")


if __name__ == "__main__":
    main()
