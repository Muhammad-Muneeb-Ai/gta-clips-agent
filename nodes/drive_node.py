"""Node 1: Google Drive Queue & Archive Manager (Drive API v3)."""

from __future__ import annotations

import io
from dataclasses import dataclass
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

        # Look for sidecar <clip>.txt or POSTING*.md in the same Queue folder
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
            logger.info("Created temporary public link for Instagram Graph API.")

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
        q = (
            f"'{self.config.drive_queue_folder_id}' in parents "
            "and name contains 'POSTING' and name contains '.md' and trashed = false"
        )
        res = (
            self.service.files()
            .list(q=q, orderBy="modifiedTime desc", pageSize=1, fields="files(id, name)")
            .execute()
        )
        items = res.get("files", [])
        if not items:
            return None
        logger.info("Found posting pack: %s", items[0]["name"])
        return self._download_bytes(items[0]["id"]).decode("utf-8", errors="ignore")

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
