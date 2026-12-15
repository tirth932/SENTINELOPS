"""Follow-up answers come from stored rows, not from a hypothesis-test detour."""

from __future__ import annotations

import uuid

import pytest

from app.api.v1.routes import _incident_or_404
from app.errors import NotFoundError
from app.services.followups import answer_question_full, deterministic_followup

ROWS = [
    {
        "id": "ev-q1",
        "source_type": "log",
        "content": "query_id=query-1001 duration_ms=4200 statement=SELECT * FROM orders WHERE id = $1",
        "attributes": {},
    },
    {
        "id": "ev-q2",
        "source_type": "log",
        "content": "query_id=query-1002 duration_ms=3800 statement=SELECT&#x20;&#x46;ROM orders WHERE id = $1",
        "attributes": {},
    },
    {
        "id": "ev-pool",
        "source_type": "log",
        "content": "pool_used=4 pool_max=10 checkout_duration_ms=12",
        "attributes": {},
    },
    {
        "id": "ev-history",
        "source_type": "history",
        "content": "No statement duration was measured. duration_ms=99999 statement=SELECT secret FROM nowhere",
        "attributes": {},
    },
]


def _record() -> dict:
    return {
        "evidence": ROWS,
        "context": {"title": "Orders API latency", "description": "Slow queries."},
        "report": {
            "summary": "No statement duration was measured.",
            "root_cause": {"category": "slow_query", "statement": "Measured query execution."},
        },
        "conversation": [
            {"role": "assistant", "text": "No statement duration was measured. The duration was 99999 ms."}
        ],
    }


def test_exact_durations_name_both_queries_and_their_rows():
    answer = deterministic_followup("What are the exact execution durations?", _record())
    assert answer is not None
    assert "4200 ms" in answer
    assert "3800 ms" in answer
    assert "query-1001" in answer
    assert "query-1002" in answer
    assert "ev-q1" in answer
    assert "ev-q2" in answer
    assert "Verified: yes" in answer
    assert "Measured query execution" not in answer
    assert "99999" not in answer
    assert "not measured" not in answer.lower()
    assert "against the next hypothesis" not in answer.lower()


def test_exact_sql_is_stored_text_and_encoded_sql_is_disclosed():
    answer = deterministic_followup("Show the exact SQL statements.", _record())
    assert answer is not None
    assert "SELECT * FROM orders WHERE id = $1" in answer
    assert "SELECT&#x20;&#x46;ROM orders WHERE id = $1" in answer
    assert "SELECT FROM" not in answer
    assert "was not decoded" in answer
    assert "ev-q1" in answer
    assert "ev-q2" in answer
    assert "99999" not in answer
    assert "secret" not in answer.lower()


def test_pool_answer_is_focused_and_does_not_prove_absence():
    answer = deterministic_followup("Was connection pool exhaustion verified?", _record())
    assert answer is not None
    lowered = answer.lower()
    assert "not verified" in lowered
    assert "4 of 10" in answer
    assert "12 ms" in answer
    assert "no pool timeout or capacity exhaustion" in lowered
    assert "cannot prove" in lowered
    assert "never occurred" in lowered
    assert "query-1001" not in answer
    assert "SELECT" not in answer
    assert "operator" not in lowered
    assert "against the next hypothesis" not in lowered


def test_sql_and_diagnostics_list_statements_and_missing_artifacts():
    answer = deterministic_followup("Show the exact SQL statements and diagnostics.", _record())
    assert answer is not None
    assert "4200 ms" in answer
    assert "3800 ms" in answer
    assert "query-1001" in answer
    assert "query-1002" in answer
    assert "SELECT * FROM orders WHERE id = $1" in answer
    assert "EXPLAIN or EXPLAIN ANALYZE output" in answer
    assert "index metadata" in answer
    assert "actual execution plan" in answer
    assert "table size or row-count" in answer
    assert "buffer or cache statistics" in answer
    assert "is not claimed to be missing" in answer
    assert "EXPLAIN (ANALYZE, BUFFERS)" in answer
    assert "does not execute SQL" in answer
    assert "against the next hypothesis" not in answer.lower()
    assert "no statement duration" not in answer.lower()
    assert "ev-q1" in answer
    assert "ev-q2" in answer


def test_explicit_hypothesis_test_still_runs_without_denying_measured_duration():
    answer = deterministic_followup("How would you tell the leading cause from the next one?", _record())
    assert answer is not None
    assert "hypothesis test" in answer.lower()
    assert "executable=False" in answer
    assert "no statement duration is measured" not in answer.lower()
    alternate = deterministic_followup("What is the strongest alternative hypothesis?", _record())
    assert alternate is not None
    assert "strongest alternative" in alternate.lower()


async def test_artifact_answer_returns_usage_and_ignores_prior_assistant_text():
    result = await answer_question_full("What are the exact execution durations?", _record())
    assert result["usage"]["input_tokens"] == 0
    assert "output_tokens" in result["usage"]
    assert "estimated_cost_usd" in result["usage"]
    assert "4200 ms" in result["text"]
    assert "3800 ms" in result["text"]
    assert "99999" not in result["text"]


async def test_other_organization_cannot_load_the_incident():
    class Incident:
        org_id = uuid.UUID("00000000-0000-0000-0000-000000000001")

    class Session:
        async def get(self, _model, _key):
            return Incident()

    class Principal:
        org_id = uuid.UUID("00000000-0000-0000-0000-000000000002")

    with pytest.raises(NotFoundError):
        await _incident_or_404(Session(), Principal(), uuid.uuid4())

    class SameOrg:
        org_id = Incident.org_id

    found = await _incident_or_404(Session(), SameOrg(), uuid.uuid4())
    assert found.org_id == Incident.org_id
