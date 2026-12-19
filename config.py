"""Configuration & 1-click platform toggle loader for GTA Clips VI Auto-Publisher Agent."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()


def _as_bool(value: str | None, default: bool = False) -> bool:
    if value is None or value.strip() == "":
        return default
    return value.strip().lower() in {"1", "true", "yes", "y", "on"}


def _as_int(value: str | None, default: int) -> int:
    if value is None or value.strip() == "":
        return default
    try:
        return int(value.strip())
    except ValueError:
        return default


@dataclass
class AgentConfig:
    # Mode & safety
    dry_run: bool = field(default_factory=lambda: _as_bool(os.getenv("DRY_RUN"), False))
    move_on_partial_success: bool = field(
        default_factory=lambda: _as_bool(os.getenv("MOVE_ON_PARTIAL_SUCCESS"), True)
    )
    work_dir: Path = field(default_factory=lambda: Path(os.getenv("WORK_DIR", ".agent_tmp")))
    posted_retention_days: int = field(
        default_factory=lambda: _as_int(os.getenv("POSTED_RETENTION_DAYS"), 3)
    )

    # Platform 1-click toggles
    enable_youtube: bool = field(default_factory=lambda: _as_bool(os.getenv("ENABLE_YOUTUBE"), True))
    enable_tiktok: bool = field(default_factory=lambda: _as_bool(os.getenv("ENABLE_TIKTOK"), True))
    enable_facebook: bool = field(default_factory=lambda: _as_bool(os.getenv("ENABLE_FACEBOOK"), False))
    enable_instagram: bool = field(default_factory=lambda: _as_bool(os.getenv("ENABLE_INSTAGRAM"), False))
    enable_threads: bool = field(default_factory=lambda: _as_bool(os.getenv("ENABLE_THREADS"), False))

    # Google Drive + YouTube shared OAuth2 credentials
    google_client_id: str = field(default_factory=lambda: os.getenv("GOOGLE_CLIENT_ID", "").strip())
    google_client_secret: str = field(default_factory=lambda: os.getenv("GOOGLE_CLIENT_SECRET", "").strip())
    google_refresh_token: str = field(default_factory=lambda: os.getenv("GOOGLE_REFRESH_TOKEN", "").strip())
    drive_queue_folder_id: str = field(default_factory=lambda: os.getenv("DRIVE_QUEUE_FOLDER_ID", "").strip())
    drive_posted_folder_id: str = field(default_factory=lambda: os.getenv("DRIVE_POSTED_FOLDER_ID", "").strip())

    # YouTube settings ("private" for mobile 1-click publish during warm-up, "public" for auto-live)
    youtube_privacy_status: str = field(
        default_factory=lambda: os.getenv("YOUTUBE_PRIVACY_STATUS", "public").strip().lower()
    )
    youtube_category_id: str = field(default_factory=lambda: os.getenv("YOUTUBE_CATEGORY_ID", "20").strip())

    # TikTok settings (mode: "inbox" for Drafts before audit, "direct" after audit)
    tiktok_client_key: str = field(default_factory=lambda: os.getenv("TIKTOK_CLIENT_KEY", "").strip())
    tiktok_client_secret: str = field(default_factory=lambda: os.getenv("TIKTOK_CLIENT_SECRET", "").strip())
    tiktok_access_token: str = field(default_factory=lambda: os.getenv("TIKTOK_ACCESS_TOKEN", "").strip())
    tiktok_refresh_token: str = field(default_factory=lambda: os.getenv("TIKTOK_REFRESH_TOKEN", "").strip())
    tiktok_mode: str = field(default_factory=lambda: os.getenv("TIKTOK_MODE", "inbox").strip().lower())
    tiktok_privacy_level: str = field(
        default_factory=lambda: os.getenv("TIKTOK_PRIVACY_LEVEL", "PUBLIC_TO_EVERYONE").strip()
    )

    # Meta (Facebook Page + Instagram Professional)
    # facebook_video_state: "DRAFT" (1-click manual publish in Meta Business Suite / FB) or "PUBLISHED"
    meta_graph_version: str = field(default_factory=lambda: os.getenv("META_GRAPH_VERSION", "v22.0").strip())
    meta_access_token: str = field(default_factory=lambda: os.getenv("META_ACCESS_TOKEN", "").strip())
    meta_fb_page_id: str = field(default_factory=lambda: os.getenv("META_FB_PAGE_ID", "").strip())
    facebook_video_state: str = field(
        default_factory=lambda: os.getenv("FACEBOOK_VIDEO_STATE", "DRAFT").strip().upper()
    )
    meta_ig_user_id: str = field(default_factory=lambda: os.getenv("META_IG_USER_ID", "").strip())

    # Meta Threads API
    threads_user_id: str = field(default_factory=lambda: os.getenv("THREADS_USER_ID", "").strip())
    threads_access_token: str = field(default_factory=lambda: os.getenv("THREADS_ACCESS_TOKEN", "").strip())

    # Notifications (ntfy.sh)
    ntfy_topic: str = field(default_factory=lambda: os.getenv("NTFY_TOPIC", "").strip())
    ntfy_server: str = field(
        default_factory=lambda: os.getenv("NTFY_SERVER", "https://ntfy.sh").strip().rstrip("/")
    )

    def enabled_platforms(self) -> list[str]:
        active = []
        if self.enable_youtube:
            active.append("youtube")
        if self.enable_tiktok:
            active.append("tiktok")
        if self.enable_facebook:
            active.append("facebook")
        if self.enable_instagram:
            active.append("instagram")
        if self.enable_threads:
            active.append("threads")
        return active

    def validate(self) -> list[str]:
        """Returns a list of missing required environment variables for enabled nodes."""
        missing: list[str] = []
        if not self.dry_run:
            for key, val in [
                ("GOOGLE_CLIENT_ID", self.google_client_id),
                ("GOOGLE_CLIENT_SECRET", self.google_client_secret),
                ("GOOGLE_REFRESH_TOKEN", self.google_refresh_token),
                ("DRIVE_QUEUE_FOLDER_ID", self.drive_queue_folder_id),
                ("DRIVE_POSTED_FOLDER_ID", self.drive_posted_folder_id),
            ]:
                if not val:
                    missing.append(key)

            if self.enable_tiktok:
                if not self.tiktok_access_token and not (
                    self.tiktok_client_key and self.tiktok_client_secret and self.tiktok_refresh_token
                ):
                    missing.append("TIKTOK_ACCESS_TOKEN (or TIKTOK_CLIENT_KEY + SECRET + REFRESH_TOKEN)")

            if self.enable_facebook:
                if not self.meta_access_token:
                    missing.append("META_ACCESS_TOKEN")
                if not self.meta_fb_page_id:
                    missing.append("META_FB_PAGE_ID")

            if self.enable_instagram:
                if not self.meta_access_token:
                    missing.append("META_ACCESS_TOKEN")
                if not self.meta_ig_user_id:
                    missing.append("META_IG_USER_ID")

            if self.enable_threads:
                if not self.threads_user_id:
                    missing.append("THREADS_USER_ID")
                if not self.threads_access_token:
                    missing.append("THREADS_ACCESS_TOKEN")

        return missing
