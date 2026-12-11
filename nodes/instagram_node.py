"""Node 5: Instagram Reels Publisher (Meta Instagram Graph API — 1-click ready after warm-up)."""

from __future__ import annotations

import time

import requests

from config import AgentConfig
from utils.caption_parser import ClipMetadata
from utils.logger import get_logger

logger = get_logger("instagram_node")


class InstagramNode:
    def __init__(self, config: AgentConfig):
        self.config = config
        self.graph_base = f"https://graph.facebook.com/{config.meta_graph_version}"

    def publish(self, public_video_url: str, meta: ClipMetadata) -> dict:
        """Publishes an Instagram Reel via Container -> Poll -> Media Publish."""
        if not public_video_url:
            raise RuntimeError("Instagram Graph API requires a public video_url.")

        ig_user_id = self.config.meta_ig_user_id
        token = self.config.meta_access_token

        # Step 1: Create media container
        logger.info("Creating Instagram Reel container for IG account %s...", ig_user_id)
        create_resp = requests.post(
            f"{self.graph_base}/{ig_user_id}/media",
            data={
                "media_type": "REELS",
                "video_url": public_video_url,
                "caption": meta.full_caption[:2200],
                "share_to_feed": "true",
                "access_token": token,
            },
            timeout=60,
        )
        create_data = create_resp.json()
        if not create_resp.ok or "id" not in create_data:
            raise RuntimeError(f"Instagram container creation failed: {create_data}")

        creation_id = create_data["id"]

        # Step 2: Poll container processing status
        self._wait_until_ready(creation_id, token)

        # Step 3: Publish container
        logger.info("Publishing Instagram Reel (creation_id=%s)...", creation_id)
        pub_resp = requests.post(
            f"{self.graph_base}/{ig_user_id}/media_publish",
            data={"creation_id": creation_id, "access_token": token},
            timeout=60,
        )
        pub_data = pub_resp.json()
        if not pub_resp.ok or "id" not in pub_data:
            raise RuntimeError(f"Instagram media_publish failed: {pub_data}")

        media_id = pub_data["id"]
        logger.info("Instagram Reel published! media_id=%s", media_id)
        return {"platform": "instagram", "id": media_id}

    def _wait_until_ready(self, creation_id: str, token: str, max_wait_sec: int = 180) -> None:
        deadline = time.time() + max_wait_sec
        while time.time() < deadline:
            resp = requests.get(
                f"{self.graph_base}/{creation_id}",
                params={"fields": "status_code,status", "access_token": token},
                timeout=20,
            )
            data = resp.json()
            status_code = data.get("status_code", "")
            logger.info("Instagram container status: %s", status_code or data)
            if status_code == "FINISHED":
                return
            if status_code in {"ERROR", "EXPIRED"}:
                raise RuntimeError(f"Instagram container processing failed: {data}")
            time.sleep(8)
        raise TimeoutError("Timed out waiting for Instagram Reel container to finish processing.")
