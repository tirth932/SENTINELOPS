"""Suite lifecycle for the process-wide async engine."""

from __future__ import annotations

import pytest


@pytest.fixture(autouse=True)
async def release_async_engine_before_the_loop_closes():
    """Drop pooled asyncpg connections before pytest-asyncio closes their loop.

    A checked-in connection belongs to the loop that created it. The next test
    gets a new loop. Reusing the connection raises ``RuntimeError`` because its
    future is attached to the closed loop, and the pool's close then calls
    ``Connection._cancel`` without a loop that can run it.
    """

    yield
    from app.db import engine

    await engine.dispose()
