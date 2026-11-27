"""Read-only tests that separate the top two hypotheses. Nothing here is executed."""

from __future__ import annotations


def plan_test(hypotheses: list[dict]) -> list[dict]:
    if not hypotheses:
        return []
    leader = hypotheses[0]
    alternate = hypotheses[1] if len(hypotheses) > 1 else None
    pair = {leader["category"], alternate["category"] if alternate else ""}
    if pair >= {"connection_pool_exhaustion", "connection_leak"} and alternate:
        name = "Separate pool capacity from a leak"
        objective = "Determine whether connections are being retained rather than returned."
        required = (
            "Pool checked-out count, checked-in count, checkout duration, connection timeout frequency, "
            "PostgreSQL session age, idle-in-transaction sessions, and the connection count over the same window."
        )
        expected = (
            "A growing checked-out count with check-ins that do not keep up supports a possible leak. "
            "High counts with matching check-ins fit demand or pool capacity. A high total alone does not prove a leak."
        )
        inconclusive = "One snapshot, or counters that are not from the same pool, leaves the question open."
    elif "upstream_timeout" in pair and "connection_pool_exhaustion" in pair:
        name = "Check the dependency before resizing the pool"
        objective = "See whether connection pressure follows an upstream timeout and a retry increase."
        required = "The dependency's latency and the application's retry or worker concurrency for the same trace or minute."
        expected = "Timeouts and retries precede the connection refusals if the pool pressure is a consequence."
        inconclusive = "Without retry or worker telemetry, the timeout can precede the refusals without explaining them."
    elif "bad_deployment" in pair:
        name = "Compare errors before and after the revision"
        objective = "See whether the cited errors exist before the deploy record."
        required = "Error counts for the 30 minutes before and after the cited revision."
        expected = "Errors that already exist before the revision contradict the deploy as the trigger."
        inconclusive = "A deploy during an ongoing failure can still contribute later, but it is not the original trigger."
    else:
        name = f"Test {leader['category'].replace('_', ' ')} against the next hypothesis"
        objective = "Collect the observation that the leading hypothesis says would reject it."
        required = (leader.get("details") or {}).get("reject_if", ["The measurement named on the hypothesis."])[0]
        expected = (leader.get("details") or {}).get("confirm_if", [required])[0]
        inconclusive = "If the cited measurement is missing, the hypothesis stays unresolved."
    return [
        {
            "name": name,
            "objective": objective,
            "required_evidence": required,
            "confirms": [leader["category"]],
            "rejects": [alternate["category"]] if alternate else [],
            "supports_if": (leader.get("details") or {}).get("confirm_if", [expected])[0],
            "rejects_if": (leader.get("details") or {}).get("reject_if", [required])[0],
            "inconclusive": inconclusive,
            "expected_observation": expected,
            "priority": "high" if alternate else "medium",
            "effort": "low",
            "risk": "Read-only. Collecting the wrong snapshot wastes time and does not change production.",
            "read_only": True,
            "executable": False,
            "permission": "An engineer with read access to the cited service runs this. The investigation does not.",
            "why": (
                f"The leading idea is {leader['category'].replace('_', ' ')}. "
                + (
                    f"The next idea is {alternate['category'].replace('_', ' ')}. This test is meant to separate them."
                    if alternate
                    else "No second hypothesis is available to separate."
                )
            ),
        }
    ]
