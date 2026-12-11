"""Session advisory locks on a direct Postgres connection. The transaction pooler cannot hold one."""

from __future__ import annotations

import asyncio
import uuid
from urllib.parse import urlsplit, urlunsplit

MIGRATION_LOCK = (1397705985, 1)
_INT32_MIN = -2147483648
_INT32_MAX = 2147483647


def signed_int32(value: int) -> int:
    """Fold a bit pattern into PostgreSQL int4."""

    value &= 0xFFFFFFFF
    if value >= 0x80000000:
        value -= 0x100000000
    if value < _INT32_MIN or value > _INT32_MAX:
        raise ValueError("advisory lock key is outside signed int32")
    return value


def run_lock_keys(run_id: uuid.UUID) -> tuple[int, int]:
    """64-bit mix of the run UUID, split for pg_try_advisory_lock(int, int).

    The pair (1397705985, 1) is reserved for migrations and is never returned.
    """

    folded = (run_id.int >> 64) ^ (run_id.int & ((1 << 64) - 1))
    hi = signed_int32(folded >> 32)
    lo = signed_int32(folded & 0xFFFFFFFF)
    if (hi, lo) == MIGRATION_LOCK:
        lo = signed_int32((folded ^ 0x1) & 0xFFFFFFFF)
    return hi, lo


def direct_lock_dsn(database_url: str) -> str:
    """asyncpg DSN for a session advisory lock. The transaction pooler cannot hold one."""

    from app.config import derive_database_urls

    async_url, _, _ = derive_database_urls(database_url)
    dsn = async_url.replace("postgresql+asyncpg://", "postgresql://", 1)
    host = (urlsplit(dsn).hostname or "").lower()
    if "-pooler" in host:
        raise ValueError("Run locks require the direct Postgres host, not the transaction pooler.")
    return dsn


def redact_database_url(url: str) -> str:
    """Replace the password. Exception text must not carry credentials."""

    parts = urlsplit(url)
    if not parts.password:
        return url
    host = parts.hostname or ""
    port = f":{parts.port}" if parts.port else ""
    user = parts.username or ""
    netloc = f"{user}:[redacted]@{host}{port}" if user else f"[redacted]@{host}{port}"
    return urlunsplit((parts.scheme, netloc, parts.path, parts.query, ""))


def _redacted_failure(dsn: str, exc: Exception) -> str:
    text = str(exc)
    password = urlsplit(dsn).password
    if password:
        text = text.replace(password, "[redacted]")
    return f"Postgres connection failed ({redact_database_url(dsn)}): {text}"


class _DirectConnection:
    """One asyncpg connection. Queries on it are serialized. Closing it drops session locks."""

    def __init__(self, database_url: str) -> None:
        self._dsn = direct_lock_dsn(database_url)
        self._conn = None
        self._queries = asyncio.Lock()

    async def connect(self) -> None:
        import asyncpg

        try:
            self._conn = await asyncpg.connect(self._dsn)
        except Exception as exc:
            raise RuntimeError(_redacted_failure(self._dsn, exc)) from None

    async def fetchval(self, sql: str, *args):
        async with self._queries:
            if self._conn is None:
                raise RuntimeError("run lock connection is not open")
            return await self._conn.fetchval(sql, *args)

    async def aclose(self) -> None:
        async with self._queries:
            conn = self._conn
            self._conn = None
        if conn is not None:
            await conn.close()


class DirectRunLock:
    """One direct connection for pg_try_advisory_lock(int, int). Not the checkpointer."""

    def __init__(self, database_url: str) -> None:
        self._connection = _DirectConnection(database_url)
        self._held: set[tuple[int, int]] = set()

    async def connect(self) -> None:
        await self._connection.connect()

    async def try_lock(self, key: tuple[int, int]) -> bool:
        acquired = await self._connection.fetchval(
            "SELECT pg_try_advisory_lock($1::integer, $2::integer)",
            key[0],
            key[1],
        )
        if acquired:
            self._held.add(key)
        return bool(acquired)

    async def unlock(self, key: tuple[int, int]) -> None:
        if key not in self._held:
            return
        await self._connection.fetchval(
            "SELECT pg_advisory_unlock($1::integer, $2::integer)",
            key[0],
            key[1],
        )
        self._held.discard(key)

    async def aclose(self) -> None:
        try:
            for key in list(self._held):
                await self.unlock(key)
        finally:
            await self._connection.aclose()


class DirectAdvisory:
    """One direct connection for a bigint session advisory lock. Not the SQLAlchemy pool."""

    def __init__(self, database_url: str) -> None:
        self._connection = _DirectConnection(database_url)
        self._held: set[int] = set()

    async def connect(self) -> None:
        await self._connection.connect()

    async def try_lock_bigint(self, key: int) -> bool:
        acquired = await self._connection.fetchval("SELECT pg_try_advisory_lock($1::bigint)", key)
        if acquired:
            self._held.add(key)
        return bool(acquired)

    async def unlock_bigint(self, key: int) -> None:
        if key not in self._held:
            return
        await self._connection.fetchval("SELECT pg_advisory_unlock($1::bigint)", key)
        self._held.discard(key)

    async def aclose(self) -> None:
        try:
            for key in list(self._held):
                await self.unlock_bigint(key)
        finally:
            await self._connection.aclose()
