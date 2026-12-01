"""Health reports an explicit unknown revision when the image has no git SHA."""

import pytest

from app.api.v1.routes import health
from app.config import get_settings


@pytest.mark.asyncio
async def test_blank_git_sha_is_unknown(monkeypatch):
    monkeypatch.setenv("GIT_SHA", "   ")
    get_settings.cache_clear()
    try:
        body = await health()
    finally:
        get_settings.cache_clear()
    assert body["status"] == "ok"
    assert body["git_sha"] == "unknown"
