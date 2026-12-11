"""Persist an upload, then extract it on the worker."""

from __future__ import annotations

import time
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, or_, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.errors import ConflictError
from app.files.extract import extract
from app.files.validate import extension_of, safe_filename, sha256, validate_upload
from app.models import AgentRun, Attachment, EvidenceRecord, ExtractionJob, Incident, IncidentEvent
from app.services.runs import append_event
from app.storage import get_storage


def direct_object_key(org_id: uuid.UUID, incident_id: uuid.UUID, intent_id: uuid.UUID, filename: str) -> str:
    """Server-chosen key. Callers never accept a key from the browser."""

    from app.storage import reject_unsafe_key

    key = f"orgs/{org_id}/incidents/{incident_id}/{intent_id}/{safe_filename(filename)}"
    reject_unsafe_key(key)
    if not key.startswith(f"orgs/{org_id}/") or ".." in key.split("/"):
        raise ValueError("Unsafe object key.")
    return key


def upload_evidence_key(attachment_id: uuid.UUID, index: int) -> str:
    """Key unique to one attachment. The old 10-character hash prefix is not unique."""

    key = f"ev-{attachment_id}-{index}"
    if len(key) > 80:
        raise ValueError("evidence key exceeds the evidence_key column")
    return key


def attachment_evidence_clause(attachment_id: uuid.UUID):
    """Match this attachment's rows, including a run copy that kept the attachment id."""

    token = str(attachment_id)
    return or_(
        EvidenceRecord.attributes["attachment_id"].astext == token,
        EvidenceRecord.evidence_key.like(f"ev-{token}-%"),
    )


def _observed_at(value: object) -> datetime | None:
    if not value or not isinstance(value, str):
        return None
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return None
    return parsed


async def store_upload(
    session: AsyncSession,
    *,
    incident: Incident,
    filename: str,
    data: bytes,
    user_id: uuid.UUID | None,
) -> Attachment:
    ext, media = validate_upload(filename, data)
    digest = sha256(data)
    existing = await session.scalar(
        select(Attachment).where(Attachment.incident_id == incident.id, Attachment.sha256 == digest)
    )
    if existing is not None:
        return existing
    if ext in {".jpg", ".jpeg", ".png", ".webp"}:
        from app.files.extract import reencode_image

        data = reencode_image(data, ext)
        digest = sha256(data)
        existing = await session.scalar(
            select(Attachment).where(Attachment.incident_id == incident.id, Attachment.sha256 == digest)
        )
        if existing is not None:
            return existing
    attachment = Attachment(
        org_id=incident.org_id,
        incident_id=incident.id,
        object_key="pending",
        filename=safe_filename(filename),
        media_type=media,
        size_bytes=len(data),
        sha256=digest,
        status="uploaded",
        created_by=user_id,
    )
    session.add(attachment)
    await session.flush()
    key = f"{incident.org_id}/{incident.id}/{attachment.id}{ext}"
    written = False
    try:
        get_storage().put(key, data)
        written = True
        attachment.object_key = key
        session.add(ExtractionJob(attachment_id=attachment.id, status="pending"))
        await append_event(
            session,
            org_id=incident.org_id,
            incident_id=incident.id,
            run_id=None,
            kind="upload",
            message=f"Uploaded {attachment.filename}.",
            payload={"attachment_id": str(attachment.id), "status": "uploaded"},
            redis=None,
        )
    except Exception:
        if written:
            get_storage().delete(key)
        raise
    return attachment


async def discard_unstarted_incident(session: AsyncSession, incident: Incident) -> None:
    """Remove an incident that never started. A started run is left in place."""

    started = await session.scalar(select(AgentRun.id).where(AgentRun.incident_id == incident.id))
    if started is not None:
        raise ConflictError("An investigation that has already started cannot be discarded.")
    attachments = list(await session.scalars(select(Attachment).where(Attachment.incident_id == incident.id)))
    storage = get_storage()
    for attachment in attachments:
        if attachment.object_key and attachment.object_key != "pending":
            storage.delete(attachment.object_key)
    attachment_ids = [attachment.id for attachment in attachments]
    if attachment_ids:
        await session.execute(delete(ExtractionJob).where(ExtractionJob.attachment_id.in_(attachment_ids)))
    await session.execute(delete(Attachment).where(Attachment.incident_id == incident.id))
    await session.execute(delete(EvidenceRecord).where(EvidenceRecord.incident_id == incident.id))
    await session.execute(delete(IncidentEvent).where(IncidentEvent.incident_id == incident.id))
    await session.delete(incident)


async def extract_attachment(attachment_id: str, redis=None) -> str:
    """Claim the attachment, then extract. A missed lock does not claim it."""

    return await execute_claimed_attachment(attachment_id, redis=redis)


async def _attachment_fence(session: AsyncSession, attachment_id: uuid.UUID, token: uuid.UUID | None) -> bool:
    if token is None:
        return True
    result = await session.execute(
        text(
            """
            UPDATE attachments
            SET claim_token = :token
            WHERE id = :id
              AND claim_token = :token
            RETURNING id
            """
        ),
        {"id": attachment_id, "token": token},
    )
    if result.first() is None:
        await session.rollback()
        return False
    return True


async def _claim_attachment(session: AsyncSession, attachment_id: uuid.UUID, expired: bool) -> uuid.UUID | None:
    token = uuid.uuid4()
    now = datetime.now(UTC)
    lease = now + timedelta(seconds=45)
    if expired:
        statement = """
            UPDATE attachments
            SET claim_token = :token,
                lease_until = :lease_until
            WHERE id = :id
              AND status = 'processing'
              AND (lease_until IS NULL OR lease_until < :now)
            RETURNING claim_token
        """
    else:
        statement = """
            UPDATE attachments
            SET status = 'processing',
                claim_token = :token,
                lease_until = :lease_until
            WHERE id = :id
              AND status = 'uploaded'
              AND claim_token IS NULL
            RETURNING claim_token
        """
    result = await session.execute(
        text(statement),
        {"id": attachment_id, "token": token, "lease_until": lease, "now": now},
    )
    if result.first() is None:
        return None
    await session.commit()
    return token


async def heartbeat_attachment(session: AsyncSession, attachment_id: uuid.UUID, token: uuid.UUID) -> bool:
    now = datetime.now(UTC)
    result = await session.execute(
        text(
            """
            UPDATE attachments
            SET lease_until = :lease_until
            WHERE id = :id
              AND claim_token = :token
            RETURNING id
            """
        ),
        {"id": attachment_id, "token": token, "lease_until": now + timedelta(seconds=45)},
    )
    if result.first() is None:
        await session.rollback()
        return False
    await session.commit()
    return True


async def execute_claimed_attachment(attachment_id: str, redis=None) -> str:
    """Non-blocking advisory lock in the existing bigint namespace, then one claim."""

    import asyncio

    from app.config import get_settings
    from app.db import SessionLocal
    from app.services.locks import DirectAdvisory
    from app.services.recovery import advisory_key

    parsed = uuid.UUID(attachment_id)
    lock_key = advisory_key(parsed)
    guard = DirectAdvisory(get_settings().database_url)
    await guard.connect()
    acquired = False
    beat: asyncio.Task | None = None
    try:
        acquired = await guard.try_lock_bigint(lock_key)
        if not acquired:
            return "contended"
        async with SessionLocal() as session:
            try:
                token = await _claim_attachment(session, parsed, expired=False)
                if token is None:
                    token = await _claim_attachment(session, parsed, expired=True)
                if token is None:
                    return "not_claimed"
                lost = asyncio.Event()

                async def pulse() -> None:
                    while not lost.is_set():
                        await asyncio.sleep(15)
                        if lost.is_set():
                            return
                        async with SessionLocal() as beat_session:
                            if not await heartbeat_attachment(beat_session, parsed, token):
                                lost.set()
                                return

                beat = asyncio.create_task(pulse())
                attachment = await session.get(Attachment, parsed)
                if attachment is None:
                    return "not_claimed"
                work = asyncio.create_task(_extract_locked(session, attachment, attachment_id, redis, token))
                lost_wait = asyncio.create_task(lost.wait())
                try:
                    await asyncio.wait({work, lost_wait}, return_when=asyncio.FIRST_COMPLETED)
                finally:
                    lost_wait.cancel()
                if lost.is_set() and not work.done():
                    work.cancel()
                    try:
                        await work
                    except asyncio.CancelledError:
                        pass
                    return "lost"
                await work
                return "finished"
            finally:
                if beat is not None:
                    beat.cancel()
                    try:
                        await beat
                    except asyncio.CancelledError:
                        pass
                if acquired:
                    await guard.unlock_bigint(lock_key)
    finally:
        await guard.aclose()


async def _extract_locked(
    session: AsyncSession,
    attachment: Attachment,
    attachment_id: str,
    redis,
    token: uuid.UUID | None = None,
) -> None:
        job = await session.scalar(
            select(ExtractionJob).where(ExtractionJob.attachment_id == attachment.id).order_by(ExtractionJob.created_at.desc())
        )
        attachment.status = "processing"
        if job is not None:
            job.status = "processing"
        await session.commit()
        started = time.perf_counter()
        try:
            if not get_storage().exists(attachment.object_key):
                raise FileNotFoundError(attachment.object_key)
            data = get_storage().get(attachment.object_key)
            # Serialize extracts for one incident. Two files otherwise deadlock on the incident row.
            await session.scalar(select(Incident.id).where(Incident.id == attachment.incident_id).with_for_update())
            await session.execute(
                delete(EvidenceRecord).where(
                    EvidenceRecord.incident_id == attachment.incident_id,
                    attachment_evidence_clause(attachment.id),
                )
            )
            fragments, injection = extract(attachment.filename, data)
            ext = extension_of(attachment.filename)
            for index, fragment in enumerate(fragments, start=1):
                source_ref = str(fragment["source_ref"])[:200]
                content = fragment["content"]
                if fragment["source_type"] == "image":
                    source_ref = attachment.object_key
                    content = (
                        "Untrusted image attachment. A visual observation is not a root cause by itself."
                    )
                source_type = fragment["source_type"]
                if ext == ".log" and source_type == "document":
                    source_type = "log"
                attributes = dict(fragment.get("attributes") or {})
                attributes["untrusted"] = True
                attributes["attachment_id"] = str(attachment.id)
                attributes["injection"] = bool(injection or fragment.get("injection"))
                attributes["filename"] = attachment.filename
                session.add(
                    EvidenceRecord(
                        org_id=attachment.org_id,
                        incident_id=attachment.incident_id,
                        evidence_key=upload_evidence_key(attachment.id, index),
                        source_type=source_type,
                        source_ref=source_ref,
                        observed_at=_observed_at(fragment.get("observed_at")),
                        content=content,
                        service_key=str(fragment.get("service") or "")[:80],
                        verification_status="unverified",
                        simulated=False,
                        attributes=attributes,
                    )
                )
            attachment.status = "ready"
            if job is not None:
                job.status = "ready"
                job.finished_at = datetime.now(UTC)
            if not await _attachment_fence(session, attachment.id, token):
                return
            await append_event(
                session,
                org_id=attachment.org_id,
                incident_id=attachment.incident_id,
                run_id=None,
                kind="extraction_ready",
                message=f"Extracted {attachment.filename}.",
                payload={"attachment_id": str(attachment.id), "injection_detected": injection},
                redis=redis,
            )
            await session.commit()
            from app.logging import log

            log.info(
                "stage",
                stage="extract",
                duration_ms=round((time.perf_counter() - started) * 1000, 3),
                outcome="ok",
            )
        except Exception as exc:
            from app.logging import log
            from app.metrics import record_extraction_failure

            record_extraction_failure()
            log.error(
                "extraction_failed",
                error_category="storage",
                error_type=exc.__class__.__name__,
                duration_ms=round((time.perf_counter() - started) * 1000, 3),
                outcome="error",
            )
            await session.rollback()
            failed = await session.get(Attachment, uuid.UUID(attachment_id))
            if failed is None:
                return
            job = await session.scalar(
                select(ExtractionJob).where(ExtractionJob.attachment_id == failed.id).order_by(ExtractionJob.created_at.desc())
            )
            failed.status = "failed"
            failed.error = exc.__class__.__name__
            if job is not None:
                job.status = "failed"
                job.detail = exc.__class__.__name__
                job.finished_at = datetime.now(UTC)
            if not await _attachment_fence(session, failed.id, token):
                return
            await session.commit()
