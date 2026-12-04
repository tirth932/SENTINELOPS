"""Persist an upload, then extract it on the worker."""

from __future__ import annotations

import time
import uuid
from datetime import UTC, datetime

from sqlalchemy import delete, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.errors import ConflictError
from app.files.extract import extract
from app.files.validate import extension_of, safe_filename, sha256, validate_upload
from app.models import AgentRun, Attachment, EvidenceRecord, ExtractionJob, Incident, IncidentEvent
from app.services.runs import append_event
from app.storage import get_storage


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


async def extract_attachment(attachment_id: str, redis=None) -> None:
    from app.db import SessionLocal
    from app.services.recovery import advisory_key

    parsed = uuid.UUID(attachment_id)
    # Take the advisory lock before any row lock. The lock is held across the
    # commit inside extraction, so the opposite order deadlocks a second extract.
    lock_key = advisory_key(parsed)
    async with SessionLocal() as session:
        await session.execute(text("SELECT pg_advisory_lock(:key)"), {"key": lock_key})
        try:
            attachment = await session.scalar(
                select(Attachment).where(Attachment.id == parsed).with_for_update()
            )
            if attachment is None or attachment.status == "ready":
                return
            await _extract_locked(session, attachment, attachment_id, redis)
        finally:
            await session.execute(text("SELECT pg_advisory_unlock(:key)"), {"key": lock_key})


async def _extract_locked(session: AsyncSession, attachment: Attachment, attachment_id: str, redis) -> None:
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
                    EvidenceRecord.evidence_key.like(f"ev-{attachment.sha256[:10]}-%"),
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
                        evidence_key=f"ev-{attachment.sha256[:10]}-{index}",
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
            await session.commit()
