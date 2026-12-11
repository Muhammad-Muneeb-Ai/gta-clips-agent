"""Main Orchestrator for GTA Clips VI Auto-Publisher Agent.

Pulls 1 queued clip from Google Drive, parses its caption/hashtags, publishes to all
enabled platforms (YouTube + TikTok now; Facebook + Instagram via 1-click toggle later),
and moves the clip to the Posted folder so it is never duplicated.
"""

from __future__ import annotations

import json
import sys

from config import AgentConfig
from utils.caption_parser import resolve_metadata
from utils.logger import get_logger

logger = get_logger("main")


def _print_banner(config: AgentConfig) -> None:
    logger.info("==========================================")
    logger.info(" GTA Clips VI Auto-Publisher Agent")
    logger.info("==========================================")
    logger.info(" DRY_RUN   : %s", config.dry_run)
    logger.info(" YouTube   : %s", "ACTIVE" if config.enable_youtube else "PAUSED (1-click ready)")
    logger.info(" TikTok    : %s (%s)", "ACTIVE" if config.enable_tiktok else "PAUSED", config.tiktok_mode)
    logger.info(" Facebook  : %s", "ACTIVE" if config.enable_facebook else "PAUSED (1-click ready)")
    logger.info(" Instagram : %s", "ACTIVE" if config.enable_instagram else "PAUSED (1-click ready)")
    logger.info("==========================================")


def run_agent(config: AgentConfig | None = None) -> dict:
    config = config or AgentConfig()
    _print_banner(config)

    active = config.enabled_platforms()
    if not active:
        logger.warning("No platforms are enabled. Set ENABLE_YOUTUBE=true or another platform.")
        return {"status": "skipped", "reason": "no_platforms_enabled"}

    missing = config.validate()
    if missing:
        logger.error("Missing required environment variables: %s", ", ".join(missing))
        sys.exit(1)

    if config.dry_run:
        logger.info("[DRY_RUN] Simulating Drive fetch & platform publishing without external API calls.")
        sample_filename = "01_gta-6-too-real__hookcard.mp4"
        meta = resolve_metadata(sample_filename)
        logger.info("[DRY_RUN] Resolved Title: %s", meta.youtube_title)
        logger.info("[DRY_RUN] Resolved Caption:\n%s", meta.full_caption)
        logger.info("[DRY_RUN] Would publish to: %s", ", ".join(active))
        return {"status": "dry_run_ok", "platforms": active, "title": meta.youtube_title}

    # Lazy node imports so paused platforms never block execution
    from nodes.drive_node import DriveNode

    drive = DriveNode(config)
    clip = drive.fetch_next_clip(need_public_url=config.enable_instagram)
    if not clip:
        return {"status": "empty_queue"}

    meta = resolve_metadata(
        video_filename=clip.filename,
        sidecar_txt=clip.sidecar_txt,
        posting_md=clip.posting_md,
    )
    logger.info("Clip Metadata Ready -> Title: %s", meta.youtube_title)

    results: dict[str, dict] = {}
    errors: dict[str, str] = {}

    try:
        if config.enable_youtube:
            try:
                from nodes.youtube_node import YouTubeNode

                results["youtube"] = YouTubeNode(config).publish(clip.local_path, meta)
            except Exception as exc:
                logger.exception("YouTube upload failed: %s", exc)
                errors["youtube"] = str(exc)

        if config.enable_tiktok:
            try:
                from nodes.tiktok_node import TikTokNode

                results["tiktok"] = TikTokNode(config).publish(clip.local_path, meta)
            except Exception as exc:
                logger.exception("TikTok upload failed: %s", exc)
                errors["tiktok"] = str(exc)

        if config.enable_facebook:
            try:
                from nodes.facebook_node import FacebookNode

                results["facebook"] = FacebookNode(config).publish(clip.local_path, meta)
            except Exception as exc:
                logger.exception("Facebook upload failed: %s", exc)
                errors["facebook"] = str(exc)

        if config.enable_instagram:
            try:
                from nodes.instagram_node import InstagramNode

                results["instagram"] = InstagramNode(config).publish(clip.public_download_url or "", meta)
            except Exception as exc:
                logger.exception("Instagram upload failed: %s", exc)
                errors["instagram"] = str(exc)
    finally:
        # Always revoke temporary public link & clean up local temp file
        drive.revoke_public_url(clip)
        if clip.local_path.exists():
            try:
                clip.local_path.unlink()
            except OSError:
                pass

    # Decide whether to archive the clip to Posted/
    all_ok = len(results) == len(active) and not errors
    any_ok = len(results) > 0
    if all_ok or (any_ok and config.move_on_partial_success):
        drive.move_to_posted(clip)
    else:
        logger.warning("Clip kept in Queue folder because publishing did not succeed.")

    summary = {
        "clip": clip.filename,
        "succeeded": results,
        "failed": errors,
    }
    logger.info("Run Summary:\n%s", json.dumps(summary, indent=2))

    if errors and not any_ok:
        sys.exit(1)
    return summary


if __name__ == "__main__":
    run_agent()
