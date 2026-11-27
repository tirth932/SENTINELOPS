from app.services.followups import filter_evidence, grounded_answer, record_text, report_text


def test_empty_report_has_nothing_to_quote():
    assert report_text(None) == ""
    assert report_text({}) == ""
    assert grounded_answer({}) == "There is no reply to answer from yet."


def test_report_text_keeps_the_stored_reply():
    text = report_text(
        {
            "summary": "Checkout slowed after the deploy.",
            "root_cause": {"statement": "The pool was exhausted."},
            "narrative": "Checkout slowed after the deploy.",
            "recovery": {"summary": "Health recovered."},
        }
    )
    assert "Checkout slowed after the deploy." in text
    assert "The pool was exhausted." in text
    assert "Health recovered." in text
    assert text.count("Checkout slowed after the deploy.") == 1


def test_record_includes_notes_and_evidence_ids():
    text = record_text(
        {
            "context": {"environment": "5 instances", "notes": "PostgreSQL max connections 100"},
            "evidence": [{"id": "ev-operator-1", "source_type": "report", "content": "Connections are increasing."}],
            "report": {"summary": "A connection leak is the leading explanation."},
        }
    )
    assert "5 instances" in text
    assert "PostgreSQL max connections 100" in text
    assert "ev-operator-1" in text
    assert "connection leak" in text


def test_unknown_trace_matches_nothing():
    rows, specific = filter_evidence(
        "show trace_id missingtrace",
        [{"id": "ev-1", "content": "ERROR checkout", "attributes": {"trace_id": "abc"}}],
    )
    assert specific
    assert rows == []


def test_grounded_answer_does_not_add_a_new_cause():
    answer = grounded_answer({"summary": "The certificate check failed."})
    assert "certificate check failed" in answer
    assert "invent" not in answer.lower()
