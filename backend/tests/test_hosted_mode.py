"""Production provider lock and the bounded event stream. No network and no database."""

from __future__ import annotations

import asyncio
import sys
from types import SimpleNamespace

import pytest
from pydantic import ValidationError

from app.agents.provider import DeterministicProvider, build_provider
from app.api.v1.routes import EVENT_STREAM_INTERVAL_SECONDS, EVENT_STREAM_TICKS
from app.config import Settings
from app.services.runs import investigation_model_mode


def _production(**overrides):
    values = {
        "app_env": "production",
        "secret_key": "a" * 40,
        "cookie_secure": True,
        "seed_demo": False,
        "database_url": "postgresql+asyncpg://app:not-the-compose-password@db.example:5432/sentinelops?sslmode=require",
        "llm_provider": "deterministic",
        "groq_api_key": "",
        "storage_backend": "s3",
        "storage_s3_endpoint": "https://storage.example",
        "storage_s3_bucket": "uploads",
        "storage_s3_access_key_id": "local-access",
        "storage_s3_secret_access_key": "local-secret",
        "storage_s3_region": "auto",
    }
    values.update(overrides)
    return Settings(**values)


def test_deterministic_real_runs_ask_the_operator_instead_of_demanding_groq():
    assert (
        investigation_model_mode(mode="real", configured_provider="deterministic", live=False) == "deterministic"
    )
    assert investigation_model_mode(mode="real", configured_provider="groq", live=False) == "unconfigured"
    assert investigation_model_mode(mode="real", configured_provider="groq", live=True) == "groq"


def test_production_deterministic_mode_starts_without_a_groq_key():
    settings = _production()
    assert settings.llm_provider == "deterministic"
    assert settings.live_llm_configured is False
    assert settings.groq_api_key == ""


def test_production_rejects_local_storage():
    with pytest.raises(ValidationError, match="STORAGE_BACKEND"):
        _production(storage_backend="local")


def test_development_keeps_local_storage():
    settings = Settings(app_env="development", storage_backend="local")
    assert settings.storage_backend == "local"


def test_production_rejects_groq_even_when_a_key_is_present():
    with pytest.raises(ValidationError, match="deterministic"):
        _production(llm_provider="groq", groq_api_key="not-a-real-key")


def test_production_rejects_a_pooler_host_and_plaintext_database():
    pooled = (
        "postgresql://app:not-the-compose-password@ep-example-pooler.us-east-1.aws.neon.tech/app?sslmode=require"
    )
    with pytest.raises(ValidationError, match="pooler"):
        _production(database_url=pooled)
    plain = "postgresql+asyncpg://app:not-the-compose-password@db.example:5432/sentinelops"
    with pytest.raises(ValidationError, match="sslmode"):
        _production(database_url=plain)


def test_production_provider_does_not_construct_groq(monkeypatch):
    created: list[str] = []

    class ChatGroq:
        def __init__(self, *args, **kwargs):
            del args, kwargs
            created.append("groq")

    monkeypatch.setitem(sys.modules, "langchain_groq", SimpleNamespace(ChatGroq=ChatGroq))
    provider = build_provider(_production(groq_api_key="not-a-real-key"))
    assert isinstance(provider, DeterministicProvider)
    assert created == []


def test_deterministic_narration_makes_no_network_call(monkeypatch):
    def blocked(*args, **kwargs):
        del args, kwargs
        raise AssertionError("network")

    monkeypatch.setattr("socket.create_connection", blocked)
    text, usage = asyncio.run(DeterministicProvider().narrate("system", "the checkout timed out"))
    assert text == ""
    assert usage == {"input_tokens": 0, "output_tokens": 0}


def test_development_groq_configuration_still_constructs_a_client(monkeypatch):
    created: list[str] = []

    class ChatGroq:
        def __init__(self, *args, **kwargs):
            del args, kwargs
            created.append("groq")

    monkeypatch.setitem(sys.modules, "langchain_groq", SimpleNamespace(ChatGroq=ChatGroq))
    settings = Settings(app_env="development", llm_provider="groq", groq_api_key="not-a-real-key")
    provider = build_provider(settings)
    assert provider.name == "groq"
    assert created == ["groq"]
    empty = Settings(app_env="development", llm_provider="groq", groq_api_key="")
    assert empty.live_llm_configured is False
    assert build_provider(empty).name == "deterministic"


def test_event_stream_ends_inside_the_proxy_and_hobby_limits():
    duration = EVENT_STREAM_TICKS * EVENT_STREAM_INTERVAL_SECONDS
    assert duration < 25
    assert duration < 300
    assert EVENT_STREAM_TICKS < 600


_DIRECT = (
    "postgresql+asyncpg://app:not-the-compose-password@db.example:5432/sentinelops"
    "?sslmode=require&channel_binding=require"
)
_POOLED = (
    "postgresql+asyncpg://app:not-the-compose-password@ep-example-pooler.us-east-1.aws.neon.tech:5432/sentinelops"
    "?sslmode=require&channel_binding=require"
)


def test_missing_pooled_url_keeps_sqlalchemy_on_the_direct_host():
    settings = _production()
    assert settings.database_url_pooled == ""
    assert settings.engine_async_url == settings.async_database_url
    assert "pooler" not in settings.checkpointer_url
    assert "pooler" not in settings.sync_database_url


def test_pooled_url_preserves_tls_and_channel_binding_on_their_drivers():
    settings = _production(database_url=_DIRECT, database_url_pooled=_POOLED)
    assert "pooler" in settings.engine_async_url
    assert "ssl=require" in settings.engine_async_url
    assert "channel_binding" not in settings.engine_async_url
    assert "pooler" not in settings.checkpointer_url
    assert "sslmode=require" in settings.checkpointer_url
    assert "channel_binding=require" in settings.checkpointer_url


def test_pooled_url_rejects_the_wrong_role_scheme_or_database():
    with pytest.raises(ValidationError, match="pooler"):
        _production(database_url_pooled=_DIRECT)
    with pytest.raises(ValidationError, match="postgresql"):
        _production(database_url_pooled="http://ep-example-pooler.example/sentinelops")
    other = _POOLED.replace("/sentinelops", "/other")
    with pytest.raises(ValidationError, match="same database"):
        Settings(database_url=_DIRECT, database_url_pooled=other)


def test_local_development_does_not_require_a_pooled_url():
    settings = Settings(database_url="postgresql+asyncpg://sentinel:sentinel@postgres:5432/sentinelops")
    assert settings.database_url_pooled == ""
    assert "postgres:5432" in settings.engine_async_url
    assert settings.checkpointer_url.startswith("postgresql://")


def test_production_pooled_url_requires_tls():
    plain = "postgresql://app:not-the-compose-password@ep-example-pooler.us-east-1.aws.neon.tech/sentinelops"
    with pytest.raises(ValidationError, match="DATABASE_URL_POOLED"):
        _production(database_url=_DIRECT, database_url_pooled=plain)


def test_migration_dsn_rejects_the_pooler():
    from app.migrate import direct_migration_dsn

    dsn = direct_migration_dsn(_DIRECT)
    assert dsn.startswith("postgresql://")
    assert "-pooler" not in dsn
    assert "not-the-compose-password" not in "migration lock is busy"
    with pytest.raises(RuntimeError, match="pooler"):
        direct_migration_dsn(_POOLED)


def test_database_url_redaction_hides_the_password():
    from app.services.locks import redact_database_url

    shown = redact_database_url("postgresql://app:not-the-compose-password@db.example/sentinelops")
    assert "not-the-compose-password" not in shown
    assert "[redacted]" in shown


def test_pooler_engine_disables_the_asyncpg_statement_cache(monkeypatch):
    from app import db

    captured: dict = {}

    def fake_engine(url, **kwargs):
        captured["url"] = url
        captured["kwargs"] = kwargs
        return object()

    monkeypatch.setattr(db, "create_async_engine", fake_engine)
    monkeypatch.setattr(db, "get_settings", lambda: _production(database_url=_DIRECT, database_url_pooled=_POOLED))
    db._engine()
    host = captured["url"].split("@", 1)[-1]
    assert "pooler" in host
    assert captured["kwargs"]["connect_args"] == {"statement_cache_size": 0}
    assert captured["kwargs"]["pool_size"] == 1
    assert captured["kwargs"]["max_overflow"] == 0


@pytest.mark.asyncio
async def test_production_startup_skips_recovery_without_a_queue(monkeypatch):
    from app.main import app

    called: list[object] = []

    async def recover(pool=None):
        called.append(pool)

    class Down:
        async def ping(self):
            raise ConnectionError("down")

        async def aclose(self):
            return None

    monkeypatch.setattr("app.services.runs.recover_stuck_runs", recover)
    monkeypatch.setattr("app.main.get_settings", lambda: _production())
    import redis.asyncio as redis

    monkeypatch.setattr(redis, "from_url", lambda *_args, **_kwargs: Down())

    async with app.router.lifespan_context(app):
        assert app.state.arq is None
        assert app.state.redis is None
    assert called == []


@pytest.mark.asyncio
async def test_startup_recovers_when_the_queue_is_available(monkeypatch):
    from app.main import app

    seen: list[object] = []
    queue = SimpleNamespace(aclose_calls=0)

    async def aclose():
        queue.aclose_calls += 1

    queue.aclose = aclose

    async def recover(pool=None):
        seen.append(pool)

    class Up:
        async def ping(self):
            return True

        async def aclose(self):
            return None

    monkeypatch.setattr("app.services.runs.recover_stuck_runs", recover)
    monkeypatch.setattr("app.services.runs.close_checkpointer", recover)
    monkeypatch.setattr("app.main.get_settings", lambda: _production())
    import redis.asyncio as redis

    monkeypatch.setattr(redis, "from_url", lambda *_args, **_kwargs: Up())

    async def create_pool(*_args, **_kwargs):
        return queue

    import arq

    monkeypatch.setattr(arq, "create_pool", create_pool)

    async with app.router.lifespan_context(app):
        assert app.state.arq is queue
    assert seen[0] is queue
    assert queue.aclose_calls == 1
