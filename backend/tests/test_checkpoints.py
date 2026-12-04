"""A stale claim cannot advance a LangGraph checkpoint."""

from __future__ import annotations

import asyncio
import uuid

import pytest

from app.services.checkpoints import CheckpointOwnershipError, FencedSaver, claim_scope


class _Inner:
    def __init__(self) -> None:
        self.writes = 0

    async def aput(self, config, checkpoint, metadata, new_versions):
        self.writes += 1
        return {"configurable": {"thread_id": config["configurable"]["thread_id"]}}

    async def aput_writes(self, config, writes, task_id, task_path=""):
        self.writes += 1

    def put(self, config, checkpoint, metadata, new_versions):
        self.writes += 1

    def put_writes(self, config, writes, task_id, task_path=""):
        self.writes += 1


def _config(run_id: uuid.UUID) -> dict:
    return {"configurable": {"thread_id": str(run_id)}}


@pytest.mark.asyncio
async def test_stale_claim_does_not_write_a_checkpoint(monkeypatch):
    run_id = uuid.uuid4()
    current = uuid.uuid4()
    stale = uuid.uuid4()
    owner = {"token": current}

    async def require_claim(session, claimed_id, token):
        del session, claimed_id
        return token == owner["token"]

    monkeypatch.setattr("app.services.execution.require_claim", require_claim)
    inner = _Inner()
    saver = FencedSaver(inner)

    async def write(token):
        claim_scope.set((run_id, token))
        try:
            await saver.aput(_config(run_id), {}, {}, {})
            await saver.aput_writes(_config(run_id), [], "task")
        finally:
            claim_scope.set(None)

    await write(current)
    assert inner.writes == 2
    with pytest.raises(CheckpointOwnershipError):
        await write(stale)
    assert inner.writes == 2


@pytest.mark.asyncio
async def test_concurrent_stale_writer_loses(monkeypatch):
    run_id = uuid.uuid4()
    current = uuid.uuid4()
    owner = {"token": current}

    async def require_claim(session, claimed_id, token):
        del session, claimed_id
        await asyncio.sleep(0)
        return token == owner["token"]

    monkeypatch.setattr("app.services.execution.require_claim", require_claim)
    inner = _Inner()
    saver = FencedSaver(inner)

    async def attempt(token):
        claim_scope.set((run_id, token))
        try:
            await saver.aput(_config(run_id), {}, {}, {})
            return "wrote"
        except CheckpointOwnershipError:
            return "rejected"
        finally:
            claim_scope.set(None)

    owner["token"] = uuid.uuid4()
    results = await asyncio.gather(attempt(current), attempt(owner["token"]))
    assert sorted(results) == ["rejected", "wrote"]
    assert inner.writes == 1


@pytest.mark.asyncio
async def test_checkpoint_thread_must_match_the_claim():
    run_id = uuid.uuid4()
    claim_scope.set((run_id, uuid.uuid4()))
    saver = FencedSaver(_Inner())
    try:
        with pytest.raises(CheckpointOwnershipError, match="thread"):
            await saver.aput(_config(uuid.uuid4()), {}, {}, {})
    finally:
        claim_scope.set(None)


def test_sync_writer_is_refused_while_a_claim_is_active():
    saver = FencedSaver(_Inner())
    claim_scope.set((uuid.uuid4(), uuid.uuid4()))
    try:
        with pytest.raises(CheckpointOwnershipError):
            saver.put({"configurable": {"thread_id": "x"}}, {}, {}, {})
        assert saver._inner.writes == 0
    finally:
        claim_scope.set(None)
