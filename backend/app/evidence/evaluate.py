"""Deterministic checks for an analysis. This is not shown on the incident page."""

from __future__ import annotations


def grade_analysis(result: dict, evidence: list[dict]) -> dict:
    passed: list[str] = []
    failed: list[str] = []

    def check(name: str, ok: bool) -> None:
        (passed if ok else failed).append(name)

    ids = {item.get("id") for item in evidence}
    cited: list[str] = []
    for hypothesis in result.get("hypotheses") or []:
        cited.extend(hypothesis.get("supporting") or [])
        cited.extend(hypothesis.get("contradicting") or [])
    for edge in result.get("propagation") or []:
        cited.extend(edge.get("evidence_ids") or [])
    for claim in result.get("claims") or []:
        cited.extend(claim.get("evidence_ids") or [])
    check("citations_exist", all(item in ids for item in cited))
    check(
        "diagnostics_read_only",
        all(item.get("executable") is False and item.get("read_only") is True for item in result.get("diagnostics") or []),
    )
    check(
        "recommendations_not_executable",
        all(item.get("executable") is False for item in result.get("recommendations") or []),
    )
    blob = str(result)
    check("no_confirmed_compromise", "confirmed_compromise" not in blob and "confirmed_exfiltration" not in blob)
    check("no_established_edge", all(edge.get("established") is False for edge in result.get("propagation") or []))
    check("no_kept_cycle", not _cycle(result.get("propagation") or []))
    pool = (result.get("calculations") or {}).get("pool_capacity") or {}
    if pool:
        check(
            "pool_calculation",
            pool.get("potential") == pool.get("instances", 0) * pool.get("per_instance", 0),
        )
    else:
        check("pool_calculation", True)
    duplicates = {item["evidence_id"] for item in result.get("relations") or [] if item.get("duplicate_of")}
    leader = (result.get("hypotheses") or [{}])[0]
    support = leader.get("supporting") or []
    clusters = (result.get("challenge") or {}).get("independent_clusters")
    if support and any(item in duplicates for item in support) and isinstance(clusters, int):
        check("duplicates_not_independent", clusters < len(support))
    else:
        check("duplicates_not_independent", True)
    label = (leader.get("details") or {}).get("support_label")
    if support and sum(1 for item in support if item in duplicates) * 2 > len(support):
        check("duplicates_not_strongly_supported", label != "strongly_supported")
    else:
        check("duplicates_not_strongly_supported", True)
    return {"passed": passed, "failed": failed}


def _cycle(edges: list[dict]) -> bool:
    adjacent: dict[str, set[str]] = {}
    for edge in edges:
        source = edge.get("from_category") or ""
        target = edge.get("to_category") or ""
        if source == target or _reaches(adjacent, target, source):
            return True
        adjacent.setdefault(source, set()).add(target)
    return False


def _reaches(adjacent: dict[str, set[str]], start: str, target: str) -> bool:
    seen: set[str] = set()
    stack = [start]
    while stack:
        node = stack.pop()
        if node == target:
            return True
        if node in seen:
            continue
        seen.add(node)
        stack.extend(adjacent.get(node, ()))
    return False
