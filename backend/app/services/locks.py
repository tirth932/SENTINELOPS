"""Session advisory locks for one graph run. Attachment locks stay in recovery.advisory_key."""

from __future__ import annotations

import uuid
from urllib.parse import urlsplit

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


class DirectRunLock:
    """One direct connection. The checkpointer must not be this connection."""

    def __init__(self, database_url: str) -> None:
        self._dsn = direct_lock_dsn(database_url)
        self._conn = None
        self._held: set[tuple[int, int]] = set()

    async def connect(self) -> None:
        import asyncpg

        self._conn = await asyncpg.connect(self._dsn)

    async def try_lock(self, key: tuple[int, int]) -> bool:
        if self._conn is None:
            raise RuntimeError("run lock connection is not open")
        acquired = await self._conn.fetchval(
            "SELECT pg_try_advisory_lock($1::integer, $2::integer)",
            key[0],
            key[1],
        )
        if acquired:
            self._held.add(key)
        return bool(acquired)

    async def unlock(self, key: tuple[int, int]) -> None:
        if self._conn is None or key not in self._held:
            return
        await self._conn.fetchval(
            "SELECT pg_advisory_unlock($1::integer, $2::integer)",
            key[0],
            key[1],
        )
        self._held.discard(key)

    async def aclose(self) -> None:
        for key in list(self._held):
            await self.unlock(key)
        if self._conn is not None:
            await self._conn.close()
            self._conn = None
