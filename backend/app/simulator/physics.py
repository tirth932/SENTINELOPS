"""What the simulated environment actually does when a remediation tool runs.

This is environment physics, not the agent's answer key. Agents never import this module.
"""

from __future__ import annotations


def action_fixes(scenario_key: str, tool: str, arguments: dict) -> bool:
    service = str(arguments.get("service") or "")
    key = str(arguments.get("key") or "")
    if scenario_key in {"pool_exhaustion", "tool_failure"}:
        return tool == "update_demo_configuration" and service == "payment-service" and key == "db_pool_size"
    if scenario_key == "bad_deploy":
        return tool == "rollback_demo_deployment" and service == "payment-service"
    if scenario_key == "high_cpu":
        return tool == "restart_demo_service" and service == "customer-service"
    if scenario_key == "slow_query":
        return (
            tool == "update_demo_configuration"
            and service == "postgres-db"
            and key == "enable_orders_customer_index"
        )
    if scenario_key == "redis_down":
        return tool == "restart_demo_service" and service == "redis"
    if scenario_key == "provider_timeout":
        return (
            tool == "update_demo_configuration"
            and service == "payment-service"
            and key == "provider_fallback"
        )
    if scenario_key == "auth_config":
        return tool == "update_demo_configuration" and service == "auth-service" and key == "jwt_issuer"
    return False
