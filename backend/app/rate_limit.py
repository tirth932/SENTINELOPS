"""Fixed-window rate limit. Redis when available, otherwise per-process memory."""

from __future__ import annotations

import time

from app.errors import RateLimitError
from app.metrics import record_rate_limit


class MemoryRateLimiter:
    def __init__(self) -> None:
        self._hits: dict[str, list[float]] = {}

    def allow(self, key: str, limit: int, window_seconds: int) -> None:
        now = time.time()
        self._hits = {
            name: [stamp for stamp in stamps if now - stamp < window_seconds]
            for name, stamps in self._hits.items()
            if any(now - stamp < window_seconds for stamp in stamps)
        }
        recent = list(self._hits.get(key, []))
        if len(recent) >= limit:
            oldest = min(recent) if recent else now
            retry_after = max(1, int(window_seconds - (now - oldest)) + 1)
            record_rate_limit()
            raise RateLimitError("Too many attempts. Wait a minute and try again.", retry_after=retry_after)
        recent.append(now)
        self._hits[key] = recent


memory_limiter = MemoryRateLimiter()

# One Redis operation. The increment and the expiry cannot be separated by a crash.
_WINDOW = """
local count = redis.call('INCR', KEYS[1])
local ttl = redis.call('TTL', KEYS[1])
if ttl < 0 then
  redis.call('EXPIRE', KEYS[1], ARGV[1])
  ttl = tonumber(ARGV[1])
end
return {count, ttl}
"""


async def enforce_limit(redis, key: str, limit: int, window_seconds: int) -> None:
    if redis is None:
        memory_limiter.allow(key, limit, window_seconds)
        return
    try:
        count, ttl = await redis.eval(_WINDOW, 1, key, int(window_seconds))
        count = int(count)
        ttl = max(1, int(ttl))
        if count > limit:
            record_rate_limit()
            raise RateLimitError("Too many attempts. Wait a minute and try again.", retry_after=ttl)
    except RateLimitError:
        raise
    except Exception:
        memory_limiter.allow(key, limit, window_seconds)
