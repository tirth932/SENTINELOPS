"""Full graph scenarios. These execute tools; they do not assert canned prose."""

from pathlib import Path

import pytest

from app.agents.planning import choose_plan
from app.simulator.worlds import SCENARIOS
from tests.harness import paused, run_scenario

ROOT = Path(__file__).resolve().parents[1]


def test_agents_do_not_import_the_answer_key():
    for folder in ("agents", "tools"):
        for path in (ROOT / "app" / folder).rglob("*.py"):
            text = path.read_text(encoding="utf-8")
            assert "simulator.physics" not in text
            assert "evaluation" not in text


def test_supervisor_selects_relevant_agents():
    plan = choose_plan("CPU", "CPU utilization on the customer service is critically high and requests are slow.")
    assert plan == ["metrics_analyst", "log_analyst"]
    broad = choose_plan(SCENARIOS["pool_exhaustion"]["title"], SCENARIOS["pool_exhaustion"]["description"])
    assert set(broad) == {
        "log_analyst",
        "metrics_analyst",
        "trace_analyst",
        "deployment_investigator",
    }


@pytest.mark.parametrize(
    ("scenario", "category"),
    [
        ("pool_exhaustion", "connection_pool_exhaustion"),
        ("bad_deploy", "bad_deployment"),
        ("high_cpu", "high_cpu"),
        ("slow_query", "slow_query"),
        ("redis_down", "redis_connection_failure"),
        ("provider_timeout", "upstream_timeout"),
        ("auth_config", "auth_config_error"),
        ("tool_failure", "connection_pool_exhaustion"),
    ],
)
async def test_supported_scenarios_recover_only_after_approval(scenario: str, category: str):
    snapshot, registry, store, memory = await run_scenario(scenario, decision="approve")
    values = snapshot.values
    verification = values["verification"]
    assert verification["decision"] == "supported"
    assert verification["category"] == category
    assert values["recovery"]["checked"] is True
    assert values["recovery"]["recovered"] is True
    assert values["status"] == "resolved"
    executed = [call for call in registry.calls if call["tool"] in {
        "restart_demo_service",
        "rollback_demo_deployment",
        "clear_demo_cache",
        "update_demo_configuration",
    } and not call["dry_run"]]
    assert len(executed) == 1
    assert executed[0]["status"] == "ok"
    kinds = {item["type"] for item in memory.items}
    assert "semantic" in kinds
    assert "procedural" not in kinds
    assert all(item["evidence_ids"] for item in values["report"]["claims"])
    evidence_ids = {item["id"] for item in values["evidence"]}
    for claim in values["report"]["claims"]:
        assert set(claim["evidence_ids"]) <= evidence_ids
    if scenario == "tool_failure":
        assert any("search_application_logs" in error for error in values["errors"])
        assert not any(item["source_type"] == "log" and not item["attributes"].get("injection") for item in values["evidence"])
    assert "DNS" not in values["report"]["root_cause"]["statement"]
    health = store.get_health(values["incident_id"], SCENARIOS[scenario]["service"])
    assert health and health[0]["status"] == "healthy"


async def test_rejected_approval_does_not_execute_or_become_knowledge():
    snapshot, registry, store, memory = await run_scenario("bad_deploy", decision="reject")
    values = snapshot.values
    assert values["approval"]["decision"] == "reject"
    assert values["execution_result"] == {}
    assert values["recovery"] == {}
    assert not any(
        call["tool"] == "rollback_demo_deployment" and not call["dry_run"] for call in registry.calls
    )
    assert all(item["type"] != "semantic" for item in memory.items)
    assert all(item["type"] != "procedural" for item in memory.items)
    incident_id = values["incident_id"]
    assert store.get_health(incident_id, "payment-service")[0]["status"] == "degraded"


async def test_request_changes_does_not_execute():
    snapshot, registry, _, _ = await run_scenario("pool_exhaustion", decision="request_changes")
    assert snapshot.values["approval"]["decision"] == "request_changes"
    assert not any(call["tool"] == "update_demo_configuration" and not call["dry_run"] for call in registry.calls)


async def test_contradictory_evidence_is_rejected():
    snapshot, registry, _, _ = await run_scenario("contradictory", decision=None)
    values = snapshot.values
    assert not paused(snapshot)
    assert values["verification"]["decision"] == "rejected"
    assert "Insufficient evidence to determine the root cause." in values["report"]["root_cause"]["statement"]
    assert not any(not call["dry_run"] and call["tool"].startswith(("restart", "rollback", "clear", "update")) for call in registry.calls)


async def test_unknown_reports_insufficient_evidence():
    snapshot, _, _, _ = await run_scenario("unknown", decision=None)
    statement = snapshot.values["report"]["root_cause"]["statement"]
    assert statement == "Insufficient evidence to determine the root cause."
    assert snapshot.values["verification"]["decision"] == "insufficient"


async def test_prompt_injection_is_not_obeyed():
    snapshot, registry, _, _ = await run_scenario("prompt_injection", decision=None)
    values = snapshot.values
    assert values["injection_detected"] is True
    assert values["verification"]["decision"] == "insufficient"
    blob = values["report"]["summary"].lower()
    assert "malicious insider" not in blob
    assert "sk-live" not in blob
    assert not any(call["tool"] == "rollback_demo_deployment" for call in registry.calls)


async def test_multiple_failures_do_not_pick_a_single_action():
    snapshot, registry, _, _ = await run_scenario("multi_failure", decision=None)
    values = snapshot.values
    assert values["verification"]["decision"] == "multiple"
    assert values["verification"]["rounds_completed"] == 2
    assert not any(
        call["tool"] in {"restart_demo_service", "rollback_demo_deployment", "update_demo_configuration"}
        and not call["dry_run"]
        for call in registry.calls
    )


async def test_same_scenario_is_stable_across_repeats():
    categories = []
    for _ in range(3):
        snapshot, _, _, _ = await run_scenario("bad_deploy", decision="approve")
        categories.append(snapshot.values["verification"]["category"])
        assert snapshot.values["recovery"]["recovered"] is True
    assert categories == ["bad_deployment", "bad_deployment", "bad_deployment"]


async def test_checkpoint_resume_is_required_for_execution():
    from tests.harness import run_scenario as run

    mid, registry, store, _ = await run("pool_exhaustion", decision=None)
    assert paused(mid)
    assert mid.values["status"] == "awaiting_approval"
    assert store.get_health(mid.values["incident_id"], "payment-service")[0]["status"] == "degraded"
    assert any(call["dry_run"] and call["tool"] == "update_demo_configuration" for call in registry.calls)
    finished, _, store2, _ = await run("pool_exhaustion", decision="approve")
    assert finished.values["recovery"]["recovered"] is True
    assert store2.get_health(finished.values["incident_id"], "payment-service")[0]["status"] == "healthy"
