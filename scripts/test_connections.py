"""Pre-flight connection checker: verifies all enabled platform credentials without posting."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import requests

from config import AgentConfig
from nodes.drive_node import DriveNode
from nodes.youtube_node import YouTubeNode
from utils.logger import get_logger

logger = get_logger("test_connections")


def main() -> None:
    config = AgentConfig()
    missing = config.validate()
    if missing:
        logger.error("Missing required env vars: %s", ", ".join(missing))
        sys.exit(1)

    # 1. Google Drive
    drive = DriveNode(config)
    q_info = drive.service.files().get(fileId=config.drive_queue_folder_id, fields="id,name").execute()
    p_info = drive.service.files().get(fileId=config.drive_posted_folder_id, fields="id,name").execute()
    logger.info("[OK] Google Drive connected | Queue: %s | Posted: %s", q_info["name"], p_info["name"])

    # 2. YouTube
    if config.enable_youtube:
        yt = YouTubeNode(config)
        ch = yt.service.channels().list(part="snippet", mine=True).execute()
        items = ch.get("items", [])
        name = items[0]["snippet"]["title"] if items else "Unknown"
        logger.info("[OK] YouTube connected | Channel: %s", name)

    # 3. TikTok
    if config.enable_tiktok:
        from nodes.tiktok_node import TikTokNode

        tt = TikTokNode(config)
        logger.info("[OK] TikTok token resolved | Mode: %s | Token length: %d", config.tiktok_mode, len(tt.access_token))

    # 4. Facebook Page
    if config.enable_facebook:
        resp = requests.get(
            f"https://graph.facebook.com/{config.meta_graph_version}/{config.meta_fb_page_id}",
            params={"fields": "id,name", "access_token": config.meta_access_token},
            timeout=20,
        ).json()
        if "name" not in resp:
            raise RuntimeError(f"Facebook Page check failed: {resp}")
        logger.info("[OK] Facebook Page connected | Page: %s", resp["name"])

    # 5. Instagram Professional
    if config.enable_instagram:
        resp = requests.get(
            f"https://graph.facebook.com/{config.meta_graph_version}/{config.meta_ig_user_id}",
            params={"fields": "id,username", "access_token": config.meta_access_token},
            timeout=20,
        ).json()
        if "username" not in resp:
            raise RuntimeError(f"Instagram check failed: {resp}")
        logger.info("[OK] Instagram connected | Account: @%s", resp["username"])

    logger.info("All enabled platform connections passed!")


if __name__ == "__main__":
    main()
