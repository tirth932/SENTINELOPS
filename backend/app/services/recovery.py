"""Decide what an interrupted run may do. The graph is not rerun from this module."""

from __future__ import annotations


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


def checkpoint_flags(snapshot: object, *, readable: bool) -> tuple[bool, bool]:
    """Return pending, finished. An unreadable checkpoint is not pending and not finished."""

    if not readable or snapshot is None:
        return False, False
    pending = bool(getattr(snapshot, "next", None))
    values = getattr(snapshot, "values", None) or {}
    finished = bool(values.get("report")) and not pending
    return pending, finished
