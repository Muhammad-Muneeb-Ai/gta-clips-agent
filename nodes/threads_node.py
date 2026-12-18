"""Node: Meta Threads Video Publisher (Threads API v1.0)."""

from __future__ import annotations

import time
import requests

from config import AgentConfig
from utils.logger import get_logger

logger = get_logger("threads_node")

THREADS_API_BASE = "https://graph.threads.net/v1.0"
THREADS_MAX_TEXT_LEN = 500


def _truncate_threads_text(text: str, limit: int = THREADS_MAX_TEXT_LEN) -> str:
    clean = (text or "").strip()
    if len(clean) <= limit:
        return clean
    trimmed = clean[: limit - 3].rsplit(" ", 1)[0].rstrip()
    return f"{trimmed}..."


class ThreadsNode:
    def __init__(self, config: AgentConfig):
        self.config = config
        self.user_id = config.threads_user_id
        self.access_token = config.threads_access_token

    def _create_video_container(self, public_video_url: str, caption: str) -> str:
        url = f"{THREADS_API_BASE}/{self.user_id}/threads"
        payload = {
            "media_type": "VIDEO",
            "video_url": public_video_url,
            "text": _truncate_threads_text(caption),
            "access_token": self.access_token,
        }
        resp = requests.post(url, data=payload, timeout=60)
        data = resp.json()
        if not resp.ok or "id" not in data:
            raise RuntimeError(f"Threads container creation failed ({resp.status_code}): {data}")
        creation_id = data["id"]
        logger.info("Threads video container created: %s", creation_id)
        return creation_id

    def _wait_for_container(self, creation_id: str, timeout_sec: int = 180, poll_sec: int = 5) -> None:
        url = f"{THREADS_API_BASE}/{creation_id}"
        deadline = time.time() + timeout_sec

        while time.time() < deadline:
            resp = requests.get(
                url,
                params={"fields": "status,error_message", "access_token": self.access_token},
                timeout=30,
            )
            data = resp.json()
            status = str(data.get("status", "")).upper()
            logger.info("Threads container %s status: %s", creation_id, status or "UNKNOWN")

            if status == "FINISHED":
                return
            if status in {"ERROR", "EXPIRED"}:
                raise RuntimeError(f"Threads video processing failed: {data}")
            time.sleep(poll_sec)

        raise TimeoutError(f"Threads container {creation_id} did not finish within {timeout_sec}s.")

    def _publish_container(self, creation_id: str) -> str:
        url = f"{THREADS_API_BASE}/{self.user_id}/threads_publish"
        resp = requests.post(
            url,
            data={"creation_id": creation_id, "access_token": self.access_token},
            timeout=60,
        )
        data = resp.json()
        if not resp.ok or "id" not in data:
            raise RuntimeError(f"Threads publish failed ({resp.status_code}): {data}")
        return data["id"]

    def _fetch_permalink(self, post_id: str) -> str | None:
        try:
            resp = requests.get(
                f"{THREADS_API_BASE}/{post_id}",
                params={"fields": "id,permalink", "access_token": self.access_token},
                timeout=20,
            )
            if resp.ok:
                return resp.json().get("permalink")
        except Exception as exc:
            logger.warning("Could not fetch Threads permalink: %s", exc)
        return None

    def publish(self, public_video_url: str, meta) -> dict:
        if not public_video_url:
            raise ValueError("Threads requires a public video URL (Drive public link missing).")

        caption = getattr(meta, "full_caption", "") or getattr(meta, "youtube_title", "")
        creation_id = self._create_video_container(public_video_url, caption)
        self._wait_for_container(creation_id)
        post_id = self._publish_container(creation_id)
        permalink = self._fetch_permalink(post_id)

        logger.info("Threads post published: %s (%s)", post_id, permalink or "no permalink")
        result = {"platform": "threads", "id": post_id}
        if permalink:
            result["url"] = permalink
        return result