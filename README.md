# GTA Clips VI — Modular Auto-Publisher Agent

Zero-server, modular 5-node daily publisher running free on GitHub Actions.

## Architecture (All 5 Nodes Included)

| Node | File | Default Status | Official API |
| :--- | :--- | :--- | :--- |
| Source / Queue | `nodes/drive_node.py` | ACTIVE | [Google Drive API v3](https://developers.google.com/workspace/drive/api/guides/about-sdk) |
| YouTube Shorts | `nodes/youtube_node.py` | ACTIVE (`ENABLE_YOUTUBE=true`) | [YouTube Data API v3](https://developers.google.com/youtube/data/guides/uploading_a_video) |
| TikTok | `nodes/tiktok_node.py` | ACTIVE (`ENABLE_TIKTOK=true`) | [TikTok Content Posting API](https://developers.tiktok.com/doc/content-posting-api-reference-direct-post) |
| Facebook Page Reels | `nodes/facebook_node.py` | PAUSED (`ENABLE_FACEBOOK=false`) | [Facebook Reels Publishing API](https://developers.facebook.com/documentation/video-api/guides/reels-publishing) |
| Instagram Reels | `nodes/instagram_node.py` | PAUSED (`ENABLE_INSTAGRAM=false`) | [Instagram Content Publishing API](https://developers.facebook.com/documentation/instagram-platform/content-publishing) |

## Quick Start

1. Read `SETUP_GUIDE.md` for step-by-step Roman Urdu + English setup instructions.
2. Connect **Google Drive + YouTube** and **TikTok** today.
3. After 3–5 days of natural activity on your **GTA Clips VI** Facebook Page and new Instagram Creator account, add `META_ACCESS_TOKEN`, `META_FB_PAGE_ID`, and `META_IG_USER_ID` to GitHub Secrets and flip `ENABLE_FACEBOOK=true` and `ENABLE_INSTAGRAM=true` in GitHub Variables — zero code edits required.
