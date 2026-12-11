"""Run claims, advisory-lock keys, and fenced execution. No hosted database."""

from __future__ import annotations

import asyncio
import uuid
from datetime import UTC, datetime, timedelta

import pytest

from app.services.execution import (
    claim_expired_run,
    claim_queued_run,
    execute_claimed_run,
    heartbeat,
    require_claim,
)
from app.services.locks import (
    MIGRATION_LOCK,
    DirectRunLock,
    direct_lock_dsn,
    run_lock_keys,
    signed_int32,
)
from app.worker import WorkerSettings, run_investigation


def test_lock_keys_are_deterministic_signed_int32s():
    run_id = uuid.UUID("11111111-1111-1111-2222-222222222222")
    other = uuid.UUID("33333333-3333-3333-4444-444444444444")
    first = run_lock_keys(run_id)
    assert first == run_lock_keys(run_id)
    assert first != run_lock_keys(other)
    assert all(signed_int32(part) == part for part in first)
    assert all(-2147483648 <= part <= 2147483647 for part in first)


def test_signed_int32_folds_the_high_bit():
    assert signed_int32(0) == 0
    assert signed_int32(0x7FFFFFFF) == 2147483647
    assert signed_int32(0x80000000) == -2147483648
    assert signed_int32(0xFFFFFFFF) == -1


def test_run_lock_never_uses_the_migration_pair():
    folded = (MIGRATION_LOCK[0] << 32) | MIGRATION_LOCK[1]
    run_id = uuid.UUID(int=folded << 64)
    assert run_lock_keys(run_id) == (MIGRATION_LOCK[0], 0)
    assert run_lock_keys(run_id) != MIGRATION_LOCK


def test_pooler_host_is_rejected_for_the_run_lock():
    with pytest.raises(ValueError, match="direct Postgres host"):
        direct_lock_dsn("postgresql+asyncpg://user:secret@ep-example-pooler.us-east-1.aws.neon.tech/app")


def test_direct_host_is_accepted_for_the_run_lock():
    dsn = direct_lock_dsn("postgresql+asyncpg://user:secret@postgres:5432/sentinelops")
    assert dsn.startswith("postgresql://")
    assert "-pooler" not in dsn


class _Result:
    def __init__(self, row):
        self._row = row

    def first(self):
        return self._row


class _Runs:
    def __init__(self):
        self.lock = asyncio.Lock()
        self.rows: dict[uuid.UUID, dict] = {}

    def add(self, run_id: uuid.UUID, **fields):
        self.rows[run_id] = {"status": "queued", "claim_token": None, "lease_until": None, **fields}


class _Session:
    def __init__(self, runs: _Runs):
        self.runs = runs
        self.rolled_back = False

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, tb):
        return False

    async def execute(self, statement, params):
        sql = " ".join(str(statement).split())
        async with self.runs.lock:
            row = self.runs.rows.get(params["id"])
            if row is None:
                return _Result(None)
            if "status = 'queued'" in sql and "claim_token IS NULL" in sql:
                if row["status"] == "queued" and row["claim_token"] is None:
                    row["status"] = "running"
                    row["claim_token"] = params["token"]
                    row["lease_until"] = params["lease_until"]
                    return _Result((params["token"],))
                return _Result(None)
            if "lease_until IS NULL" in sql:
                expired = row["lease_until"] is None or row["lease_until"] < params["now"]
                if row["status"] == "running" and expired:
                    row["claim_token"] = params["token"]
                    row["lease_until"] = params["lease_until"]
                    return _Result((params["token"],))
                return _Result(None)
            if "SET lease_until = :lease_until" in sql:
                if row["claim_token"] == params["token"]:
                    row["lease_until"] = params["lease_until"]
                    return _Result((params["id"],))
                return _Result(None)
            if "SET claim_token = :token" in sql:
                if row["claim_token"] == params["token"]:
                    return _Result((params["id"],))
                return _Result(None)
            raise AssertionError(sql)

    async def commit(self):
        return None

    async def rollback(self):
        self.rolled_back = True


def _factory(runs: _Runs):
    def make():
        return _Session(runs)

    return make


class _Lock:
    def __init__(self, allow: bool = True):
        self.allow = allow
        self.events: list[tuple] = []
        self.keys: list[tuple[int, int]] = []

    async def try_lock(self, key):
        self.keys.append(key)
        self.events.append(("try", key))
        return self.allow

    async def unlock(self, key):
        self.events.append(("unlock", key))

    async def aclose(self):
        self.events.append(("close", None))


@pytest.mark.asyncio
async def test_two_claims_for_one_run_only_one_wins():
    runs = _Runs()
    run_id = uuid.uuid4()
    runs.add(run_id)

    async def once():
        async with _Session(runs) as session:
            return await claim_queued_run(session, run_id)

    first, second = await asyncio.gather(once(), once())
    assert (first is None) ^ (second is None)
    assert runs.rows[run_id]["status"] == "running"
    assert runs.rows[run_id]["claim_token"] == (first or second)


@pytest.mark.asyncio
async def test_two_run_ids_can_both_be_claimed():
    runs = _Runs()
    first_id, second_id = uuid.uuid4(), uuid.uuid4()
    runs.add(first_id)
    runs.add(second_id)
    async with _Session(runs) as session:
        first = await claim_queued_run(session, first_id)
    async with _Session(runs) as session:
        second = await claim_queued_run(session, second_id)
    assert first is not None and second is not None and first != second
    assert run_lock_keys(first_id) != run_lock_keys(second_id)


@pytest.mark.asyncio
async def test_lock_contention_does_not_claim():
    runs = _Runs()
    run_id = uuid.uuid4()
    runs.add(run_id)
    lock = _Lock(allow=False)

    async def fail_if_called(*args, **kwargs):
        raise AssertionError("graph ran without the lock")

    result = await execute_claimed_run(
        str(run_id),
        lock=lock,
        session_factory=_factory(runs),
        heartbeat_seconds=30,
    )
    assert result == "contended"
    assert runs.rows[run_id]["claim_token"] is None
    assert lock.events[-1][0] == "unlock"


@pytest.mark.asyncio
async def test_contended_caller_does_not_close_the_shared_checkpointer():
    runs = _Runs()
    run_id = uuid.uuid4()
    runs.add(run_id)
    closed = False

    async def saver():
        nonlocal closed
        closed = True

    result = await execute_claimed_run(
        str(run_id),
        lock=_Lock(allow=False),
        session_factory=_factory(runs),
        close_saver=saver,
    )
    assert result == "contended"
    assert closed is False


@pytest.mark.asyncio
async def test_expired_lease_can_be_claimed_again():
    runs = _Runs()
    run_id = uuid.uuid4()
    runs.add(
        run_id,
        status="running",
        claim_token=uuid.uuid4(),
        lease_until=datetime.now(UTC) - timedelta(seconds=1),
    )
    async with _Session(runs) as session:
        token = await claim_expired_run(session, run_id)
    assert token is not None
    assert runs.rows[run_id]["claim_token"] == token
    assert runs.rows[run_id]["status"] == "running"


@pytest.mark.asyncio
async def test_live_lease_cannot_be_replaced():
    runs = _Runs()
    run_id = uuid.uuid4()
    current = uuid.uuid4()
    runs.add(run_id, status="running", claim_token=current, lease_until=datetime.now(UTC) + timedelta(seconds=30))
    async with _Session(runs) as session:
        assert await claim_expired_run(session, run_id) is None
    assert runs.rows[run_id]["claim_token"] == current


@pytest.mark.asyncio
async def test_stale_token_cannot_fence_a_commit():
    runs = _Runs()
    run_id = uuid.uuid4()
    runs.add(run_id, status="running", claim_token=uuid.uuid4())
    session = _Session(runs)
    assert await require_claim(session, run_id, uuid.uuid4()) is False


@pytest.mark.asyncio
async def test_heartbeat_failure_cancels_the_graph_before_unlock(monkeypatch):
    runs = _Runs()
    run_id = uuid.uuid4()
    runs.add(run_id)
    order: list[str] = []

    async def work(run_id_arg, redis=None, claim_token=None):
        del run_id_arg, redis, claim_token
        try:
            await asyncio.sleep(30)
        except asyncio.CancelledError:
            order.append("graph")
            raise

    async def saver():
        order.append("saver")

    monkeypatch.setattr("app.services.runs.execute_run", work)
    lock = _Lock()
    original = heartbeat

    async def fail_after_claim(session, claimed_id, token):
        if runs.rows[claimed_id]["claim_token"] == token:
            runs.rows[claimed_id]["claim_token"] = uuid.uuid4()
        return await original(session, claimed_id, token)

    monkeypatch.setattr("app.services.execution.heartbeat", fail_after_claim)
    result = await execute_claimed_run(
        str(run_id),
        lock=lock,
        session_factory=_factory(runs),
        close_saver=saver,
        heartbeat_seconds=0.01,
    )
    assert result == "lost"
    assert order == ["graph", "saver"]
    assert lock.events[-1][0] == "unlock"


@pytest.mark.asyncio
async def test_cancellation_closes_the_saver_before_the_lock(monkeypatch):
    runs = _Runs()
    run_id = uuid.uuid4()
    runs.add(run_id)
    order: list[str] = []

    started = asyncio.Event()

    async def work(run_id_arg, redis=None, claim_token=None):
        del run_id_arg, redis, claim_token
        started.set()
        try:
            await asyncio.sleep(30)
        except asyncio.CancelledError:
            order.append("graph")
            raise

    async def saver():
        order.append("saver")

    monkeypatch.setattr("app.services.runs.execute_run", work)
    lock = _Lock()

    async def run():
        await execute_claimed_run(
            str(run_id),
            lock=lock,
            session_factory=_factory(runs),
            close_saver=saver,
            heartbeat_seconds=30,
        )

    task = asyncio.create_task(run())
    await started.wait()
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert order == ["graph", "saver"]
    assert lock.events[-1][0] == "unlock"


def test_local_worker_still_exposes_the_arq_jobs():
    assert [fn.__name__ for fn in WorkerSettings.functions] == [
        "run_investigation",
        "resume_investigation",
        "process_attachment",
    ]


@pytest.mark.asyncio
async def test_worker_run_uses_the_claimed_execution(monkeypatch):
    seen: dict[str, str] = {}

    async def fake(run_id, redis=None):
        seen["run_id"] = run_id
        seen["redis"] = "none" if redis is None else "set"

    monkeypatch.setattr("app.services.execution.execute_claimed_run", fake)
    await run_investigation({"active_runs": set()}, "run-1", "")
    assert seen == {"run_id": "run-1", "redis": "none"}


class _Conn:
    def __init__(self, fail_unlock: bool = False):
        self.fail_unlock = fail_unlock
        self.calls: list[str] = []
        self.closed = False
        self.inflight = 0
        self.peak = 0

    async def fetchval(self, sql, *args):
        del args
        self.inflight += 1
        self.peak = max(self.peak, self.inflight)
        await asyncio.sleep(0.01)
        self.inflight -= 1
        self.calls.append(sql)
        if self.fail_unlock and "unlock" in sql:
            raise RuntimeError("unlock failed")
        return True

    async def close(self):
        self.closed = True


def _open_lock(conn: _Conn) -> DirectRunLock:
    lock = DirectRunLock("postgresql+asyncpg://user:secret-value@postgres:5432/sentinelops")
    lock._connection._conn = conn
    return lock


@pytest.mark.asyncio
async def test_direct_lock_acquires_unlocks_once_and_closes():
    from app.services.locks import DirectRunLock

    conn = _Conn()
    lock = _open_lock(conn)
    key = (1, 2)
    assert await lock.try_lock(key) is True
    await lock.unlock(key)
    await lock.unlock(key)
    assert sum("pg_advisory_unlock" in sql for sql in conn.calls) == 1
    await lock.aclose()
    assert conn.closed
    assert isinstance(lock, DirectRunLock)


@pytest.mark.asyncio
async def test_direct_lock_closes_when_unlock_fails():
    conn = _Conn(fail_unlock=True)
    lock = _open_lock(conn)
    assert await lock.try_lock((1, 2)) is True
    with pytest.raises(RuntimeError, match="unlock failed"):
        await lock.aclose()
    assert conn.closed


@pytest.mark.asyncio
async def test_one_direct_connection_serializes_lock_queries():
    conn = _Conn()
    lock = _open_lock(conn)
    await asyncio.gather(lock.try_lock((1, 1)), lock.try_lock((2, 2)))
    assert conn.peak == 1


@pytest.mark.asyncio
async def test_connect_failure_does_not_include_the_password(monkeypatch):
    import asyncpg

    async def fail(dsn, *args, **kwargs):
        del args, kwargs
        raise OSError(f"could not connect to {dsn}")

    monkeypatch.setattr(asyncpg, "connect", fail)
    from app.services.locks import DirectRunLock

    lock = DirectRunLock("postgresql+asyncpg://user:secret-value@postgres:5432/sentinelops")
    with pytest.raises(RuntimeError, match="redacted") as raised:
        await lock.connect()
    assert "secret-value" not in str(raised.value)


@pytest.mark.asyncio
async def test_graph_exception_still_unlocks(monkeypatch):
    runs = _Runs()
    run_id = uuid.uuid4()
    runs.add(run_id)

    async def work(*args, **kwargs):
        del args, kwargs
        raise RuntimeError("graph broke")

    monkeypatch.setattr("app.services.runs.execute_run", work)
    lock = _Lock()
    with pytest.raises(RuntimeError, match="graph broke"):
        await execute_claimed_run(str(run_id), lock=lock, session_factory=_factory(runs), heartbeat_seconds=30)
    assert lock.events[-1][0] == "unlock"
    assert ("close", None) not in lock.events


@pytest.mark.asyncio
async def test_saver_failure_still_releases_an_owned_lock(monkeypatch):
    runs = _Runs()
    run_id = uuid.uuid4()
    runs.add(run_id)
    closed: list[bool] = []

    class Owned:
        def __init__(self, database_url: str):
            del database_url

        async def connect(self):
            return None

        async def try_lock(self, key):
            del key
            return True

        async def aclose(self):
            closed.append(True)

    async def work(*args, **kwargs):
        del args, kwargs

    async def saver():
        raise RuntimeError("saver broke")

    monkeypatch.setattr("app.services.locks.DirectRunLock", Owned)
    monkeypatch.setattr("app.services.runs.execute_run", work)
    with pytest.raises(RuntimeError, match="saver broke"):
        await execute_claimed_run(str(run_id), session_factory=_factory(runs), close_saver=saver, heartbeat_seconds=30)
    assert closed == [True]


@pytest.mark.asyncio
async def test_graph_exception_is_not_replaced_by_saver_cleanup(monkeypatch):
    runs = _Runs()
    run_id = uuid.uuid4()
    runs.add(run_id)

    async def work(*args, **kwargs):
        del args, kwargs
        raise RuntimeError("graph broke")

    async def saver():
        raise RuntimeError("saver broke")

    monkeypatch.setattr("app.services.runs.execute_run", work)
    lock = _Lock()
    with pytest.raises(RuntimeError, match="graph broke"):
        await execute_claimed_run(
            str(run_id),
            lock=lock,
            session_factory=_factory(runs),
            close_saver=saver,
            heartbeat_seconds=30,
        )
    assert lock.events[-1][0] == "unlock"


@pytest.mark.asyncio
async def test_unclaimed_run_releases_the_lock_without_starting_the_graph(monkeypatch):
    runs = _Runs()
    run_id = uuid.uuid4()
    runs.add(
        run_id,
        status="awaiting_input",
        claim_token=uuid.uuid4(),
        lease_until=datetime.now(UTC) + timedelta(seconds=30),
    )

    async def not_waiting(*args, **kwargs):
        del args, kwargs
        return None

    async def fail_if_called(*args, **kwargs):
        del args, kwargs
        raise AssertionError("graph ran")

    monkeypatch.setattr("app.services.resume.claim_if_waiting", not_waiting)
    monkeypatch.setattr("app.services.runs.execute_run", fail_if_called)
    lock = _Lock()
    result = await execute_claimed_run(str(run_id), lock=lock, session_factory=_factory(runs), heartbeat_seconds=30)
    assert result == "not_claimed"
    assert lock.events[-1][0] == "unlock"
    assert ("close", None) not in lock.events


@pytest.mark.asyncio
async def test_concurrent_owned_executions_close_their_own_locks(monkeypatch):
    runs = _Runs()
    first_id, second_id = uuid.uuid4(), uuid.uuid4()
    runs.add(first_id)
    runs.add(second_id)
    closed: list[int] = []

    class Owned:
        minted = 0

        def __init__(self, database_url: str):
            del database_url
            Owned.minted += 1
            self.identity = Owned.minted

        async def connect(self):
            return None

        async def try_lock(self, key):
            del key
            return True

        async def aclose(self):
            closed.append(self.identity)

    async def work(*args, **kwargs):
        del args, kwargs

    monkeypatch.setattr("app.services.locks.DirectRunLock", Owned)
    monkeypatch.setattr("app.services.runs.execute_run", work)
    await asyncio.gather(
        execute_claimed_run(str(first_id), session_factory=_factory(runs), heartbeat_seconds=30),
        execute_claimed_run(str(second_id), session_factory=_factory(runs), heartbeat_seconds=30),
    )
    assert sorted(closed) == [1, 2]
