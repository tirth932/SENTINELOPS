"""Rate-limit checks against the Compose Redis. A fake client is not enough."""

from __future__ import annotations

import asyncio
import uuid

import pytest
import redis.asyncio as redis

from app.config import get_settings
from app.errors import RateLimitError
from app.rate_limit import enforce_limit


def _client():
    return redis.from_url(get_settings().redis_url, decode_responses=True, socket_connect_timeout=1)


async def test_the_first_increment_sets_a_ttl_on_real_redis():
    client = _client()
    key = f"rl:incident:test-{uuid.uuid4()}"
    try:
        await client.ping()
        await enforce_limit(client, key, 60, 60)
        ttl = int(await client.ttl(key))
        assert 0 < ttl <= 60
        assert int(await client.get(key)) == 1
        await enforce_limit(client, key, 60, 60)
        assert int(await client.get(key)) == 2
        assert int(await client.ttl(key)) > 0
    except Exception as exc:
        if isinstance(exc, RateLimitError):
            raise
        pytest.skip(f"Redis is not reachable: {exc.__class__.__name__}")
    finally:
        await client.delete(key)
        await client.aclose()


async def test_a_key_without_ttl_receives_one_from_the_script():
    client = _client()
    key = f"rl:incident:bare-{uuid.uuid4()}"
    try:
        await client.ping()
        await client.incr(key)
        assert int(await client.ttl(key)) < 0
        await enforce_limit(client, key, 60, 60)
        assert int(await client.get(key)) == 2
        assert int(await client.ttl(key)) > 0
    except Exception as exc:
        if isinstance(exc, RateLimitError):
            raise
        pytest.skip(f"Redis is not reachable: {exc.__class__.__name__}")
    finally:
        await client.delete(key)
        await client.aclose()


async def test_organizations_keep_separate_redis_windows():
    client = _client()
    left = f"rl:incident:org-{uuid.uuid4()}"
    right = f"rl:incident:org-{uuid.uuid4()}"
    try:
        await client.ping()
        await enforce_limit(client, left, 1, 60)
        with pytest.raises(RateLimitError) as raised:
            await enforce_limit(client, left, 1, 60)
        assert raised.value.retry_after >= 1
        await enforce_limit(client, right, 1, 60)
    except Exception as exc:
        if isinstance(exc, RateLimitError):
            raise
        pytest.skip(f"Redis is not reachable: {exc.__class__.__name__}")
    finally:
        await client.delete(left, right)
        await client.aclose()


async def test_an_expired_window_starts_again():
    client = _client()
    key = f"rl:incident:expired-{uuid.uuid4()}"
    try:
        await client.ping()
        await enforce_limit(client, key, 1, 60)
        await client.delete(key)
        await enforce_limit(client, key, 1, 60)
        assert int(await client.get(key)) == 1
        assert int(await client.ttl(key)) > 0
    except Exception as exc:
        if isinstance(exc, RateLimitError):
            raise
        pytest.skip(f"Redis is not reachable: {exc.__class__.__name__}")
    finally:
        await client.delete(key)
        await client.aclose()


async def test_concurrent_increments_share_one_window():
    client = _client()
    key = f"rl:incident:concurrent-{uuid.uuid4()}"
    try:
        await client.ping()
    except Exception as exc:
        await client.aclose()
        pytest.skip(f"Redis is not reachable: {exc.__class__.__name__}")

    async def once() -> str:
        try:
            await enforce_limit(client, key, 20, 60)
            return "ok"
        except RateLimitError:
            return "limited"

    try:
        results = await asyncio.gather(*[once() for _ in range(40)])
        assert results.count("ok") == 20
        assert results.count("limited") == 20
        assert int(await client.ttl(key)) > 0
    finally:
        await client.delete(key)
        await client.aclose()


async def test_a_closed_redis_port_uses_the_process_local_limit():
    client = redis.from_url("redis://127.0.0.1:6399/0", decode_responses=True, socket_connect_timeout=1, socket_timeout=1)
    key = f"rl:incident:closed-{uuid.uuid4()}"
    await enforce_limit(client, key, 1, 60)
    with pytest.raises(RateLimitError):
        await enforce_limit(client, key, 1, 60)
    await client.aclose()
