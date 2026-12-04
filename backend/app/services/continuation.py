"""Read-only eligibility for one continuation request. This module does not claim or execute."""

from __future__ import annotations

from datetime import datetime

from app.models import AgentRun, ApprovalRequest, Attachment, IncidentEvent


def _answer_pending(run: AgentRun, events: list[IncidentEvent]) -> bool:
    rows = [row for row in events if row.run_id == run.id]
    prompt = max((row.seq for row in rows if row.kind == "follow_up"), default=None)
    if prompt is None:
        return False
    return any(row.kind == "follow_up_answer" and row.seq > prompt for row in rows)


def _lease_expired(run: AgentRun, now: datetime) -> bool:
    return run.lease_until is None or run.lease_until < now


def needs_continuation(
    run: AgentRun | None,
    events: list[IncidentEvent],
    approval: ApprovalRequest | None,
    attachments: list[Attachment],
    now: datetime,
) -> bool:
    """True when one continuation request has something to claim. GET uses this and does no work."""

    if run is not None:
        if run.status == "queued":
            return True
        if run.status == "running" and _lease_expired(run, now):
            return True
        if run.status == "awaiting_input" and _answer_pending(run, events):
            return True
        if run.status == "awaiting_approval" and approval is not None and approval.status != "pending":
            return True
    for attachment in attachments:
        if attachment.status == "uploaded":
            return True
        if attachment.status == "processing" and (
            attachment.lease_until is None or attachment.lease_until < now
        ):
            return True
    return False
