"""Node 4: Facebook Page Reels Publisher (Meta Graph API — 1-click ready after warm-up)."""

from __future__ import annotations

from pathlib import Path

import requests

from config import AgentConfig
from utils.caption_parser import ClipMetadata
from utils.logger import get_logger

logger = get_logger("facebook_node")


class FacebookNode:
    def __init__(self, config: AgentConfig):
        self.config = config
        self.graph_base = f"https://graph.facebook.com/{config.meta_graph_version}"
        self.rupload_base = f"https://rupload.facebook.com/video-upload/{config.meta_graph_version}"

    def publish(self, video_path: Path, meta: ClipMetadata) -> dict:
        """Publishes a Facebook Page Reel using Meta's official 3-step Reels Publishing API."""
        page_id = self.config.meta_fb_page_id
        token = self.config.meta_access_token
        file_size = video_path.stat().st_size

        # Step 1: Initialize upload session
        logger.info("Initializing Facebook Page Reel upload for Page %s...", page_id)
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

        # Step 3: Publish Reel with caption
        logger.info("Publishing Facebook Reel (video_id=%s)...", video_id)
        finish_resp = requests.post(
            f"{self.graph_base}/{page_id}/video_reels",
            data={
                "upload_phase": "finish",
                "video_id": video_id,
                "video_state": "PUBLISHED",
                "description": meta.full_caption,
                "access_token": token,
            },
            timeout=60,
        )
        finish_data = finish_resp.json()
        if not finish_resp.ok or not finish_data.get("success", False):
            raise RuntimeError(f"Facebook Reels publish failed: {finish_data}")

        logger.info("Facebook Page Reel published! video_id=%s", video_id)
        return {"platform": "facebook", "id": video_id}
