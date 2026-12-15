"""Evidence has to support the claim. These tests do not call a model."""

from __future__ import annotations

from app.agents.report import build_report
from app.evidence.engine import analyze_evidence
from app.evidence.grounding import guard_answer, verify_claim, verify_hypothesis
from app.services.followups import answer_question_full, deterministic_followup, record_text

POOL = [
    "2026-04-12T10:18:01Z ERROR checkout sqlalchemy.exc.TimeoutError: QueuePool limit of size 1 overflow 0 reached, connection timed out",
    "2026-04-12T10:18:02Z INFO checkout database connection checkout",
    "2026-04-12T10:18:03Z INFO checkout graph execution started",
    "2026-04-12T10:18:04Z INFO checkout another request waiting for a database connection",
    "2026-04-12T10:18:05Z ERROR checkout database pool timeout",
    "2026-04-12T10:18:06Z INFO checkout connection returned to the pool held_duration_ms=45000",
    "2026-04-12T10:18:07Z ERROR checkout redis unavailable",
]


def _rows(lines: list[str]) -> list[dict]:
    return [
        {
            "id": f"ev-{index}",
            "source_type": "log",
            "content": line,
            "timestamp": "2026-04-12T10:18:00Z",
            "attributes": {"timezone_known": True, "filename": "app.log"},
            "service": "checkout",
        }
        for index, line in enumerate(lines, start=1)
    ]


def _report(result: dict, evidence: list[dict]) -> dict:
    return build_report(
        {
            "title": "Checkout pool",
            "service_name": "checkout",
            "evidence": evidence,
            "mode": "real",
            "verification": {
                "decision": result["decision"],
                "category": result["category"],
                "hypothesis": result["hypotheses"][0],
                "claims": result["claims"],
            },
            "analysis": result,
        }
    )


def test_pool_exhaustion_is_not_a_slow_query():
    evidence = _rows(POOL)
    result = analyze_evidence(evidence, title="Checkout pool", description="Requests wait.")
    assert result is not None
    assert result["leading_category"] == "connection_pool_exhaustion"
    assert result["decision"] == "supported"
    by_category = {item["category"]: item for item in result["hypotheses"]}
    assert by_category["connection_pool_exhaustion"]["details"]["verification_status"] == "verified"
    assert "slow_query" not in by_category or by_category["slow_query"]["details"]["verification_status"] != "verified"
    assert "lock_contention" not in by_category or by_category["lock_contention"]["details"]["verification_status"] != "verified"
    assert "missing_index" not in by_category
    report = _report(result, evidence)
    summary = report["summary"].lower()
    assert "connection pool" in summary
    assert "verified cause" in summary
    assert "slow query" not in summary
    assert "hold a lock" not in summary


def test_connection_hold_is_not_query_execution():
    evidence = _rows(POOL)
    result = analyze_evidence(evidence, title="Checkout pool", description="Requests wait.")
    assert result is not None
    text = " ".join(claim["text"] for claim in result["claims"]).lower()
    assert "graph execution" in text
    assert "returned to the pool" in text or "checked out" in text
    assert "no sql statement" in text
    assert "ran throughout" not in text
    assert "query ran" not in text


def test_measured_sql_can_be_a_slow_query():
    evidence = _rows(
        [
            "2026-04-12T10:00:00Z ERROR checkout slow query duration_ms=4200 query=SELECT * FROM orders WHERE customer_id=$1",
            "2026-04-12T10:00:04Z ERROR checkout slow query duration: 5100 ms query=SELECT * FROM orders WHERE customer_id=$1",
        ]
    )
    result = analyze_evidence(evidence, title="Slow orders", description="Reads are slow.")
    assert result is not None
    slow = next(item for item in result["hypotheses"] if item["category"] == "slow_query")
    assert slow["details"]["verification_status"] == "verified"
    assert set(slow["supporting"]) <= {"ev-1", "ev-2"}
    assert result["decision"] == "supported"
    assert result["category"] == "slow_query"


def test_lock_contention_needs_a_blocking_session():
    waiting = analyze_evidence(_rows(["2026-04-12T10:00:00Z ERROR orders lock wait timeout on invoices"]), title="Locks", description="Updates wait.")
    assert waiting is not None
    lock = next(item for item in waiting["hypotheses"] if item["category"] == "lock_contention")
    assert lock["details"]["verification_status"] != "verified"
    assert waiting["decision"] != "supported"

    blocked = analyze_evidence(
        _rows(
            [
                "2026-04-12T10:00:00Z ERROR orders lock wait timeout on invoices",
                "2026-04-12T10:00:02Z ERROR orders blocked by transaction 42 blocking_pid=17",
            ]
        ),
        title="Locks",
        description="Updates wait.",
    )
    assert blocked is not None
    verified = next(item for item in blocked["hypotheses"] if item["category"] == "lock_contention")
    assert verified["details"]["verification_status"] == "verified"
    assert "ev-2" in verified["supporting"]


def test_index_advice_requires_a_plan_and_index_metadata():
    evidence = _rows(
        [
            "2026-04-12T10:00:00Z INFO db SELECT * FROM orders WHERE customer_id=$1 JOIN users ON users.id = orders.user_id",
            "2026-04-12T10:00:01Z INFO db EXPLAIN ANALYZE Seq Scan on orders Filter: (customer_id = $1) Rows Removed by Filter: 1000",
            "2026-04-12T10:00:02Z INFO db pg_indexes orders indexdef CREATE INDEX orders_pkey ON orders (id)",
        ]
    )
    result = analyze_evidence(evidence, title="Plans", description="A scan is attached.")
    assert result is not None
    missing = next(item for item in result["hypotheses"] if item["category"] == "missing_index")
    assert missing["details"]["verification_status"] == "verified"
    advice = " ".join(item["description"] for item in result["recommendations"]).lower()
    assert "orders" in advice
    assert "customer_id" in advice

    slow_only = analyze_evidence(
        _rows(
            [
                "2026-04-12T10:00:00Z ERROR checkout slow query duration: 4200 ms query=SELECT * FROM orders WHERE customer_id=$1",
                "2026-04-12T10:00:04Z ERROR checkout slow query duration: 5100 ms query=SELECT * FROM orders WHERE customer_id=$1",
            ]
        ),
        title="Slow orders",
        description="Reads are slow.",
    )
    assert slow_only is not None
    slow_advice = " ".join(item["description"] for item in slow_only["recommendations"]).lower()
    assert "index" not in slow_advice
    assert not any(item["category"] == "missing_index" for item in slow_only["hypotheses"])


def test_followup_does_not_repeat_an_unsupported_slow_query():
    evidence = _rows(POOL)
    record = {
        "evidence": evidence,
        "context": {"title": "Checkout pool"},
        "report": {
            "summary": "The verified cause on the affected service is slow query.",
            "root_cause": {
                "status": "supported",
                "category": "slow_query",
                "statement": "At least one cited statement or span spent long enough to hold a lock or a connection.",
            },
        },
    }
    answer = deterministic_followup("Show me the exact SQL statement and execution duration.", record)
    assert answer is not None
    lowered = answer.lower()
    assert "does not contain" in lowered
    assert "sql statement" in lowered
    assert "execution duration" in lowered
    assert "verified cause" not in lowered
    assert "hold a lock" not in lowered
    for question in (
        "What is the exact query duration?",
        "What was the blocking session?",
        "Show me the EXPLAIN plan",
        "What index name should I create?",
    ):
        reply = deterministic_followup(question, record)
        assert reply is not None, question
        assert "99999" not in reply
        assert "select secret" not in reply.lower()
        assert "does not" in reply.lower() or "missing evidence" in reply.lower()
    held_ok, held_reasons = guard_answer("The query duration_ms=45000.", evidence, {"connection_pool_exhaustion"})
    assert held_ok is False
    assert held_reasons
    pid_ok, pid_reasons = guard_answer("The blocking pid is 4242.", evidence, {"connection_pool_exhaustion"})
    assert pid_ok is False
    assert pid_reasons
    ok, reasons = guard_answer(
        "The verified cause is a slow query lasting 99999 ms. SELECT secret FROM nowhere",
        evidence,
        {"connection_pool_exhaustion"},
    )
    assert ok is False
    assert reasons


def test_pool_logs_do_not_recommend_an_index():
    answer = deterministic_followup(
        "Which database index should I create?",
        {"evidence": _rows(POOL), "report": {"root_cause": {"category": "slow_query"}}, "context": {}},
    )
    assert answer is not None
    lowered = answer.lower()
    assert "does not support an index" in lowered
    assert "explain analyze" in lowered
    assert "create index" not in lowered


def test_unrelated_and_unknown_citations_are_rejected():
    evidence = {row["id"]: row for row in _rows(POOL)}
    unrelated = verify_claim(
        {
            "text": "The verified slow query took 45000 ms.",
            "evidence_ids": ["ev-1"],
            "classification": "observed",
            "support": "observed",
            "claim_type": "root_cause",
        },
        evidence,
    )
    assert unrelated is None
    unknown = verify_claim(
        {"text": "QueuePool limit of size 1 overflow 0 reached.", "evidence_ids": ["ev-missing"], "classification": "observed"},
        evidence,
    )
    assert unknown is None
    quoted = verify_claim(
        {
            "text": 'The pool failed. "this quote was not in the file"',
            "evidence_ids": ["ev-1"],
            "classification": "hypothesis",
            "claim_type": "hypothesis",
        },
        evidence,
    )
    assert quoted is None


def test_saved_answers_stay_context_and_usage_is_returned():
    evidence = _rows(POOL)
    text = record_text(
        {
            "evidence": evidence,
            "context": {"title": "Checkout pool"},
            "report": {"summary": "The verified cause is slow query."},
            "conversation": [{"role": "assistant", "text": "The verified cause is a slow SQL query."}],
        }
    )
    assert "Source evidence" in text
    assert "NOT evidence" in text
    assert "connection_pool_exhaustion (verified)" in text
    assert "slow_query (verified)" not in text
    assert "The verified cause is slow query." in text


async def test_a_misleading_model_answer_is_replaced(monkeypatch):
    class Fake:
        name = "groq"

        async def narrate(self, *_args, **_kwargs):
            return "The verified cause is a slow query lasting 99999 ms.", {"input_tokens": 3, "output_tokens": 4}

    monkeypatch.setattr("app.services.followups.build_provider", lambda _settings: Fake())
    result = await answer_question_full(
        "Why did checkout fail?",
        {
            "evidence": _rows(POOL),
            "context": {"title": "Checkout pool"},
            "report": {"summary": "The verified cause is slow query.", "root_cause": {"statement": "slow query"}},
        },
    )
    assert "99999" not in result["text"]
    assert result["grounding"]["accepted"] is False
    assert result["usage"]["input_tokens"] == 3
    assert result["usage"]["output_tokens"] == 4


def _status(lines: list[str], **attributes: object) -> str | None:
    evidence = _rows(lines)
    for row in evidence:
        row["attributes"] = {**row["attributes"], **attributes}
    result = analyze_evidence(evidence, title="Query", description="Duration.")
    if result is None:
        return None
    slow = [item for item in result["hypotheses"] if item["category"] == "slow_query"]
    if not slow:
        return None
    return slow[0]["details"]["verification_status"]


def test_query_duration_without_sql_is_not_verified():
    status = _status(
        [
            "2026-04-12T10:00:00Z WARN checkout query duration: 1800 ms",
            "2026-04-12T10:00:04Z WARN checkout query duration: 2400 ms",
        ]
    )
    assert status in {"hypothesis", "insufficient_evidence"}
    result = analyze_evidence(
        _rows(["2026-04-12T10:00:00Z WARN checkout query duration: 1800 ms", "2026-04-12T10:00:04Z WARN checkout query duration: 2400 ms"]),
        title="Query",
        description="Duration.",
    )
    assert result is not None
    slow = next(item for item in result["hypotheses"] if item["category"] == "slow_query")
    assert "sql" in " ".join(slow.get("missing") or []).lower() or "sql" in slow["description"].lower()


def test_sql_without_duration_is_not_a_slow_query():
    status = _status(["2026-04-12T10:00:00Z INFO SELECT * FROM orders WHERE id=$1"])
    assert status != "verified"


def test_sql_and_duration_on_unrelated_rows_are_not_a_slow_query():
    status = _status(
        [
            "2026-04-12T10:00:00Z INFO SELECT * FROM orders WHERE id=$1",
            "2026-04-12T10:00:04Z WARN checkout query duration: 1800 ms",
        ]
    )
    assert status != "verified"


def test_sql_and_duration_on_one_row_can_be_verified():
    status = _status(
        [
            "2026-04-12T10:00:00Z ERROR slow query duration_ms=4200 query=SELECT * FROM orders WHERE id=$1",
            "2026-04-12T10:00:04Z ERROR duration_ms=5100 query=SELECT * FROM orders WHERE id=$1",
        ]
    )
    assert status == "verified"


def test_hold_checkout_graph_and_request_durations_are_not_slow_queries():
    for line in (
        "2026-04-12T10:00:00Z INFO connection returned held_duration_ms=45000",
        "2026-04-12T10:00:00Z INFO checkout_duration_ms=45000",
        "2026-04-12T10:00:00Z INFO graph execution started duration_ms=45000",
        "2026-04-12T10:00:00Z INFO request duration_ms=8000 path=/checkout",
        "2026-04-12T10:00:00Z INFO duration_ms=1800",
        "2026-04-12T10:00:00Z INFO execution took 1800 ms",
    ):
        assert _status([line, line]) != "verified"


def test_linked_trace_can_join_sql_and_duration_and_an_unrelated_pair_cannot():
    sql = {"id": "ev-sql", "content": "SELECT * FROM orders WHERE id=$1", "attributes": {"trace_id": "trace-9"}, "source_type": "log"}
    duration = {"id": "ev-ms", "content": "query duration: 1800 ms", "attributes": {"trace_id": "trace-9"}, "source_type": "log"}
    other = {"id": "ev-other", "content": "query duration: 1800 ms", "attributes": {"trace_id": "trace-other"}, "source_type": "log"}
    linked = {"category": "slow_query", "supporting": ["ev-sql", "ev-ms"], "details": {"classification": "observed"}, "confidence": "high"}
    verify_hypothesis(linked, {"ev-sql": sql, "ev-ms": duration})
    assert linked["details"]["verification_status"] == "verified"
    split = {"category": "slow_query", "supporting": ["ev-sql", "ev-other"], "details": {"classification": "observed"}, "confidence": "high"}
    verify_hypothesis(split, {"ev-sql": sql, "ev-other": other})
    assert split["details"]["verification_status"] != "verified"


def test_paraphrased_causes_are_rejected_and_negations_remain():
    evidence = _rows(POOL)
    verified = {"connection_pool_exhaustion"}
    rejected = [
        "I verified the database statement is responsible.",
        "The database statement caused the incident.",
        "The query was the underlying reason.",
        "Database execution triggered the outage.",
        "The slow SQL explains the errors.",
        "This was caused by database execution delays.",
        "There is no verified slow query. The database statement caused the incident.",
        "The verified cause is a slow query lasting 99999 ms. SELECT secret FROM nowhere",
        "The blocking pid is 4242.",
        "Cited ev-does-not-exist.",
        "The statement caused the incident.",
        "The query is not merely slow and it caused the outage.",
        "No longer unverified: the slow query is the cause.",
    ]
    allowed = [
        "There is no verified slow query.",
        "A slow query is only a hypothesis.",
        "The available evidence does not establish that SQL caused the incident.",
        "We cannot determine whether database execution contributed.",
        "This is not a slow query.",
    ]
    for text in rejected:
        ok, reasons = guard_answer(text, evidence, verified)
        assert ok is False, text
        assert reasons
    for text in allowed:
        ok, reasons = guard_answer(text, evidence, verified)
        assert ok is True, (text, reasons)
