"""Provider-independent model access. Investigation facts do not come from this layer."""

from __future__ import annotations

import time
from typing import Protocol

from pydantic import BaseModel

from app.config import Settings


class ModelProvider(Protocol):
    name: str
    model: str

    async def narrate(self, system: str, user: str, *, max_tokens: int | None = None) -> tuple[str, dict]: ...


async def complete_json(provider: ModelProvider, system: str, user: str, model: type[BaseModel], *, max_tokens: int | None = None):
    """Validate a JSON reply. One retry, then the caller keeps the deterministic result."""

    import json

    usage_total = {"input_tokens": 0, "output_tokens": 0}
    for _ in range(2):
        raw, usage = await provider.narrate(system, user, max_tokens=max_tokens)
        usage_total["input_tokens"] += int(usage.get("input_tokens") or 0)
        usage_total["output_tokens"] += int(usage.get("output_tokens") or 0)
        start = raw.find("{")
        end = raw.rfind("}")
        if start < 0 or end <= start:
            continue
        try:
            parsed = json.loads(raw[start : end + 1])
            return model.model_validate(parsed), usage_total
        except (json.JSONDecodeError, ValueError, TypeError):
            continue
    return None, usage_total


class DeterministicProvider:
    """No network call. Used by tests, CI, and whenever a live key is absent."""

    name = "deterministic"
    model = "rules-v1"

    async def narrate(self, system: str, user: str, *, max_tokens: int | None = None) -> tuple[str, dict]:
        del system, user, max_tokens
        return "", {"input_tokens": 0, "output_tokens": 0}


class GroqProvider:
    def __init__(self, settings: Settings) -> None:
        from langchain_groq import ChatGroq
        from pydantic import SecretStr

        self.name = "groq"
        self.model = settings.groq_model
        self._settings = settings
        self._llm = ChatGroq(
            api_key=SecretStr(settings.groq_api_key) if settings.groq_api_key else None,
            model=settings.groq_model,
            temperature=settings.llm_temperature,
            max_tokens=settings.llm_max_tokens,
            timeout=settings.llm_timeout_seconds,
        )

    async def narrate(self, system: str, user: str, *, max_tokens: int | None = None) -> tuple[str, dict]:
        from langchain_core.messages import HumanMessage, SystemMessage

        started = time.perf_counter()
        try:
            llm = self._llm if max_tokens is None else self._llm.bind(max_tokens=max_tokens)
            message = await llm.ainvoke([SystemMessage(content=system), HumanMessage(content=user)])
        except Exception as exc:
            from app.logging import log

            log.warning(
                "llm_call",
                provider=self.name,
                model=self.model,
                duration_ms=round((time.perf_counter() - started) * 1000, 3),
                outcome="error",
                error_category="llm",
                error_type=exc.__class__.__name__,
            )
            raise
        usage = dict(getattr(message, "usage_metadata", None) or {})
        from app.logging import log

        log.info(
            "llm_call",
            provider=self.name,
            model=self.model,
            duration_ms=round((time.perf_counter() - started) * 1000, 3),
            outcome="ok",
            input_tokens=int(usage.get("input_tokens") or 0),
            output_tokens=int(usage.get("output_tokens") or 0),
        )
        return str(message.content or ""), {
            "input_tokens": int(usage.get("input_tokens") or 0),
            "output_tokens": int(usage.get("output_tokens") or 0),
        }


def build_provider(settings: Settings) -> ModelProvider:
    if settings.app_env == "production":
        if settings.llm_provider != "deterministic":
            raise RuntimeError("LLM_PROVIDER must be deterministic in production.")
        return DeterministicProvider()
    if settings.live_llm_configured:
        return GroqProvider(settings)
    return DeterministicProvider()


def estimate_cost(settings: Settings, usage: dict) -> float:
    input_tokens = float(usage.get("input_tokens") or 0)
    output_tokens = float(usage.get("output_tokens") or 0)
    return (
        input_tokens / 1_000_000 * settings.groq_input_cost_per_million
        + output_tokens / 1_000_000 * settings.groq_output_cost_per_million
    )
