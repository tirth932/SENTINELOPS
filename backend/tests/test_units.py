"""Focused tests for policy, tools, retrieval, and auth helpers."""

import pytest
from pydantic import ValidationError

from app.agents.report import INSUFFICIENT, scrub, validate_claims
from app.memory.policy import plan_memory_writes
from app.memory.repo import InMemoryMemoryRepository
from app.retrieval.embeddings import HashEmbedding
from app.retrieval.graph import blast_radius
from app.retrieval.rank import reciprocal_rank_fusion
from app.security import hash_password, hash_token, verify_password
from app.simulator.catalog import DEPENDENCIES
from app.simulator.store import InMemoryTelemetryStore
from app.tools.registry import ToolContext, ToolRegistry
from app.tools.schemas import SearchLogsInput


def test_password_hash_and_token_hash():
    stored = hash_password("SentinelDemo!2026")
    assert verify_password("SentinelDemo!2026", stored)
    assert not verify_password("wrong-password", stored)
    assert hash_token("abc") == hash_token("abc")
    assert hash_token("abc") != hash_token("abd")


def test_log_schema_rejects_unknown_fields():
    with pytest.raises(ValidationError):
        SearchLogsInput.model_validate({"incident_id": "1", "shell": "rm -rf"})


def test_investigator_cannot_remediate_and_dry_run_does_not_change_state():
    store = InMemoryTelemetryStore()
    store.bind("inc", "pool_exhaustion")
    registry = ToolRegistry(store, budget=2)
    ctx = ToolContext("inc", "run", "log_analyst", "investigator")

    async def inner():
        denied = await registry.call(
            "restart_demo_service",
            {"incident_id": "inc", "service": "payment-service"},
            ctx,
        )
        assert denied["status"] == "denied"
        planner = ToolContext("inc", "run", "planner", "planner")
        dry = await registry.call(
            "update_demo_configuration",
            {
                "incident_id": "inc",
                "service": "payment-service",
                "key": "db_pool_size",
                "value": "40",
                "dry_run": True,
            },
            planner,
        )
        assert dry["status"] == "ok"
        assert dry["result"]["dry_run"] is True
        assert store.get_health("inc", "payment-service")[0]["status"] == "degraded"

    import asyncio

    asyncio.run(inner())


def test_idempotent_remediation():
    store = InMemoryTelemetryStore()
    store.bind("inc", "redis_down")

    async def inner():
        registry = ToolRegistry(store)
        ctx = ToolContext("inc", "run", "executor", "executor", remediation_authorized=True)
        args = {"incident_id": "inc", "service": "redis", "dry_run": False, "idempotency_key": "same"}
        first = await registry.call("restart_demo_service", args, ctx)
        second = await registry.call("restart_demo_service", args, ctx)
        assert first["result"]["recovered"] is True
        assert second["result"]["idempotent_replay"] is True

    import asyncio

    asyncio.run(inner())


def test_tool_fault_is_reported():
    store = InMemoryTelemetryStore()
    store.bind("inc", "tool_failure")

    async def inner():
        registry = ToolRegistry(store)
        ctx = ToolContext("inc", "run", "log_analyst", "investigator")
        result = await registry.call("search_application_logs", {"incident_id": "inc"}, ctx)
        assert result["status"] == "error"
        assert "timed out" in result["error"]

    import asyncio

    asyncio.run(inner())


def test_budget():
    store = InMemoryTelemetryStore()
    store.bind("inc", "unknown")

    async def inner():
        registry = ToolRegistry(store, budget=1)
        ctx = ToolContext("inc", "run", "log_analyst", "investigator")
        first = await registry.call("search_application_logs", {"incident_id": "inc"}, ctx)
        second = await registry.call("get_service_health", {"incident_id": "inc"}, ctx)
        assert first["status"] == "ok"
        assert second["error"] == "tool budget exceeded"

    import asyncio

    asyncio.run(inner())


def test_scrub_and_claims():
    assert "sk-live" not in scrub("token=sk-live-THISSHOULDNOTBESTORED")
    kept = validate_claims(
        [
            {"text": "real", "evidence_ids": ["ev-1"]},
            {"text": "fake", "evidence_ids": ["ev-missing"]},
            {"text": "empty", "evidence_ids": []},
        ],
        {"ev-1"},
    )
    assert kept == [{"text": "real", "evidence_ids": ["ev-1"]}]
    assert INSUFFICIENT


def test_memory_policy_gates():
    base = {
        "incident_id": "inc",
        "run_id": "run",
        "service_name": "payment-service",
        "verification": {"decision": "supported", "category": "bad_deployment"},
        "recovery": {"checked": True, "recovered": True},
        "approval": {},
        "report": {"root_cause": {"statement": "Error rate rose. token=sk-live-SECRETVALUE"}},
    }
    writes = plan_memory_writes(base)
    assert {item["type"] for item in writes} == {"episodic", "semantic"}
    assert all(item["status"] == "verified" for item in writes)
    assert all("sk-live" not in item["content"] for item in writes)
    failed = plan_memory_writes({**base, "recovery": {"checked": True, "recovered": False}})
    assert {item["type"] for item in failed} == {"episodic"}
    assert failed[0]["outcome"] == "failed"
    unresolved = plan_memory_writes(
        {
            **base,
            "verification": {"decision": "insufficient", "category": None},
            "recovery": {},
        }
    )
    assert unresolved[0]["status"] == "candidate"
    assert all(item["type"] != "procedural" for item in unresolved)


def test_repository_drops_unapproved_procedures_and_duplicates():
    import asyncio

    repo = InMemoryMemoryRepository()

    async def inner():
        draft = {
            "type": "procedural",
            "status": "candidate",
            "title": "guess",
            "content": "do the thing",
            "content_hash": "abc",
        }
        assert await repo.save_many([draft]) == []
        semantic = {
            "type": "semantic",
            "status": "verified",
            "title": "t",
            "content": "c",
            "content_hash": "same",
        }
        assert len(await repo.save_many([semantic, semantic])) == 1

    asyncio.run(inner())


def test_blast_radius_and_embeddings():
    edges = [{"upstream": up, "downstream": down} for up, down in DEPENDENCIES]
    radius = blast_radius(edges, "payment-service")
    assert "postgres-db" in radius
    assert "payment-provider" in radius
    embedder = HashEmbedding()
    first = embedder.embed("pool exhaustion")
    assert len(first) == 384
    assert first == embedder.embed("pool exhaustion")
    fused = reciprocal_rank_fusion([["a", "b"], ["b", "c"]])
    assert fused[0] == "b"


def test_hash_search_finds_keyword_overlap():
    from app.retrieval.search import hybrid_rank

    docs = [
        {"id": "1", "text": "rollback a demo deployment after a bad release"},
        {"id": "2", "text": "how to bake bread"},
    ]
    ranked = hybrid_rank(docs, "rollback deployment", HashEmbedding())
    assert ranked[0]["id"] == "1"
