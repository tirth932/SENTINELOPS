"""SSE auth must not hold the only production connection while the stream runs."""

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
        self.opened = 0
        self.closed = 0
        self.events: list[str] = []


class _Session:
    def __init__(self, pool: _Pool, world: SimpleNamespace) -> None:
        self.pool = pool
        self.world = world
        self._lookups = 0

    async def __aenter__(self) -> _Session:
        try:
            await asyncio.wait_for(self.pool.sem.acquire(), 0.2)
        except TimeoutError:
            self.pool.timeouts += 1
            raise
        self.pool.checked_out += 1
        self.pool.opened += 1
        self.pool.peak = max(self.pool.peak, self.pool.checked_out)
        self.pool.events.append("open")
        return self

    async def __aexit__(self, *_exc: object) -> bool:
        self.pool.checked_out -= 1
        self.pool.closed += 1
        self.pool.events.append("close")
        self.pool.sem.release()
        return False

    async def scalar(self, _stmt: object) -> object:
        self.pool.events.append("auth")
        self._lookups += 1
        if self._lookups == 1:
            return self.world.stored
        return self.world.membership

    async def get(self, model: type, _pk: object) -> object | None:
        name = getattr(model, "__name__", "")
        if name == "User":
            self.pool.events.append("auth")
            return self.world.user
        if name == "Incident":
            self.pool.events.append("validate")
            return self.world.incident
        return None

    async def scalars(self, _stmt: object) -> SimpleNamespace:
        self.pool.events.append("read")
        return SimpleNamespace(all=lambda: [])


def _world(*, incident: bool) -> SimpleNamespace:
    org_id = uuid.uuid4()
    user_id = uuid.uuid4()
    return SimpleNamespace(
        user=SimpleNamespace(id=user_id),
        stored=SimpleNamespace(
            id=uuid.uuid4(),
            user_id=user_id,
            expires_at=datetime.now(UTC) + timedelta(hours=1),
        ),
        membership=SimpleNamespace(org_id=org_id, role="member"),
        incident=SimpleNamespace(id=uuid.uuid4(), org_id=org_id) if incident else None,
        org_id=org_id,
    )


@pytest.fixture
def pool(monkeypatch: pytest.MonkeyPatch) -> _Pool:
    tracker = _Pool()
    world = _world(incident=True)

    def factory() -> _Session:
        return _Session(tracker, world)

    monkeypatch.setattr("app.db.SessionLocal", factory)
    monkeypatch.setattr("app.api.v1.routes.EVENT_STREAM_TICKS", 2)
    monkeypatch.setattr("app.api.v1.routes.EVENT_STREAM_INTERVAL_SECONDS", 0)
    return tracker


def _client(*, authenticated: bool = True) -> AsyncClient:
    client = AsyncClient(transport=ASGITransport(app=app), base_url="http://test")
    if authenticated:
        client.cookies.set("so_session", "token")
    return client


def _settled(pool: _Pool) -> None:
    assert pool.timeouts == 0
    assert pool.peak == 1
    assert pool.checked_out == 0
    assert pool.opened == pool.closed
    assert pool.opened >= 1


async def test_sse_releases_auth_session_before_polling(pool: _Pool) -> None:
    incident_id = uuid.uuid4()
    async with _client() as client:
        response = await client.get(f"/api/v1/incidents/{incident_id}/events")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    assert response.text.count("keepalive") == 2
    assert pool.events.index("validate") < pool.events.index("close")
    assert pool.events.index("close") < pool.events.index("read")
    assert pool.events.count("read") == 2
    assert pool.opened == 3
    _settled(pool)


async def test_sse_disconnect_closes_the_auth_session(pool: _Pool, monkeypatch: pytest.MonkeyPatch) -> None:
    async def disconnected(self: object) -> bool:
        return True

    monkeypatch.setattr("starlette.requests.Request.is_disconnected", disconnected)
    async with _client() as client:
        response = await client.get(f"/api/v1/incidents/{uuid.uuid4()}/events")
    assert response.status_code == 200
    assert "read" not in pool.events
    assert pool.events.index("validate") < pool.events.index("close")
    assert pool.opened == 1
    _settled(pool)


async def test_sse_missing_cookie_closes_the_session(pool: _Pool) -> None:
    async with _client(authenticated=False) as client:
        response = await client.get(f"/api/v1/incidents/{uuid.uuid4()}/events")
    assert response.status_code == 401
    assert pool.opened == 1
    _settled(pool)


async def test_sse_unknown_incident_closes_the_session(pool: _Pool, monkeypatch: pytest.MonkeyPatch) -> None:
    world = _world(incident=False)
    monkeypatch.setattr("app.db.SessionLocal", lambda: _Session(pool, world))
    async with _client() as client:
        response = await client.get(f"/api/v1/incidents/{uuid.uuid4()}/events")
    assert response.status_code == 404
    assert "read" not in pool.events
    assert pool.opened == 1
    _settled(pool)


async def test_normal_route_uses_one_session(pool: _Pool) -> None:
    async with _client() as client:
        response = await client.get("/api/v1/services")
    assert response.status_code == 200
    assert response.json()["services"] == []
    assert pool.events.index("read") < pool.events.index("close")
    assert pool.opened == 1
    _settled(pool)


async def test_services_can_run_while_an_event_stream_is_open(pool: _Pool, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("app.api.v1.routes.EVENT_STREAM_TICKS", 4)
    monkeypatch.setattr("app.api.v1.routes.EVENT_STREAM_INTERVAL_SECONDS", 0.4)
    started = asyncio.Event()

    async with _client() as client:

        async def read_stream() -> int:
            async with client.stream("GET", f"/api/v1/incidents/{uuid.uuid4()}/events") as response:
                assert response.status_code == 200
                count = 0
                async for _chunk in response.aiter_bytes():
                    count += 1
                    started.set()
                return count

        async def other_request() -> int:
            await asyncio.wait_for(started.wait(), 2)
            response = await client.get("/api/v1/services")
            assert response.status_code == 200
            return response.status_code

        chunks, status = await asyncio.gather(read_stream(), other_request())
    assert chunks >= 1
    assert status == 200
    assert pool.events.index("close") < pool.events.index("read")
    _settled(pool)
