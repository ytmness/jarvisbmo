from __future__ import annotations

from pathlib import Path
from typing import Any

from jarvis_browser.downloads import (
    EXECUTABLE_EXTENSIONS,
    hash_file,
    is_executable_filename,
    quarantine_dir,
)
from jarvis_browser_contracts.errors import BrowserError, BrowserErrorCode
from jarvis_browser_contracts.models import DownloadRecord, utc_now

from jarvis_core.browser.policy import hash_url


def quarantine_download_metadata(
    *,
    repo_root: Path,
    session_id: str,
    url: str,
    filename: str,
    mime_type: str | None = None,
    size_bytes: int = 0,
    sha256: str = "",
    path: Path | str | None = None,
) -> DownloadRecord:
    """Build quarantine metadata only; never expose download bytes."""
    safe_name = Path(filename or "download.bin").name
    blocked = False
    block_reason: str | None = None
    if is_executable_filename(safe_name):
        blocked = True
        block_reason = BrowserErrorCode.DOWNLOAD_BLOCKED.value

    digest = sha256
    size = int(size_bytes or 0)
    if path is not None:
        p = Path(path)
        if p.is_file():
            if not digest:
                digest = hash_file(p)
            if not size:
                size = p.stat().st_size
            if is_executable_filename(p.name):
                blocked = True
                block_reason = BrowserErrorCode.DOWNLOAD_BLOCKED.value

    qdir = quarantine_dir(repo_root, session_id)
    record = DownloadRecord(
        session_id=session_id,
        url=url,
        filename=safe_name,
        mime_type=mime_type,
        size_bytes=size,
        sha256=digest,
        quarantine_path=str(qdir),
        blocked=blocked,
        block_reason=block_reason,
        created_at=utc_now(),
    )
    try:
        record.__dict__["url_hash"] = hash_url(url)
    except Exception:
        pass
    if blocked:
        raise BrowserError(
            BrowserErrorCode.DOWNLOAD_BLOCKED,
            f"executable download blocked: {safe_name}",
        )
    return record


def download_record_to_row(record: DownloadRecord) -> dict[str, Any]:
    return {
        "download_id": record.download_id,
        "session_id": record.session_id,
        "url_hash": getattr(record, "url_hash", None) or hash_url(record.url),
        "filename": record.filename,
        "mime_type": record.mime_type,
        "size_bytes": record.size_bytes,
        "sha256": record.sha256,
        "blocked": record.blocked,
        "block_reason": record.block_reason,
        "created_at": record.created_at.isoformat()
        if hasattr(record.created_at, "isoformat")
        else record.created_at,
    }


__all__ = [
    "EXECUTABLE_EXTENSIONS",
    "download_record_to_row",
    "hash_file",
    "is_executable_filename",
    "quarantine_dir",
    "quarantine_download_metadata",
]
