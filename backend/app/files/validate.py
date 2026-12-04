"""Allowlisted uploads. The filename and the browser MIME type are not trusted."""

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
_MEDIA = {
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
}
_SIGNATURE = {
    ".jpg": "jpeg",
    ".jpeg": "jpeg",
    ".png": "png",
    ".webp": "webp",
    ".pdf": "pdf",
    ".docx": "zip",
}


class UploadRejected(AppError):
    def __init__(self, message: str) -> None:
        super().__init__("invalid_upload", message, 400)


def safe_filename(name: str) -> str:
    base = (name or "upload").replace("\\", "/").split("/")[-1]
    cleaned = _NAME.sub("-", base).strip(".-")[:80]
    return cleaned or "upload"


def expected_media(filename: str) -> str | None:
    return _MEDIA.get(extension_of(filename))


def extension_of(name: str) -> str:
    suffix = "." + safe_filename(name).rsplit(".", 1)[-1].lower() if "." in safe_filename(name) else ""
    return suffix


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _looks_like_text(data: bytes) -> bool:
    if b"\x00" in data[:4096]:
        return False
    try:
        data.decode("utf-8")
    except UnicodeDecodeError:
        return False
    return True


def sniff(data: bytes) -> str:
    """Classify bytes. A renamed file cannot hide video or an executable."""

    if data.startswith(b"\xff\xd8\xff"):
        return "jpeg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if len(data) >= 12 and data.startswith(b"RIFF") and data[8:12] == b"WEBP":
        return "webp"
    if data.startswith(b"%PDF"):
        return "pdf"
    if data.startswith(b"PK\x03\x04"):
        return "zip"
    if data.startswith((b"MZ", b"\x7fELF")):
        return "executable"
    if len(data) >= 12 and data[4:8] == b"ftyp":
        return "mp4"
    if _looks_like_text(data):
        return "text"
    return "binary"


def validate_upload(filename: str, data: bytes, content_type: str | None = None) -> tuple[str, str]:
    del content_type
    if not data:
        raise UploadRejected("The file is empty.")
    if len(data) > MAX_BYTES:
        raise UploadRejected("Files must be 10 MB or smaller.")
    kind = sniff(data)
    if kind in {"mp4", "executable"}:
        raise UploadRejected("That file is not supported. Video and executable content are rejected.")
    ext = extension_of(filename)
    if ext not in ALLOWED:
        raise UploadRejected("That file type is not supported. Use an image, PDF, DOCX, log, CSV, JSON, YAML, or text file.")
    expected = _SIGNATURE.get(ext)
    if expected is not None and kind != expected:
        raise UploadRejected(f"The file content does not match a {ext} file.")
    if ext in TEXT_EXTENSIONS and kind != "text":
        raise UploadRejected("The text file is not valid UTF-8, or it contains unsupported binary content.")
    return ext, _MEDIA[ext]


def describe_upload(filename: str, data: bytes, content_type: str | None = None) -> dict[str, object]:
    ext, media = validate_upload(filename, data, content_type)
    return {
        "filename": safe_filename(filename),
        "extension": ext,
        "media_type": media,
        "size_bytes": len(data),
    }


def batch_rejections(files: list[tuple[str, bytes]]) -> list[dict[str, str]]:
    """Check every file. A rejection list means nothing may be stored or queued."""

    found: list[dict[str, str]] = []
    for name, data in files:
        try:
            describe_upload(name, data)
        except UploadRejected as exc:
            found.append({"filename": safe_filename(name), "code": exc.code, "message": exc.message})
    return found


async def read_upload(upload) -> bytes:
    """Stop once the file crosses the limit. Declared size is rejected before the read."""

    size = getattr(upload, "size", None)
    if isinstance(size, int) and size > MAX_BYTES:
        raise UploadRejected("Files must be 10 MB or smaller.")
    read = upload.read
    chunks: list[bytes] = []
    total = 0
    while True:
        block = await read(1024 * 1024)
        if not block:
            break
        total += len(block)
        if total > MAX_BYTES:
            raise UploadRejected("Files must be 10 MB or smaller.")
        chunks.append(block)
    return b"".join(chunks)
