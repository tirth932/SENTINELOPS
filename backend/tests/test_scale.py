"""Capacity checks inside the existing upload and scan caps."""

from concurrent.futures import ThreadPoolExecutor

from app.files.extract import extract
from scenarios.catalog import by_id
from scenarios.offline import analyze_scenario


def test_one_thousand_lines_are_examined():
    body = "".join(f"2026-04-12T10:00:00Z INFO checkout request completed status=200 n={index}\n" for index in range(1000))
    fragments, _injection = extract("checkout.log", body.encode())
    parent = next(item for item in fragments if item["attributes"].get("role") == "parent")
    assert parent["attributes"]["source_lines"] == 1000
    assert parent["attributes"]["lines_not_examined"] == 0
    assert parent["attributes"]["processing_status"] == "complete"
    assert len(body.encode()) < 10 * 1024 * 1024


def test_two_analyses_do_not_share_a_finding():
    left_scenario = by_id("redis-outage")
    right_scenario = by_id("pool-exhaustion")
    with ThreadPoolExecutor(max_workers=2) as pool:
        left, right = list(pool.map(analyze_scenario, [left_scenario, right_scenario]))
    left_analysis, _left_rows = left
    right_analysis, _right_rows = right
    assert left_analysis is not None and right_analysis is not None
    assert left_analysis["hypotheses"][0]["category"] != right_analysis["hypotheses"][0]["category"]
