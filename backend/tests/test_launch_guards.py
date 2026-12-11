"""Guards for open investigations, evidence identity, and a rejected enqueue."""

from __future__ import annotations

import uuid
from types import SimpleNamespace

import pytest

from app.api.v1.routes import _enqueue
from app.errors import UnavailableError
from app.services.runs import dedupe_evidence, investigation_is_open
from app.services.uploads import attachment_evidence_clause, upload_evidence_key


def test_open_investigation_blocks_only_unfinished_work():
    for status in ("queued", "running", "awaiting_input", "awaiting_approval"):
        assert investigation_is_open(status)
    for status in (
        "needs_evidence",
        "root_cause_identified",
        "awaiting_configuration",
        "completed",
        "failed",
        "cancelled",
        "partially_completed",
    ):
        assert not investigation_is_open(status)


def test_dedupe_keeps_the_last_copy_of_an_evidence_id():
    rows = dedupe_evidence(
        [
            {"id": "ev-1", "content": "first"},
            {"id": "ev-2", "content": "other"},
            {"id": "ev-1", "content": "second"},
            {"content": "no id"},
        ]
    )
    assert [item["id"] for item in rows] == ["ev-1", "ev-2"]
    assert rows[0]["content"] == "second"


def test_upload_evidence_key_is_the_attachment_id_and_fits_the_column():
    attachment_id = uuid.uuid4()
    other = uuid.uuid4()
    key = upload_evidence_key(attachment_id, 1)
    assert key == f"ev-{attachment_id}-1"
    assert len(key) <= 80
    assert str(other) not in key


def test_attachment_delete_does_not_match_another_files_prefix():
    from sqlalchemy.dialects import postgresql

    attachment_id = uuid.uuid4()
    other_id = uuid.uuid4()
    compiled = attachment_evidence_clause(attachment_id).compile(
        dialect=postgresql.dialect(), compile_kwargs={"literal_binds": True}
    )
    clause = str(compiled)
    assert str(attachment_id) in clause
    assert str(other_id) not in clause
    assert "abcdef0123" not in clause


class _Pool:
    def __init__(self, result):
        self.result = result

    async def enqueue_job(self, *args, **kwargs):
        del args, kwargs
        return self.result


def _request(pool):
    return SimpleNamespace(app=SimpleNamespace(state=SimpleNamespace(arq=pool)))


@pytest.mark.asyncio
async def test_rejected_run_enqueue_is_an_error():
    with pytest.raises(UnavailableError):
        await _enqueue(_request(_Pool(None)), "run_investigation", str(uuid.uuid4()))


@pytest.mark.asyncio
async def test_duplicate_attachment_job_id_is_already_queued():
    await _enqueue(_request(_Pool(None)), "process_attachment", str(uuid.uuid4()))


@pytest.mark.asyncio
async def test_multipart_upload_stays_uploaded_when_enqueue_fails(monkeypatch):
    from datetime import UTC, datetime

    from app.api.v1.routes import upload_attachment
    from app.services.continuation import needs_continuation

    attachment = SimpleNamespace(
        id=uuid.uuid4(),
        object_key="org/incident/notes.txt",
        filename="notes.txt",
        status="uploaded",
        media_type="text/plain",
        size_bytes=4,
    )
    session = SimpleNamespace(committed=False, rolled_back=False)

    async def commit():
        session.committed = True

    async def rollback():
        session.rolled_back = True

    session.commit = commit
    session.rollback = rollback

    async def read_upload(file):
        del file
        return b"note"

    async def store_upload(*args, **kwargs):
        del args, kwargs
        return attachment

    async def limit(*args, **kwargs):
        del args, kwargs

    async def incident(*args, **kwargs):
        del args, kwargs
        return SimpleNamespace(id=uuid.uuid4())

    async def enqueue(*args, **kwargs):
        del args, kwargs
        raise UnavailableError("The job queue is unavailable.")

    monkeypatch.setattr("app.files.validate.read_upload", read_upload)
    monkeypatch.setattr("app.services.uploads.store_upload", store_upload)
    monkeypatch.setattr("app.api.v1.routes._limit_investigation", limit)
    monkeypatch.setattr("app.api.v1.routes._incident_or_404", incident)
    monkeypatch.setattr("app.api.v1.routes._enqueue", enqueue)

    body = await upload_attachment(
        uuid.uuid4(),
        _request(None),
        SimpleNamespace(filename="notes.txt"),
        SimpleNamespace(user=SimpleNamespace(id=uuid.uuid4())),
        session,
    )

    assert session.committed is True
    assert session.rolled_back is False
    assert attachment.status == "uploaded"
    assert body["status"] == "uploaded"
    assert body["id"] == str(attachment.id)
    assert needs_continuation(None, [], None, [attachment], datetime.now(UTC)) is True
