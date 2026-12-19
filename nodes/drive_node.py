"""Node 1: Google Drive Queue, Archive & 3-Day Retention Manager (Drive API v3)."""

from __future__ import annotations

import io
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaIoBaseDownload

from config import AgentConfig
from utils.logger import get_logger

logger = get_logger("drive_node")

GOOGLE_TOKEN_URI = "https://oauth2.googleapis.com/token"


@dataclass
class QueuedClip:
    file_id: str
    filename: str
    local_path: Path
    sidecar_txt: str | None = None
    posting_md: str | None = None
    public_download_url: str | None = None
    public_permission_id: str | None = None


def build_google_credentials(config: AgentConfig) -> Credentials:
    creds = Credentials(
        token=None,
        refresh_token=config.google_refresh_token,
        token_uri=GOOGLE_TOKEN_URI,
        client_id=config.google_client_id,
        client_secret=config.google_client_secret,
    )
    creds.refresh(Request())
    return creds


def _parse_drive_time(ts: str | None) -> datetime | None:
    if not ts:
        return None
    try:
        return datetime.fromisoformat(ts.replace("Z", "+00:00"))
    except ValueError:
        return None


class DriveNode:
    def __init__(self, config: AgentConfig):
        self.config = config
        self.creds = build_google_credentials(config)
        self.service = build("drive", "v3", credentials=self.creds, cache_discovery=False)

    def _download_bytes(self, file_id: str) -> bytes:
        request = self.service.files().get_media(fileId=file_id)
        buf = io.BytesIO()
        downloader = MediaIoBaseDownload(buf, request)
        done = False
        while not done:
            _, done = downloader.next_chunk()
        return buf.getvalue()

    def _download_to_file(self, file_id: str, dest: Path) -> Path:
        dest.parent.mkdir(parents=True, exist_ok=True)
        request = self.service.files().get_media(fileId=file_id)
        with dest.open("wb") as fh:
            downloader = MediaIoBaseDownload(fh, request, chunksize=8 * 1024 * 1024)
            done = False
            while not done:
                status, done = downloader.next_chunk()
                if status:
                    logger.info("Drive download progress: %d%%", int(status.progress() * 100))
        return dest

    def fetch_next_clip(self, need_public_url: bool = False) -> QueuedClip | None:
        """Finds the oldest .mp4 clip in the Queue folder and downloads it + matching caption file."""
        q = (
            f"'{self.config.drive_queue_folder_id}' in parents "
            "and trashed = false "
            "and (mimeType = 'video/mp4' or name contains '.mp4')"
        )
        res = (
            self.service.files()
            .list(
                q=q,
                orderBy="createdTime asc",
                pageSize=1,
                fields="files(id, name, size)",
            )
            .execute()
        )
        files = res.get("files", [])
        if not files:
            logger.info("Queue folder is empty — no .mp4 clips to publish today.")
            return None

        target = files[0]
        file_id = target["id"]
        filename = target["name"]
        local_path = self.config.work_dir / filename
        logger.info("Selected queued clip: %s (%s)", filename, file_id)
        self._download_to_file(file_id, local_path)

        sidecar_txt = self._read_optional_text(f"{Path(filename).stem}.txt")
        posting_md = self._read_latest_posting_md()

        public_url = None
        perm_id = None
        if need_public_url:
            perm = (
                self.service.permissions()
                .create(
                    fileId=file_id,
                    body={"type": "anyone", "role": "reader"},
                    fields="id",
                )
                .execute()
            )
            perm_id = perm.get("id")
            public_url = f"https://drive.google.com/uc?export=download&id={file_id}"
            logger.info("Created temporary public link for Instagram/Threads API.")

        return QueuedClip(
            file_id=file_id,
            filename=filename,
            local_path=local_path,
            sidecar_txt=sidecar_txt,
            posting_md=posting_md,
            public_download_url=public_url,
            public_permission_id=perm_id,
        )

    def _read_optional_text(self, exact_name: str) -> str | None:
        q = (
            f"'{self.config.drive_queue_folder_id}' in parents "
            f"and name = '{exact_name}' and trashed = false"
        )
        res = self.service.files().list(q=q, pageSize=1, fields="files(id, name)").execute()
        items = res.get("files", [])
        if not items:
            return None
        logger.info("Found sidecar caption file: %s", exact_name)
        return self._download_bytes(items[0]["id"]).decode("utf-8", errors="ignore")

    def _read_latest_posting_md(self) -> str | None:
        """Reads and combines up to 5 recent raw POSTING*.md files so older queued clips still match."""
        q = (
            f"'{self.config.drive_queue_folder_id}' in parents "
            "and name contains 'POSTING' and name contains '.md' "
            "and mimeType != 'application/vnd.google-apps.document' "
            "and trashed = false"
        )
        res = (
            self.service.files()
            .list(q=q, orderBy="modifiedTime desc", pageSize=5, fields="files(id, name)")
            .execute()
        )
        items = res.get("files", [])
        if not items:
            return None
        chunks: list[str] = []
        for item in items:
            try:
                text = self._download_bytes(item["id"]).decode("utf-8", errors="ignore")
                if text.strip():
                    chunks.append(text)
                    logger.info("Loaded posting pack: %s", item["name"])
            except Exception as exc:
                logger.warning("Skipping unreadable posting pack %s: %s", item["name"], exc)
        return "\n\n".join(chunks) if chunks else None

    def revoke_public_url(self, clip: QueuedClip) -> None:
        if clip.public_permission_id:
            try:
                self.service.permissions().delete(
                    fileId=clip.file_id,
                    permissionId=clip.public_permission_id,
                ).execute()
                logger.info("Revoked temporary public Drive permission.")
            except Exception as exc:
                logger.warning("Could not revoke temporary public permission: %s", exc)

    def move_to_posted(self, clip: QueuedClip) -> None:
        self.service.files().update(
            fileId=clip.file_id,
            addParents=self.config.drive_posted_folder_id,
            removeParents=self.config.drive_queue_folder_id,
            fields="id, parents",
        ).execute()
        logger.info("Moved %s to Posted folder (%s).", clip.filename, self.config.drive_posted_folder_id)

    def verify_in_posted(self, file_id: str) -> bool:
        """Confirms the file is now in Posted, removed from Queue, and not trashed."""
        meta = (
            self.service.files()
            .get(fileId=file_id, fields="id, parents, trashed")
            .execute()
        )
        parents = meta.get("parents", [])
        in_posted = self.config.drive_posted_folder_id in parents
        in_queue = self.config.drive_queue_folder_id in parents
        return in_posted and not in_queue and not meta.get("trashed", False)

    def count_queue_mp4s(self) -> int:
        q = (
            f"'{self.config.drive_queue_folder_id}' in parents "
            "and trashed = false "
            "and (mimeType = 'video/mp4' or name contains '.mp4')"
        )
        res = self.service.files().list(q=q, pageSize=100, fields="files(id)").execute()
        return len(res.get("files", []))

    def archive_posting_packs_if_queue_empty(self) -> list[str]:
        """Moves POSTING*.md / sidecar .txt files to Posted once all .mp4 clips in Queue are done."""
        if self.count_queue_mp4s() > 0:
            return []

        q = (
            f"'{self.config.drive_queue_folder_id}' in parents "
            "and trashed = false "
            "and (name contains '.md' or name contains '.txt')"
        )
        res = self.service.files().list(q=q, pageSize=50, fields="files(id, name)").execute()
        archived: list[str] = []
        date_prefix = datetime.now(timezone.utc).strftime("%Y-%m-%d")

        for item in res.get("files", []):
            name = item["name"]
            new_name = name if name.startswith("20") else f"{date_prefix}_{name}"
            self.service.files().update(
                fileId=item["id"],
                body={"name": new_name},
                addParents=self.config.drive_posted_folder_id,
                removeParents=self.config.drive_queue_folder_id,
                fields="id, name, parents",
            ).execute()
            archived.append(new_name)
            logger.info("Archived caption file %s -> Posted/%s", name, new_name)

        return archived

    def _delete_or_trash_file(self, file_id: str, name: str, label: str) -> bool:
        try:
            self.service.files().delete(fileId=file_id).execute()
            logger.info("Deleted expired %s: %s", label, name)
            return True
        except Exception as exc:
            logger.warning("Permanent delete failed for %s, moving to Trash: %s", name, exc)
            try:
                self.service.files().update(fileId=file_id, body={"trashed": True}).execute()
                return True
            except Exception as trash_exc:
                logger.error("Could not delete or trash %s: %s", name, trash_exc)
                return False

    def cleanup_old_posted_files(self, retention_days: int | None = None) -> dict:
        """Deletes files in Posted older than retention_days AND stale >retention_days .md/.txt files in Queue."""
        days = retention_days if retention_days is not None else self.config.posted_retention_days
        cutoff = datetime.now(timezone.utc) - timedelta(days=days)

        q = f"'{self.config.drive_posted_folder_id}' in parents and trashed = false"
        deleted: list[str] = []
        kept_count = 0
        page_token: str | None = None

        while True:
            res = (
                self.service.files()
                .list(
                    q=q,
                    pageSize=100,
                    pageToken=page_token,
                    fields="nextPageToken, files(id, name, modifiedTime, createdTime)",
                )
                .execute()
            )
            for item in res.get("files", []):
                file_time = _parse_drive_time(item.get("modifiedTime")) or _parse_drive_time(
                    item.get("createdTime")
                )
                if file_time and file_time < cutoff:
                    if self._delete_or_trash_file(item["id"], item["name"], f"Posted file (>{days}d)"):
                        deleted.append(item["name"])
                    else:
                        kept_count += 1
                else:
                    kept_count += 1

            page_token = res.get("nextPageToken")
            if not page_token:
                break

        # Also delete stale POSTING*.md / .txt files (>retention_days) from Queue,
        # while always keeping the single newest caption pack intact for active clips.
        q_md = (
            f"'{self.config.drive_queue_folder_id}' in parents "
            "and trashed = false "
            "and (name contains '.md' or name contains '.txt')"
        )
        md_res = (
            self.service.files()
            .list(
                q=q_md,
                orderBy="modifiedTime desc",
                pageSize=50,
                fields="files(id, name, modifiedTime, createdTime)",
            )
            .execute()
        )
        for idx, item in enumerate(md_res.get("files", [])):
            if idx == 0:
                continue  # Never delete the latest POSTING_DAILY.md in Queue
            file_time = _parse_drive_time(item.get("modifiedTime")) or _parse_drive_time(
                item.get("createdTime")
            )
            if file_time and file_time < cutoff:
                if self._delete_or_trash_file(item["id"], item["name"], f"Queue caption file (>{days}d)"):
                    deleted.append(f"Queue/{item['name']}")

        return {"retention_days": days, "deleted": deleted, "kept_count": kept_count}
