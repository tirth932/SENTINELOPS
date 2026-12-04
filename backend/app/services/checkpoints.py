"""Refuse checkpoint writes when the task no longer owns the run."""

from __future__ import annotations

import uuid
from contextvars import ContextVar

from langgraph.checkpoint.base import BaseCheckpointSaver

claim_scope: ContextVar[tuple[uuid.UUID, uuid.UUID] | None] = ContextVar("claim_scope", default=None)


class CheckpointOwnershipError(RuntimeError):
    """This execution no longer owns the run, so the checkpoint was not written."""


class FencedSaver(BaseCheckpointSaver):
    """LangGraph saver that checks the claim token before every write."""

    def __init__(self, inner: BaseCheckpointSaver) -> None:
        super().__init__(serde=getattr(inner, "serde", None))
        self._inner = inner

    def get_next_version(self, current, channel):
        return self._inner.get_next_version(current, channel)

    def get_tuple(self, config):
        return self._inner.get_tuple(config)

    def list(self, config, *, filter=None, before=None, limit=None):
        return self._inner.list(config, filter=filter, before=before, limit=limit)

    def put(self, config, checkpoint, metadata, new_versions):
        if claim_scope.get() is not None:
            raise CheckpointOwnershipError("A claimed run cannot use the sync checkpoint writer.")
        return self._inner.put(config, checkpoint, metadata, new_versions)

    def put_writes(self, config, writes, task_id, task_path=""):
        if claim_scope.get() is not None:
            raise CheckpointOwnershipError("A claimed run cannot use the sync checkpoint writer.")
        return self._inner.put_writes(config, writes, task_id, task_path)

    async def aget_tuple(self, config):
        return await self._inner.aget_tuple(config)

    async def alist(self, config, *, filter=None, before=None, limit=None):
        async for item in self._inner.alist(config, filter=filter, before=before, limit=limit):
            yield item

    async def aput(self, config, checkpoint, metadata, new_versions):
        await assert_checkpoint_owner(config)
        return await self._inner.aput(config, checkpoint, metadata, new_versions)

    async def aput_writes(self, config, writes, task_id, task_path=""):
        await assert_checkpoint_owner(config)
        return await self._inner.aput_writes(config, writes, task_id, task_path)


async def assert_checkpoint_owner(config) -> None:
    """No active claim keeps the existing unscoped saver behavior."""

    scope = claim_scope.get()
    if scope is None:
        return
    run_id, token = scope
    thread_id = str(config["configurable"]["thread_id"])
    if thread_id != str(run_id):
        raise CheckpointOwnershipError("The checkpoint thread does not match the claimed run.")
    from app.db import SessionLocal
    from app.services.execution import require_claim

    async with SessionLocal() as session:
        owns = await require_claim(session, run_id, token)
        await session.rollback()
    if not owns:
        raise CheckpointOwnershipError("The claim no longer owns this run.")
