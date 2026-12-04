"""Choose a graph input from the checkpoint and the rows stored for this run."""

from __future__ import annotations

import uuid

from langgraph.types import Command
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import AgentRun, ApprovalEvent, ApprovalRequest, IncidentEvent
from app.services.runs import _interrupt_payload, _paused


class ResumeMismatch(RuntimeError):
    """The checkpoint and the stored human input do not describe the same pause."""


async def follow_up_answer(session: AsyncSession, run_id: uuid.UUID) -> str | None:
    """The answer stored after the latest follow-up question. None when the person has not answered."""

    rows = list(
        (
            await session.scalars(
                select(IncidentEvent).where(IncidentEvent.run_id == run_id).order_by(IncidentEvent.seq)
            )
        ).all()
    )
    prompt = max((row.seq for row in rows if row.kind == "follow_up"), default=None)
    if prompt is None:
        return None
    answers = [row for row in rows if row.kind == "follow_up_answer" and row.seq > prompt]
    if not answers:
        return None
    if len(answers) > 1:
        raise ResumeMismatch("More than one follow-up answer is stored for the open question.")
    text = str((answers[0].payload or {}).get("text") or "").strip()
    if not text:
        raise ResumeMismatch("The stored follow-up answer is empty.")
    return text


async def approval_decision(session: AsyncSession, run_id: uuid.UUID) -> dict | None:
    """The newest approval that is no longer pending, with the comment stored on its event."""

    approval = await session.scalar(
        select(ApprovalRequest).where(ApprovalRequest.run_id == run_id).order_by(ApprovalRequest.created_at.desc())
    )
    if approval is None or approval.status == "pending":
        return None
    event = await session.scalar(
        select(ApprovalEvent).where(ApprovalEvent.request_id == approval.id).order_by(ApprovalEvent.created_at.desc())
    )
    return {"decision": approval.status, "comment": event.comment if event is not None else ""}


async def input_is_ready(session: AsyncSession, run: AgentRun) -> bool:
    if run.status == "awaiting_input":
        return await follow_up_answer(session, run.id) is not None
    if run.status == "awaiting_approval":
        return await approval_decision(session, run.id) is not None
    return False


async def claim_if_waiting(session: AsyncSession, run_id: uuid.UUID):
    """Claim a paused run only when its answer or decision is already stored."""

    from app.services.execution import claim_status

    run = await session.get(AgentRun, run_id, with_for_update=True)
    if run is None or not await input_is_ready(session, run):
        return None
    return await claim_status(session, run_id, run.status)


def choose_invocation(snapshot, answer: str | None, decision: dict | None, fresh_state):
    """Map one checkpoint and the stored human input to a graph argument. None continues recovery."""

    paused = _paused(snapshot)
    if paused:
        payload = _interrupt_payload(snapshot)
        kind = payload.get("kind")
        if kind == "follow_up":
            if not answer:
                raise ResumeMismatch("The checkpoint is waiting for a follow-up answer that is not stored.")
            return Command(resume={"kind": "follow_up", "answer": answer})
        if answer:
            raise ResumeMismatch("A follow-up answer is stored, but the checkpoint is not waiting for one.")
        if decision is None:
            raise ResumeMismatch("The checkpoint is waiting for an approval decision that is not stored.")
        if kind not in {None, "", "approval"} and "decision" not in payload:
            raise ResumeMismatch("The checkpoint interrupt does not match the stored approval.")
        return Command(resume={"decision": decision["decision"], "comment": decision["comment"]})
    values = getattr(snapshot, "values", None) or {}
    if not values:
        return fresh_state
    return None


async def invocation_for(run_id: str, snapshot, fresh_state):
    """Return the object LangGraph should receive. A mismatch raises instead of guessing."""

    from app.db import SessionLocal

    async with SessionLocal() as session:
        parsed = uuid.UUID(run_id)
        answer = await follow_up_answer(session, parsed)
        decision = await approval_decision(session, parsed)
    return choose_invocation(snapshot, answer, decision, fresh_state)
