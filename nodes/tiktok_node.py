"""Node 3: TikTok Publisher (TikTok Content Posting API v2 — supports both Inbox Drafts & Direct Post
with automatic refresh-token rotation persistence)."""

from __future__ import annotations

import math
import time
from pathlib import Path

import requests

from config import AgentConfig
from utils.caption_parser import ClipMetadata
from utils.logger import get_logger
from utils.token_store import persist_rotated_tokens

logger = get_logger("tiktok_node")

TIKTOK_TOKEN_URL = "https://open.tiktokapis.com/v2/oauth/token/"
TIKTOK_INBOX_INIT_URL = "https://open.tiktokapis.com/v2/post/publish/inbox/video/init/"
TIKTOK_DIRECT_INIT_URL = "https://open.tiktokapis.com/v2/post/publish/video/init/"
TIKTOK_STATUS_URL = "https://open.tiktokapis.com/v2/post/publish/status/fetch/"

CHUNK_SIZE_BYTES = 10 * 1024 * 1024  # 10 MB


class TikTokNode:
    def __init__(self, config: AgentConfig):
        self.config = config
        self.access_token = self._resolve_access_token()

    def _resolve_access_token(self) -> str:
        """Refreshes access token automatically and persists rotated refresh_token."""
        if (
            self.config.tiktok_client_key
            and self.config.tiktok_client_secret
            and self.config.tiktok_refresh_token
        ):
            logger.info("Refreshing TikTok access token...")
            resp = requests.post(
                TIKTOK_TOKEN_URL,
                headers={"Content-Type": "application/x-www-form-urlencoded"},
                data={
                    "client_key": self.config.tiktok_client_key,
                    "client_secret": self.config.tiktok_client_secret,
                    "grant_type": "refresh_token",
                    "refresh_token": self.config.tiktok_refresh_token,
                },
                timeout=30,
            )
            data = resp.json()
            if resp.ok and data.get("access_token"):
                new_access = data["access_token"]
                new_refresh = data.get("refresh_token") or self.config.tiktok_refresh_token
                persist_rotated_tokens(
                    {
                        "TIKTOK_ACCESS_TOKEN": new_access,
                        "TIKTOK_REFRESH_TOKEN": new_refresh,
                    }
                )
                return new_access
            logger.warning("TikTok token refresh failed (%s); falling back to TIKTOK_ACCESS_TOKEN.", data)

        if not self.config.tiktok_access_token:
            raise RuntimeError("Missing valid TikTok access token.")
        return self.config.tiktok_access_token

    def publish(self, video_path: Path, meta: ClipMetadata) -> dict:
        """Uploads video via TikTok Content Posting API v2 (mode='inbox' or 'direct')."""
        file_size = video_path.stat().st_size
        chunk_size = min(CHUNK_SIZE_BYTES, file_size)
        total_chunks = max(1, math.ceil(file_size / chunk_size))

        headers = {
            "Authorization": f"Bearer {self.access_token}",
            "Content-Type": "application/json; charset=UTF-8",
        }

        mode = self.config.tiktok_mode
        if mode == "direct":
            init_url = TIKTOK_DIRECT_INIT_URL
            payload = {
                "post_info": {
                    "title": meta.full_caption[:2200],
                    "privacy_level": self.config.tiktok_privacy_level,
                    "disable_duet": False,
                    "disable_comment": False,
                    "disable_stitch": False,
                },
                "source_info": {
                    "source": "FILE_UPLOAD",
                    "video_size": file_size,
                    "chunk_size": chunk_size,
                    "total_chunk_count": total_chunks,
                },
            }
        else:
            init_url = TIKTOK_INBOX_INIT_URL
            payload = {
                "source_info": {
                    "source": "FILE_UPLOAD",
                    "video_size": file_size,
                    "chunk_size": chunk_size,
                    "total_chunk_count": total_chunks,
                }
            }

        logger.info("Initializing TikTok upload (mode=%s, size=%d bytes)...", mode, file_size)
        init_resp = requests.post(init_url, headers=headers, json=payload, timeout=30)
        init_data = init_resp.json()
        if not init_resp.ok or init_data.get("error", {}).get("code", "ok") != "ok":
            raise RuntimeError(f"TikTok init failed: {init_data}")

        publish_id = init_data["data"]["publish_id"]
        upload_url = init_data["data"]["upload_url"]

        # Upload binary chunks
        with video_path.open("rb") as fh:
            for chunk_index in range(total_chunks):
                start = chunk_index * chunk_size
                data = fh.read(chunk_size)
                end = start + len(data) - 1
                put_headers = {
                    "Content-Type": "video/mp4",
                    "Content-Length": str(len(data)),
                    "Content-Range": f"bytes {start}-{end}/{file_size}",
                }
                put_resp = requests.put(upload_url, headers=put_headers, data=data, timeout=120)
                if put_resp.status_code not in (200, 201, 206):
                    raise RuntimeError(f"TikTok chunk upload failed ({put_resp.status_code}): {put_resp.text}")

        logger.info("TikTok upload chunks complete (publish_id=%s). Checking status...", publish_id)
        final_status = self._poll_status(publish_id, headers)
        return {"platform": "tiktok", "mode": mode, "id": publish_id, "status": final_status}

    def _poll_status(self, publish_id: str, headers: dict, max_wait_sec: int = 90) -> str:
        deadline = time.time() + max_wait_sec
        last_status = "PROCESSING_UPLOAD"
        while time.time() < deadline:
            resp = requests.post(
                TIKTOK_STATUS_URL,
                headers=headers,
                json={"publish_id": publish_id},
                timeout=20,
            )
            data = resp.json()
            last_status = data.get("data", {}).get("status", last_status)
            if last_status in {"PUBLISH_COMPLETE", "SEND_TO_USER_INBOX"}:
                logger.info("TikTok status: %s", last_status)
                return last_status
            if last_status == "FAILED":
                raise RuntimeError(f"TikTok publish failed: {data}")
            time.sleep(5)
        return last_status
