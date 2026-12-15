"""Hosted continuation must not keep the only production connection during the graph."""

from __future__ import annotations

import asyncio
import uuid
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest
from httpx import ASGITransport, AsyncClient

from app.main import app


class _Pool:
    def __init__(self) -> None:
        self.sem = asyncio.Semaphore(1)
        self.checked_out = 0
        self.peak = 0
        self.timeouts = 0
        self.events: list[str] = []


class _Session:
    def __init__(self, pool: _Pool, world: SimpleNamespace) -> None:
        self.pool = pool
        self.world = world
        self._lookups = 0
        self._held = False

    async def __aenter__(self) -> _Session:
        try:
            await asyncio.wait_for(self.pool.sem.acquire(), 0.2)
        except TimeoutError:
            self.pool.timeouts += 1
            raise
        self._held = True
        self.pool.checked_out += 1
        self.pool.peak = max(self.pool.peak, self.pool.checked_out)
        self.pool.events.append("open")
        return self

    def _release(self, event: str) -> None:
        if not self._held:
            return
        self._held = False
        self.pool.checked_out -= 1
        self.pool.events.append(event)
        self.pool.sem.release()

    async def rollback(self) -> None:
        self._release("release")

    async def __aexit__(self, *_exc: object) -> bool:
        self._release("close")
        return False

    async def scalar(self, _stmt: object) -> object | None:
        self._lookups += 1
        if self._lookups == 1:
            return self.world.stored
        if self._lookups == 2:
            return self.world.membership
        if self._lookups == 3:
            return self.world.run
        return None

    async def get(self, model: type, _pk: object) -> object | None:
        name = getattr(model, "__name__", "")
        if name == "User":
            return self.world.user
        if name == "Incident":
            return self.world.incident
        return None

    async def scalars(self, _stmt: object) -> SimpleNamespace:
        return SimpleNamespace(all=lambda: self.world.events if self._lookups else [])


@pytest.mark.asyncio
async def test_continuation_releases_the_request_connection_before_the_graph(monkeypatch):
    pool = _Pool()
    org_id = uuid.uuid4()
    run_id = uuid.uuid4()
    world = SimpleNamespace(
        user=SimpleNamespace(id=uuid.uuid4()),
        stored=SimpleNamespace(
            id=uuid.uuid4(),
            user_id=uuid.uuid4(),
            expires_at=datetime.now(UTC) + timedelta(hours=1),
        ),
        membership=SimpleNamespace(org_id=org_id, role="member"),
        incident=SimpleNamespace(id=uuid.uuid4(), org_id=org_id),
        run=SimpleNamespace(id=run_id, status="queued", org_id=org_id),
        events=[],
    )

    def factory() -> _Session:
        return _Session(pool, world)

    async def execute(run_id_arg: str, redis=None, close_saver=None):
        del redis, close_saver
        assert run_id_arg == str(run_id)
        async with factory() as _graph_session:
            pool.events.append("graph")
        async with factory() as _read_session:
            pool.events.append("incident-read")
        return "finished"

    monkeypatch.setattr("app.db.SessionLocal", factory)
    monkeypatch.setattr("app.services.execution.execute_claimed_run", execute)

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        client.cookies.set("so_session", "token")
        client.cookies.set("so_csrf", "csrf-token")
        response = await client.post(
            f"/api/v1/incidents/{world.incident.id}/continuation",
            headers={"x-csrf-token": "csrf-token"},
        )

    assert response.status_code == 200, response.text
    assert response.json()["status"] == "finished"
    assert pool.timeouts == 0
    assert pool.peak == 1
    assert pool.checked_out == 0
    assert pool.events[:5] == ["open", "release", "open", "graph", "close"]
    assert pool.events.index("graph") < pool.events.index("incident-read")
