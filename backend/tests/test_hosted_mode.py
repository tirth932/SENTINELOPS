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
