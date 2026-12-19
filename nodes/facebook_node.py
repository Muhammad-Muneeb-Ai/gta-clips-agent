"""Node 4: Facebook Page Reels Publisher (Meta Graph API — supports DRAFT & PUBLISHED)."""

from __future__ import annotations

from pathlib import Path

import requests

from config import AgentConfig
from utils.caption_parser import ClipMetadata
from utils.logger import get_logger

logger = get_logger("facebook_node")

VALID_VIDEO_STATES = {"DRAFT", "PUBLISHED"}


class FacebookNode:
    def __init__(self, config: AgentConfig):
        self.config = config
        self.graph_base = f"https://graph.facebook.com/{config.meta_graph_version}"
        self.rupload_base = f"https://rupload.facebook.com/video-upload/{config.meta_graph_version}"

    def publish(self, video_path: Path, meta: ClipMetadata) -> dict:
        """Uploads a Facebook Page Reel as DRAFT (1-click manual publish) or PUBLISHED."""
        page_id = self.config.meta_fb_page_id
        token = self.config.meta_access_token
        file_size = video_path.stat().st_size

        video_state = self.config.facebook_video_state.upper()
        if video_state not in VALID_VIDEO_STATES:
            logger.warning("Unknown FACEBOOK_VIDEO_STATE=%r; defaulting to DRAFT.", video_state)
            video_state = "DRAFT"

        # Step 1: Initialize upload session
        logger.info("Initializing Facebook Page Reel upload (%s) for Page %s...", video_state, page_id)
        start_resp = requests.post(
            f"{self.graph_base}/{page_id}/video_reels",
            data={"upload_phase": "start", "access_token": token},
            timeout=30,
        )
        start_data = start_resp.json()
        if not start_resp.ok or "video_id" not in start_data:
            raise RuntimeError(f"Facebook Reels start failed: {start_data}")

        video_id = start_data["video_id"]
        upload_url = start_data.get("upload_url") or f"{self.rupload_base}/{video_id}"

        # Step 2: Upload binary file to rupload.facebook.com
        logger.info("Uploading binary video (%d bytes) to Facebook Reels...", file_size)
        with video_path.open("rb") as fh:
            up_resp = requests.post(
                upload_url,
                headers={
                    "Authorization": f"OAuth {token}",
                    "offset": "0",
                    "file_size": str(file_size),
                },
                data=fh.read(),
                timeout=180,
            )
        if not up_resp.ok:
            raise RuntimeError(f"Facebook Reels binary upload failed: {up_resp.text}")

        # Step 3: Finish upload as DRAFT or PUBLISHED
        logger.info("Finalizing Facebook Reel as %s (video_id=%s)...", video_state, video_id)
        finish_resp = requests.post(
            f"{self.graph_base}/{page_id}/video_reels",
            data={
                "upload_phase": "finish",
                "video_id": video_id,
                "video_state": video_state,
                "title": meta.title[:255],
                "description": meta.full_caption,
                "access_token": token,
            },
            timeout=60,
        )
        finish_data = finish_resp.json()
        if not finish_resp.ok or not finish_data.get("success", False):
            raise RuntimeError(f"Facebook Reels finish ({video_state}) failed: {finish_data}")

        logger.info("Facebook Page Reel saved as %s! video_id=%s", video_state, video_id)
        return {
            "platform": "facebook",
            "id": video_id,
            "status": f"{video_state} ({video_id})",
        }
