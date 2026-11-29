"""Persist an upload, then extract it on the worker."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.files.extract import extract
from app.files.validate import extension_of, safe_filename, sha256, validate_upload
from app.models import Attachment, EvidenceRecord, ExtractionJob, Incident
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
        parsed = parsed.replace(tzinfo=UTC)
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


async def extract_attachment(attachment_id: str, redis=None) -> None:
    from app.db import SessionLocal

    async with SessionLocal() as session:
        attachment = await session.get(Attachment, uuid.UUID(attachment_id))
        if attachment is None or attachment.status == "ready":
            return
        job = await session.scalar(
            select(ExtractionJob).where(ExtractionJob.attachment_id == attachment.id).order_by(ExtractionJob.created_at.desc())
        )
        attachment.status = "processing"
        if job is not None:
            job.status = "processing"
        await session.commit()
        try:
            if not get_storage().exists(attachment.object_key):
                raise FileNotFoundError(attachment.object_key)
            data = get_storage().get(attachment.object_key)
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
        except Exception as exc:
            from app.logging import log

            log.error("extraction_failed", error_category="storage", error_type=exc.__class__.__name__)
            attachment.status = "failed"
            attachment.error = exc.__class__.__name__
            if job is not None:
                job.status = "failed"
                job.detail = exc.__class__.__name__
                job.finished_at = datetime.now(UTC)
            await session.commit()
