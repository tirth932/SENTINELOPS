"""Checked-in connections must not outlive the test loop that created them."""

from __future__ import annotations

import gc
import warnings

import pytest
from sqlalchemy import text

from app.db import SessionLocal

pytestmark = [pytest.mark.asyncio, pytest.mark.integration]


async def _checkout() -> None:
    async with SessionLocal() as session:
        await session.execute(text("SELECT 1"))


async def test_checkout_leaves_a_pooled_connection():
    await _checkout()


async def test_the_next_loop_can_check_out_without_a_cancelled_connection():
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always", RuntimeWarning)
        await _checkout()
        gc.collect()
    leaked = [item for item in caught if "Connection._cancel" in str(item.message)]
    assert leaked == []
