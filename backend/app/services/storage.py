"""Secure file upload validation and storage abstraction."""

import hashlib
import os
import re
import uuid
from pathlib import Path
from typing import Tuple

from fastapi import UploadFile, status

from app.core.config import get_settings
from app.core.exceptions import AppException

ALLOWED_MIME_TYPES = {
    "application/pdf": "pdf",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": "docx",
    "text/plain": "txt",
    "text/markdown": "txt",
    "image/png": "png",
    "image/jpeg": "jpg",
}

ALLOWED_EXTENSIONS = {".pdf", ".docx", ".txt", ".md", ".png", ".jpg", ".jpeg"}

MAGIC_PREFIXES = {
    ".pdf": b"%PDF-",
    ".docx": b"PK\x03\x04",
    ".png": b"\x89PNG\r\n\x1a\n",
    ".jpg": b"\xff\xd8\xff",
    ".jpeg": b"\xff\xd8\xff",
}


def sanitize_filename(filename: str) -> str:
    base = os.path.basename(filename or "upload.bin")
    cleaned = re.sub(r"[^A-Za-z0-9._-]", "_", base)
    return cleaned[:180] or "upload.bin"


def validate_file_content(filename: str, content_type: str, data: bytes, allowed_exts: set[str] | None = None) -> None:
    """Validate file size, extension, MIME type, and magic bytes."""
    settings = get_settings()
    if len(data) == 0:
        raise AppException(status.HTTP_400_BAD_REQUEST, "EMPTY_FILE", "Uploaded file is empty")
    if len(data) > settings.max_upload_size_bytes:
        raise AppException(
            status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            "FILE_TOO_LARGE",
            f"File exceeds maximum allowed size of {settings.max_upload_size_bytes // (1024 * 1024)} MB",
        )

    ext = Path(filename).suffix.lower()
    valid_exts = allowed_exts or ALLOWED_EXTENSIONS
    if ext not in valid_exts:
        raise AppException(
            status.HTTP_400_BAD_REQUEST,
            "INVALID_FILE_TYPE",
            f"Unsupported file extension '{ext}'. Allowed: {', '.join(sorted(valid_exts))}",
        )

    if content_type and content_type not in ALLOWED_MIME_TYPES and content_type != "application/octet-stream":
        raise AppException(
            status.HTTP_400_BAD_REQUEST,
            "INVALID_MIME_TYPE",
            f"Unsupported MIME type '{content_type}'",
        )

    magic = MAGIC_PREFIXES.get(ext)
    if magic and not data.startswith(magic):
        raise AppException(
            status.HTTP_400_BAD_REQUEST,
            "INVALID_FILE_SIGNATURE",
            f"File content does not match declared '{ext}' format",
        )

    if ext in {".txt", ".md"}:
        try:
            data.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise AppException(
                status.HTTP_400_BAD_REQUEST,
                "INVALID_TEXT_ENCODING",
                "Text files must be valid UTF-8 encoded",
            ) from exc


async def save_upload(
    file: UploadFile,
    organization_id: uuid.UUID,
    subfolder: str,
    allowed_exts: set[str] | None = None,
) -> Tuple[str, str, str, int, str, bytes]:
    """Validate and persist an uploaded file into tenant-scoped storage."""
    settings = get_settings()
    safe_name = sanitize_filename(file.filename or "upload.bin")
    data = await file.read()
    validate_file_content(safe_name, file.content_type or "", data, allowed_exts=allowed_exts)

    checksum = hashlib.sha256(data).hexdigest()
    ext = Path(safe_name).suffix.lower()
    storage_key = f"{organization_id}/{subfolder}/{uuid.uuid4().hex}{ext}"
    target_path = Path(settings.local_storage_dir) / storage_key
    target_path.parent.mkdir(parents=True, exist_ok=True)
    target_path.write_bytes(data)

    mime = file.content_type or "application/octet-stream"
    return safe_name, storage_key, mime, len(data), checksum, data


def read_stored_bytes(storage_key: str) -> bytes:
    """Read stored bytes safely within the storage root."""
    settings = get_settings()
    root = Path(settings.local_storage_dir).resolve()
    candidate = (root / storage_key).resolve()
    if root not in candidate.parents and candidate != root:
        raise AppException(status.HTTP_403_FORBIDDEN, "INVALID_STORAGE_PATH", "Invalid storage path")
    if not candidate.exists():
        raise AppException(status.HTTP_404_NOT_FOUND, "FILE_NOT_FOUND", "Stored file not found")
    return candidate.read_bytes()
