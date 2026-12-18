"""Node: Post-Publish Verifier, 3-Day Cleanup Runner & ntfy.sh Notifier."""

from __future__ import annotations

import requests

from config import AgentConfig
from nodes.drive_node import DriveNode, QueuedClip
from utils.logger import get_logger

logger = get_logger("verifier_node")


class VerifierNode:
    def __init__(self, config: AgentConfig, drive: DriveNode):
        self.config = config
        self.drive = drive

    def _send_ntfy(self, title: str, message: str, priority: str = "default", tags: str = "video_game") -> bool:
        if not self.config.ntfy_topic:
            logger.info("NTFY_TOPIC not set — skipping push notification.")
            return False

        url = f"{self.config.ntfy_server}/{self.config.ntfy_topic}"
        headers = {
            "Title": title,
            "Priority": priority,
            "Tags": tags,
        }
        try:
            resp = requests.post(url, data=message.encode("utf-8"), headers=headers, timeout=20)
            resp.raise_for_status()
            logger.info("Sent ntfy alert (%s) to topic.", priority)
            return True
        except Exception as exc:
            logger.warning("Failed to send ntfy notification: %s", exc)
            return False

    def notify_empty_queue(self) -> dict:
        cleanup = self.drive.cleanup_old_posted_files(self.config.posted_retention_days)
        archived_mds = self.drive.archive_posting_packs_if_queue_empty()

        lines = [
            "Queue folder is empty — no .mp4 clips to post.",
            f"3-Day Cleanup: deleted {len(cleanup['deleted'])} old file(s), kept {cleanup['kept_count']} in Posted.",
        ]
        if archived_mds:
            lines.append(f"Archived caption file(s): {', '.join(archived_mds)}")

        self._send_ntfy(
            title="GTA Clips VI: Queue Empty",
            message="\n".join(lines),
            priority="low",
            tags="inbox_tray",
        )
        return {"cleanup": cleanup, "archived_mds": archived_mds}

    def verify_and_notify(
        self,
        clip: QueuedClip,
        active_platforms: list[str],
        results: dict[str, dict],
        errors: dict[str, str],
        moved_to_posted: bool,
    ) -> dict:
        drive_verified = False
        if moved_to_posted:
            try:
                drive_verified = self.drive.verify_in_posted(clip.file_id)
            except Exception as exc:
                logger.warning("Drive Posted verification check failed: %s", exc)

        archived_mds: list[str] = []
        queue_remaining = -1
        cleanup = {"retention_days": self.config.posted_retention_days, "deleted": [], "kept_count": 0}

        try:
            archived_mds = self.drive.archive_posting_packs_if_queue_empty()
            queue_remaining = self.drive.count_queue_mp4s()
            cleanup = self.drive.cleanup_old_posted_files(self.config.posted_retention_days)
        except Exception as exc:
            logger.warning("Drive post-run housekeeping encountered an error: %s", exc)

        ok_count = len(results)
        total_count = len(active_platforms)
        all_ok = (ok_count == total_count) and not errors and (not moved_to_posted or drive_verified)

        lines = [f"Clip: {clip.filename}", ""]
        for platform in active_platforms:
            if platform in results:
                info = results[platform]
                extra = info.get("url") or info.get("status") or info.get("id", "OK")
                lines.append(f"OK   {platform.upper()}: {extra}")
            elif platform in errors:
                short_err = errors[platform].replace("\n", " ")[:140]
                lines.append(f"FAIL {platform.upper()}: {short_err}")
            else:
                lines.append(f"SKIP {platform.upper()}")

        lines.append("")
        if moved_to_posted:
            move_status = "Verified in Posted" if drive_verified else "WARNING: Move not confirmed"
        else:
            move_status = "Kept in Queue (publish failed)"
        lines.append(f"Drive: {move_status} | Queue left: {queue_remaining}")
        lines.append(
            f"3-Day Rule: Deleted {len(cleanup['deleted'])} old | Posted kept: {cleanup['kept_count']}"
        )
        if archived_mds:
            lines.append(f"Archived MD: {', '.join(archived_mds)}")

        if all_ok:
            title = f"GTA Clips VI: Posted ({ok_count}/{total_count} OK)"
            priority = "low"
            tags = "white_check_mark,video_game"
        else:
            title = f"ALERT: GTA Clips VI ({ok_count}/{total_count} OK)"
            priority = "high"
            tags = "warning,rotating_light"

        self._send_ntfy(title=title, message="\n".join(lines), priority=priority, tags=tags)

        return {
            "all_ok": all_ok,
            "drive_verified": drive_verified,
            "queue_remaining": queue_remaining,
            "archived_mds": archived_mds,
            "cleanup": cleanup,
        }