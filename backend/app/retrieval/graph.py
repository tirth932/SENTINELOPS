"""Dependency walks used as a small knowledge graph. No separate graph database."""

from __future__ import annotations


def blast_radius(edges: list[dict], service: str) -> list[str]:
    downstream: dict[str, set[str]] = {}
    upstream: dict[str, set[str]] = {}
    for edge in edges:
        downstream.setdefault(edge["upstream"], set()).add(edge["downstream"])
        upstream.setdefault(edge["downstream"], set()).add(edge["upstream"])
    seen = {service}
    stack = [service]
    while stack:
        current = stack.pop()
        for nxt in downstream.get(current, set()) | upstream.get(current, set()):
            if nxt not in seen:
                seen.add(nxt)
                stack.append(nxt)
    seen.discard(service)
    return sorted(seen)
