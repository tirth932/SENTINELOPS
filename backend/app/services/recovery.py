"""Decide what an interrupted run may do. The graph is not rerun from this module."""

from __future__ import annotations

import uuid


def decide_recovery(
    *,
    has_report: bool,
    checkpoint_pending: bool,
    checkpoint_finished: bool,
    interrupted: bool,
    stale: bool,
    resume_count: int,
) -> str:
    """Return leave, keep_report, resume, or cancel.

    A run that is still inside its timeout and was not marked interrupted is left alone.
    A stored report is never rebuilt. A checkpoint is resumed at most once.
    """

    if not interrupted and not stale:
        return "leave"
    if has_report or checkpoint_finished:
        return "keep_report"
    if checkpoint_pending and resume_count < 1:
        return "resume"
    return "cancel"


def advisory_key(attachment_id: uuid.UUID | str) -> int:
    """Signed bigint lock id. The age of the row is not part of the key."""

    value = uuid.UUID(str(attachment_id)).int >> 64
    if value >= 1 << 63:
        value -= 1 << 64
    return value


def attachment_needs_requeue(*, status: str, worker_holds_lock: bool) -> bool:
    """Return whether startup should enqueue this attachment again.

    A live extract holds the advisory lock, so a young processing row is left alone.
    A processing row with no lock means the worker died. Age is not a reason to skip it.
    An uploaded row may have lost its Redis job. The enqueue uses a stable job id.
    """

    if status == "uploaded":
        return True
    if status == "processing":
        return not worker_holds_lock
    return False


def checkpoint_flags(snapshot: object, *, readable: bool) -> tuple[bool, bool]:
    """Return pending, finished. An unreadable checkpoint is not pending and not finished."""

    if not readable or snapshot is None:
        return False, False
    pending = bool(getattr(snapshot, "next", None))
    values = getattr(snapshot, "values", None) or {}
    finished = bool(values.get("report")) and not pending
    return pending, finished
