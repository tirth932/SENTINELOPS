"""Clock skew needs two independent rows. A copy is not a second clock."""

from __future__ import annotations

from app.evidence.relate import apply_relations
from scenarios.catalog import by_id
from scenarios.offline import analyze_scenario
from scenarios.transforms import clock_skew


def _row(evidence_id: str, content: str, timestamp: str, **attributes: object) -> dict:
    return {
        "id": evidence_id,
        "content": content,
        "timestamp": timestamp,
        "source_type": "log",
        "service": "checkout",
        "attributes": dict(attributes),
    }


def _kinds(notes: list[dict]) -> set[str]:
    return {str(item.get("kind") or "") for item in notes}


def test_two_distinct_rows_disclose_skew_and_keep_the_cause():
    scenario = by_id("redis-outage")
    base, _evidence = analyze_scenario(scenario)
    assert base is not None
    changed = dict(scenario)
    changed["files"] = clock_skew(dict(scenario["files"]))
    body = changed["files"]["checkout-app.log"]
    assert body.count("request_id=skew-1") == 2
    assert "2026-04-12T12:05:00Z" in body
    assert "2026-04-12T12:02:04Z" in body
    analysis, _evidence = analyze_scenario(changed)
    assert analysis is not None
    assert analysis["leading_category"] == base["leading_category"]
    assert analysis["decision"] == base["decision"]
    assert "clock_skew" in _kinds(analysis["conflicts"])
    assert "clock_skew" in _kinds(analysis["timestamp_notes"])


def test_one_tagged_row_does_not_disclose_skew():
    _rows, _notes, skew = apply_relations(
        [
            _row(
                "only",
                "2026-04-12T12:05:00Z ERROR checkout redis connection refused request_id=skew-1",
                "2026-04-12T12:05:00Z",
                request_id="skew-1",
                timezone_known=True,
            )
        ]
    )
    assert "clock_skew" not in _kinds(skew)


def test_two_rows_without_a_shared_id_do_not_disclose_skew():
    _rows, _notes, skew = apply_relations(
        [
            _row("a", "2026-04-12T12:02:00Z ERROR checkout redis connection refused", "2026-04-12T12:02:00Z", timezone_known=True),
            _row("b", "2026-04-12T12:05:00Z ERROR checkout redis dial tcp connection refused", "2026-04-12T12:05:00Z", timezone_known=True),
        ]
    )
    assert "clock_skew" not in _kinds(skew)


def test_an_unzoned_timestamp_stays_unknown():
    rows, _notes, skew = apply_relations(
        [
            _row(
                "naive",
                "2026-04-12 12:02:00 ERROR checkout redis connection refused",
                "",
                timestamp_original="2026-04-12 12:02:00",
                timezone_known=False,
            )
        ]
    )
    assert rows[0]["timestamp"] == ""
    assert "Z" not in str(rows[0]["attributes"].get("timestamp_original"))
    assert "clock_skew" not in _kinds(skew)
    assert any(item.get("kind") == "timezone_unknown" for item in skew)


def test_duplicate_rows_are_not_a_second_observation():
    rows, _notes, skew = apply_relations(
        [
            _row(
                "a",
                "2026-04-12T12:02:00Z ERROR checkout redis connection refused request_id=skew-1",
                "2026-04-12T12:02:00Z",
                request_id="skew-1",
                timezone_known=True,
            ),
            _row(
                "b",
                "2026-04-12T12:05:00Z ERROR checkout redis connection refused request_id=skew-1",
                "2026-04-12T12:05:00Z",
                request_id="skew-1",
                timezone_known=True,
            ),
        ]
    )
    copies = [item for item in rows if item["attributes"].get("duplicate_of")]
    assert len(copies) == 1
    assert "clock_skew" not in _kinds(skew)


def test_skew_does_not_reorder_the_finding():
    scenario = by_id("redis-outage")
    base, _evidence = analyze_scenario(scenario)
    changed = dict(scenario)
    changed["files"] = clock_skew(dict(scenario["files"]))
    analysis, evidence = analyze_scenario(changed)
    assert base is not None and analysis is not None
    assert analysis["leading_category"] == "redis_connection_failure"
    stamps = [item.get("timestamp") for item in evidence if item.get("timestamp")]
    assert stamps.count("2026-04-12T12:05:00+00:00") + stamps.count("2026-04-12T12:05:00Z") >= 1
    assert any(item.get("timestamp") in {"2026-04-12T12:02:04+00:00", "2026-04-12T12:02:04Z"} for item in evidence)
