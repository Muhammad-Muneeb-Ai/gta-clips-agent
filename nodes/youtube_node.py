"""Node 2: YouTube Shorts Publisher (YouTube Data API v3)."""

from __future__ import annotations

from pathlib import Path

from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

from config import AgentConfig
from nodes.drive_node import build_google_credentials
from utils.caption_parser import ClipMetadata
from utils.logger import get_logger

logger = get_logger("youtube_node")


class YouTubeNode:
    def __init__(self, config: AgentConfig):
        self.config = config
        creds = build_google_credentials(config)
        self.service = build("youtube", "v3", credentials=creds, cache_discovery=False)

    def publish(self, video_path: Path, meta: ClipMetadata) -> dict:
        """Uploads a 9:16 vertical clip as a YouTube Short."""
        body = {
            "snippet": {
                "title": meta.youtube_title,
                "description": meta.full_caption,
                "tags": meta.youtube_tags,
                "categoryId": self.config.youtube_category_id,
            },
            "status": {
                "privacyStatus": self.config.youtube_privacy_status,
                "selfDeclaredMadeForKids": False,
            },
        }

        media = MediaFileUpload(
            str(video_path),
            mimetype="video/mp4",
            chunksize=8 * 1024 * 1024,
            resumable=True,
        )

        logger.info("Uploading to YouTube Shorts: %s", meta.youtube_title)
        request = self.service.videos().insert(part="snippet,status", body=body, media_body=media)

        response = None
        while response is None:
            status, response = request.next_chunk()
            if status:
                logger.info("YouTube upload progress: %d%%", int(status.progress() * 100))

        video_id = response.get("id", "")
        url = f"https://youtube.com/shorts/{video_id}" if video_id else ""
        logger.info("YouTube Short published: %s", url)
        return {"platform": "youtube", "id": video_id, "url": url}
