"""Allowlisted uploads. Browser MIME types are not trusted."""

from __future__ import annotations

import hashlib
import re

from app.errors import AppError

MAX_BYTES = 10 * 1024 * 1024
TEXT_EXTENSIONS = {".txt", ".md", ".log", ".csv", ".json", ".yaml", ".yml"}
IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}
DOC_EXTENSIONS = {".pdf", ".docx"}
ALLOWED = TEXT_EXTENSIONS | IMAGE_EXTENSIONS | DOC_EXTENSIONS

_NAME = re.compile(r"[^A-Za-z0-9._-]+")


class UploadRejected(AppError):
    def __init__(self, message: str) -> None:
        super().__init__("invalid_upload", message, 400)


def safe_filename(name: str) -> str:
    base = (name or "upload").replace("\\", "/").split("/")[-1]
    cleaned = _NAME.sub("-", base).strip(".-")[:80]
    return cleaned or "upload"


def extension_of(name: str) -> str:
    suffix = "." + safe_filename(name).rsplit(".", 1)[-1].lower() if "." in safe_filename(name) else ""
    return suffix


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _looks_like_text(data: bytes) -> bool:
    if data.startswith((b"MZ", b"\x7fELF", b"PK\x03\x04")):
        return False
    if b"\x00" in data[:4096]:
        return False
    try:
        data.decode("utf-8")
    except UnicodeDecodeError:
        return False
    return True


def validate_upload(filename: str, data: bytes) -> tuple[str, str]:
    if not data:
        raise UploadRejected("The file is empty.")
    if len(data) > MAX_BYTES:
        raise UploadRejected("Files must be 10 MB or smaller.")
    ext = extension_of(filename)
    if ext not in ALLOWED:
        raise UploadRejected("That file type is not supported. Use an image, PDF, DOCX, log, CSV, JSON, YAML, or text file.")
    if ext in {".jpg", ".jpeg"} and not data.startswith(b"\xff\xd8\xff"):
        raise UploadRejected("The file does not match a JPEG signature.")
    if ext == ".png" and not data.startswith(b"\x89PNG\r\n\x1a\n"):
        raise UploadRejected("The file does not match a PNG signature.")
    if ext == ".webp" and not (data.startswith(b"RIFF") and data[8:12] == b"WEBP"):
        raise UploadRejected("The file does not match a WEBP signature.")
    if ext == ".pdf" and not data.startswith(b"%PDF"):
        raise UploadRejected("The file does not match a PDF signature.")
    if ext == ".docx" and not data.startswith(b"PK\x03\x04"):
        raise UploadRejected("The file does not match a DOCX signature.")
    if ext in TEXT_EXTENSIONS and not _looks_like_text(data):
        raise UploadRejected("The text file is not valid UTF-8, or it looks like a binary.")
    media = {
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".png": "image/png",
        ".webp": "image/webp",
        ".pdf": "application/pdf",
        ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        ".json": "application/json",
        ".csv": "text/csv",
        ".yaml": "application/yaml",
        ".yml": "application/yaml",
        ".log": "text/plain",
        ".txt": "text/plain",
        ".md": "text/markdown",
    }[ext]
    return ext, media
