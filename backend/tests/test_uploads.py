"""Upload bytes are sniffed. A rejection stores nothing and queues nothing."""

from __future__ import annotations

import time
import uuid
from types import SimpleNamespace

import pytest

from app.files.validate import (
    MAX_BYTES,
    UploadRejected,
    batch_rejections,
    describe_upload,
    read_upload,
    validate_upload,
)
from app.services.uploads import store_upload

JPEG = b"\xff\xd8\xff" + b"\x00" * 16
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 8
WEBP = b"RIFF" + b"\x00\x00\x00\x00" + b"WEBP" + b"data"
PDF = b"%PDF-1.4\n1 0 obj\n"
DOCX = b"PK\x03\x04" + b"\x00" * 8
MP4 = b"\x00\x00\x00\x18ftypisom\x00\x00\x00\x00"
EXE = b"MZ\x90\x00" + b"\x00" * 8
ELF = b"\x7fELF" + b"\x00" * 8
LOG = b"2026-04-12T12:00:00Z ERROR checkout redis connection refused\n"
JSON_BODY = b'{"service": "checkout", "status": "error"}\n'
CSV_BODY = b"time,status\n2026-04-12T12:00:00Z,500\n"


def test_supported_text_structured_and_image_bytes_pass():
    assert validate_upload("app.log", LOG, "video/mp4")[0] == ".log"
    assert validate_upload("notes.txt", b"plain text\n")[1] == "text/plain"
    assert validate_upload("metrics.json", JSON_BODY, "application/octet-stream")[1] == "application/json"
    assert validate_upload("table.csv", CSV_BODY)[1] == "text/csv"
    assert validate_upload("photo.jpg", JPEG, "text/plain")[1] == "image/jpeg"
    assert validate_upload("shot.png", PNG)[1] == "image/png"
    assert validate_upload("shot.webp", WEBP)[1] == "image/webp"
    assert validate_upload("note.pdf", PDF)[1] == "application/pdf"
    assert validate_upload("note.docx", DOCX)[1].endswith("wordprocessingml.document")


def test_mp4_and_renamed_binaries_are_rejected():
    with pytest.raises(UploadRejected, match="not supported"):
        validate_upload("clip.mp4", MP4, "video/mp4")
    with pytest.raises(UploadRejected, match="not supported"):
        validate_upload("clip.log", MP4, "text/plain")
    with pytest.raises(UploadRejected, match="not supported"):
        validate_upload("clip.jpg", MP4, "image/jpeg")
    with pytest.raises(UploadRejected, match="not supported"):
        validate_upload("payload.log", EXE, "text/plain")
    with pytest.raises(UploadRejected, match="not supported"):
        validate_upload("payload.log", ELF)


def test_a_jpeg_renamed_as_a_log_is_rejected():
    with pytest.raises(UploadRejected, match="unsupported binary"):
        validate_upload("photo.log", JPEG, "image/jpeg")


def test_a_valid_log_is_accepted_when_the_browser_says_mp4():
    described = describe_upload("checkout.log", LOG, "video/mp4")
    assert described["media_type"] == "text/plain"
    assert described["extension"] == ".log"


def test_a_mixed_batch_reports_only_the_invalid_file():
    rejected = batch_rejections([("ok.log", LOG), ("clip.mp4", MP4), ("photo.jpg", JPEG)])
    assert [item["filename"] for item in rejected] == ["clip.mp4"]
    assert rejected[0]["code"] == "invalid_upload"


def test_an_oversized_declared_file_is_rejected_before_reading():
    class Upload:
        size = MAX_BYTES + 1

        async def read(self, count: int = -1) -> bytes:
            raise AssertionError("the body was read")

    with pytest.raises(UploadRejected, match="10 MB"):
        import asyncio

        asyncio.run(read_upload(Upload()))


def test_a_stream_stops_at_the_size_cap():
    class Upload:
        size = None

        def __init__(self) -> None:
            self.sent = False

        async def read(self, count: int = -1) -> bytes:
            if self.sent:
                return b""
            self.sent = True
            return b"x" * (MAX_BYTES + 1)

    import asyncio

    with pytest.raises(UploadRejected, match="10 MB"):
        asyncio.run(read_upload(Upload()))


def test_upload_checks_stay_cheap():
    started = time.perf_counter()
    describe_upload("app.log", LOG)
    text_seconds = time.perf_counter() - started
    started = time.perf_counter()
    with pytest.raises(UploadRejected):
        describe_upload("clip.mp4", MP4)
    reject_seconds = time.perf_counter() - started
    near = b"2026-04-12T12:00:00Z INFO checkout ok\n" + b"x" * (MAX_BYTES - 40)
    started = time.perf_counter()
    describe_upload("near.log", near[:MAX_BYTES])
    near_seconds = time.perf_counter() - started
    assert text_seconds < 1
    assert reject_seconds < 1
    assert near_seconds < 2
    assert text_seconds <= near_seconds or near_seconds < 1


@pytest.mark.asyncio
async def test_a_rejected_upload_does_not_touch_the_session_or_storage(monkeypatch):
    class Session:
        def add(self, obj: object) -> None:
            raise AssertionError(obj)

        async def scalar(self, statement: object) -> None:
            raise AssertionError(statement)

    def fail_storage():
        raise AssertionError("storage")

    monkeypatch.setattr("app.services.uploads.get_storage", fail_storage)
    incident = SimpleNamespace(id=uuid.uuid4(), org_id=uuid.uuid4())
    with pytest.raises(UploadRejected):
        await store_upload(Session(), incident=incident, filename="clip.mp4", data=MP4, user_id=None)


@pytest.mark.integration
@pytest.mark.asyncio
async def test_rejected_http_upload_leaves_no_attachment_or_job(monkeypatch):
    from httpx import ASGITransport, AsyncClient
    from sqlalchemy import func, select
    from sqlalchemy.exc import OperationalError

    from app.db import SessionLocal, engine
    from app.main import app
    from app.models import User
    from tests.test_tenants import _headers, _wipe

    await engine.dispose()
    try:
        async with SessionLocal() as session:
            await session.execute(select(func.count()).select_from(User))
    except (OSError, OperationalError) as exc:
        pytest.skip(f"Postgres is not reachable ({exc.__class__.__name__})")

    queued: list[str] = []

    async def capture(request, name, *args):
        queued.append(name)

    monkeypatch.setattr("app.api.v1.routes._enqueue", capture)
    stamp = uuid.uuid4().hex[:8]
    users: list[str] = []
    async with app.router.lifespan_context(app):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            registered = await client.post(
                "/api/v1/auth/register",
                json={"email": f"upload-{stamp}@example.com", "name": "Upload", "password": "Upload-Boundary-2026"},
            )
            assert registered.status_code == 201, registered.text
            users.append(registered.json()["user"]["id"])
            headers = _headers(registered.json(), client.cookies)
            checked = await client.post(
                "/api/v1/uploads/check",
                files={"file": ("clip.mp4", MP4, "video/mp4")},
                headers=headers,
            )
            assert checked.status_code == 400, checked.text
            assert checked.json()["error"]["code"] == "invalid_upload"
            created = await client.post(
                "/api/v1/incidents",
                json={"title": "Rejected file", "description": "The video must not become an attachment."},
                headers=headers,
            )
            assert created.status_code == 201, created.text
            incident_id = created.json()["id"]
            uploaded = await client.post(
                f"/api/v1/incidents/{incident_id}/attachments",
                files={"file": ("clip.mp4", MP4, "video/mp4")},
                headers=headers,
            )
            assert uploaded.status_code == 400, uploaded.text
            detail = await client.get(f"/api/v1/incidents/{incident_id}", headers=headers)
            assert detail.status_code == 200, detail.text
            assert detail.json()["attachments"] == []
            assert queued == []
            discarded = await client.delete(f"/api/v1/incidents/{incident_id}", headers=headers)
            assert discarded.status_code == 204, discarded.text
    for user_id in users:
        await _wipe(user_id)
