"""Incident StateGraph. Parallel analysts join before correlation."""

from __future__ import annotations

import asyncio

from langgraph.graph import END, START, StateGraph
from langgraph.types import Send

from app.agents.nodes import (
    ANALYST_TOOLS,
    approval,
    correlate,
    database_analyst,
    deployment_investigator,
    document_analyst,
    execute,
    infrastructure_analyst,
    knowledge_analyst,
    log_analyst,
    memory_writer,
    metrics_analyst,
    recovery,
    remediation_planner,
    reporter,
    security_analyst,
    supervisor,
    trace_analyst,
    verifier,
    vision_analyst,
)
from app.agents.state import IncidentState
from app.config import get_settings

ANALYSTS = (
    *tuple(ANALYST_TOOLS),
    "vision_analyst",
    "document_analyst",
    "infrastructure_analyst",
    "database_analyst",
    "knowledge_analyst",
    "security_analyst",
)


def route_after_supervisor(state: IncidentState) -> str | list[Send]:
    if state.get("halt"):
        return "reporter"
    plan = [name for name in state.get("plan") or [] if name in ANALYSTS]
    if not plan:
        return "correlate"
    return [Send(name, state) for name in plan]


def route_after_verifier(state: IncidentState) -> str:
    if state.get("halt"):
        return "reporter"
    decision = (state.get("verification") or {}).get("decision")
    if decision == "needs_more":
        return "supervisor"
    verification = state.get("verification") or {}
    if decision == "plausible" or (
        decision == "supported" and verification.get("remediation_appropriate")
    ):
        return "remediation_planner"
    return "reporter"


def route_after_planner(state: IncidentState) -> str:
    plan = state.get("remediation_plan") or {}
    if plan.get("executable"):
        return "approval"
    return "reporter"


def route_after_approval(state: IncidentState) -> str:
    if (state.get("approval") or {}).get("decision") == "approve":
        return "execute"
    return "reporter"


def _publishing(fn):
    async def wrapped(state, config):
        delta = await fn(state, config)
        emit = (config.get("configurable") or {}).get("emit")
        if emit is not None:
            for event in delta.get("events") or []:
                maybe = emit({**event, "incident_id": state["incident_id"], "run_id": state["run_id"]})
                if hasattr(maybe, "__await__"):
                    await maybe
        return delta

    wrapped.__name__ = fn.__name__
    return wrapped


def _limited(fn):
    async def wrapped(state, config):
        try:
            return await asyncio.wait_for(fn(state, config), get_settings().agent_timeout_seconds)
        except TimeoutError:
            summary = f"{fn.__name__} timed out. The investigation continued without this result."
            return {
                "steps": 1,
                "errors": [summary],
                "events": [{"agent": fn.__name__, "kind": "tool_failed", "message": summary, "payload": {}}],
                "tasks": [{"agent": fn.__name__, "status": "failed", "summary": summary, "payload": {"timeout": True, "error": "TimeoutError"}}],
                "findings": [{"agent": fn.__name__, "summary": summary, "ok": False}],
            }

    wrapped.__name__ = fn.__name__
    return wrapped


def build_graph(checkpointer):
    graph = StateGraph(IncidentState)
    graph.add_node("supervisor", _publishing(supervisor))
    graph.add_node("log_analyst", _publishing(_limited(log_analyst)))
    graph.add_node("metrics_analyst", _publishing(_limited(metrics_analyst)))
    graph.add_node("trace_analyst", _publishing(_limited(trace_analyst)))
    graph.add_node("deployment_investigator", _publishing(_limited(deployment_investigator)))
    graph.add_node("vision_analyst", _publishing(_limited(vision_analyst)))
    graph.add_node("document_analyst", _publishing(_limited(document_analyst)))
    graph.add_node("infrastructure_analyst", _publishing(_limited(infrastructure_analyst)))
    graph.add_node("database_analyst", _publishing(_limited(database_analyst)))
    graph.add_node("knowledge_analyst", _publishing(_limited(knowledge_analyst)))
    graph.add_node("security_analyst", _publishing(_limited(security_analyst)))
    graph.add_node("correlate", _publishing(correlate))
    graph.add_node("verifier", _publishing(verifier))
    graph.add_node("remediation_planner", _publishing(remediation_planner))
    graph.add_node("approval", _publishing(approval))
    graph.add_node("execute", _publishing(execute))
    graph.add_node("recovery", _publishing(recovery))
    graph.add_node("reporter", _publishing(reporter))
    graph.add_node("memory_writer", _publishing(memory_writer))

    graph.add_edge(START, "supervisor")
    graph.add_conditional_edges(
        "supervisor",
        route_after_supervisor,
        [*ANALYSTS, "correlate", "reporter"],
    )
    for name in ANALYSTS:
        graph.add_edge(name, "correlate")
    graph.add_edge("correlate", "verifier")
    graph.add_conditional_edges(
        "verifier",
        route_after_verifier,
        ["supervisor", "remediation_planner", "reporter"],
    )
    graph.add_conditional_edges("remediation_planner", route_after_planner, ["approval", "reporter"])
    graph.add_conditional_edges("approval", route_after_approval, ["execute", "reporter"])
    graph.add_edge("execute", "recovery")
    graph.add_edge("recovery", "reporter")
    graph.add_edge("reporter", "memory_writer")
    graph.add_edge("memory_writer", END)
    return graph.compile(checkpointer=checkpointer)
