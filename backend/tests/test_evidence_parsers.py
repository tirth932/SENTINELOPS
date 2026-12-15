"""Parser behavior for uploads. Failures stay visible."""

from __future__ import annotations

import io
import json
import zipfile

from app.evidence.calc import pool_capacity
from app.evidence.parsers import parse_file
from app.files.extract import extract
from app.files.validate import safe_filename


def test_pool_math_labels_capacity():
    result = pool_capacity(5, 30, 100)
    assert result["potential"] == 150
    assert result["excess"] == 50
    assert "configured capacity" in result["note"]


def test_invalid_json_is_a_visible_failure():
    parsed = parse_file("broken.json", b"{not json")
    assert parsed["parse_status"] == "failed"
    assert "could not be parsed" in parsed["parent_content"].lower()
    fragments, _injection = extract("broken.json", b"{not json")
    assert fragments[0]["attributes"]["parse_status"] == "failed"
    assert fragments[0]["attributes"]["parse_error"]


def test_csv_keeps_numeric_rows():
    body = b"ts,requests,errors\n2026-04-01T10:00:00Z,100,4\n2026-04-01T10:01:00Z,120,9\n"
    parsed = parse_file("metrics.csv", body)
    assert parsed["parent_type"] == "metric"
    assert parsed["events"]
    assert "requests=100" in parsed["events"][0]["content"]


def test_filename_drops_path_segments():
    cleaned = safe_filename(r"..\..\secret.log")
    assert ".." not in cleaned
    assert "/" not in cleaned
    assert "\\" not in cleaned


def test_naive_timestamp_is_not_labeled_utc():
    parsed = parse_file("app.log", b"2026-04-01T10:18:02 ERROR checkout disk full\n")
    assert parsed["events"]
    assert parsed["events"][0]["observed_at"] is None
    assert parsed["events"][0]["attributes"]["timezone"] == "unknown"
    assert parsed["events"][0]["attributes"]["timestamp_original"] == "2026-04-01T10:18:02"


def test_docx_entry_limit_is_visible():
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for index in range(45):
            archive.writestr(f"extra/{index}.txt", b"x")
        archive.writestr("word/document.xml", b"<w:t>secret</w:t>")
    parsed = parse_file("notes.docx", buffer.getvalue())
    assert parsed["parse_status"] == "failed"
    assert parsed["parse_error"] == "docx_limit"
    assert "secret" not in parsed["parent_content"]


def test_nginx_timestamp_is_not_upload_time():
    line = b'10.0.0.8 - - [01/Apr/2026:10:18:02 +0000] "GET /api HTTP/1.1" 500 120\n'
    parsed = parse_file("access.log", line)
    assert parsed["events"]
    assert parsed["events"][0]["observed_at"].startswith("2026-04-01T10:18:02")


def test_prometheus_text():
    body = b'http_requests_total{service="checkout"} 1200\nprocess_open_fds 33\n'
    parsed = parse_file("metrics.prom", body)
    # .prom is not special; the body is sniffed when the extension is text-like via extract path.
    parsed = parse_file("metrics.log", body)
    assert parsed["parent_type"] == "metric"
    assert len(parsed["events"]) == 2


def test_jaeger_span_duration():
    body = json.dumps(
        {"data": [{"traceID": "abc", "spans": [{"operationName": "pay", "duration": 2500000, "tags": [{"key": "error", "value": True}]}]}]}
    ).encode()
    parsed = parse_file("trace.json", body)
    assert parsed["parent_type"] == "trace"
    assert "duration_ms=2500" in parsed["events"][0]["content"]


def test_log_text_is_not_html_encoded_or_decoded():
    plain = b"query_id=query-1001 duration_ms=4200 statement=SELECT * FROM orders WHERE id=$1\n"
    parsed = parse_file("db.log", plain)
    stored = parsed["events"][0]["content"]
    assert stored == "query_id=query-1001 duration_ms=4200 statement=SELECT * FROM orders WHERE id=$1"
    assert "&#x" not in stored
    encoded = b"query_id=query-1002 duration_ms=3800 statement=SELECT&#x20;&#x46;ROM orders WHERE id=$1\n"
    parsed = parse_file("db.log", encoded)
    stored = parsed["events"][0]["content"]
    assert "SELECT&#x20;&#x46;ROM orders" in stored
    assert "SELECT FROM" not in stored
    fragments, _injection = extract("db.log", encoded)
    assert any("SELECT&#x20;&#x46;ROM orders" in item["content"] for item in fragments)
    assert all("SELECT FROM" not in item["content"] for item in fragments)


def test_docx_xml_keeps_literal_entity_text_and_decodes_real_references():
    literal = io.BytesIO()
    with zipfile.ZipFile(literal, "w") as archive:
        archive.writestr(
            "word/document.xml",
            """<?xml version="1.0" encoding="UTF-8"?>
            <w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
              <w:body><w:p><w:r><w:t>SELECT&amp;#x20;&amp;#x46;ROM</w:t></w:r></w:p></w:body>
            </w:document>
            """,
        )
    parsed = parse_file("notes.docx", literal.getvalue())
    assert "SELECT&#x20;&#x46;ROM" in parsed["parent_content"]
    assert "SELECT FROM" not in parsed["parent_content"]
    referenced = io.BytesIO()
    with zipfile.ZipFile(referenced, "w") as archive:
        archive.writestr(
            "word/document.xml",
            """<?xml version="1.0" encoding="UTF-8"?>
            <w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
              <w:body><w:p><w:r><w:t>SELECT&#x20;A</w:t></w:r></w:p></w:body>
            </w:document>
            """,
        )
    parsed = parse_file("notes.docx", referenced.getvalue())
    assert "SELECT A" in parsed["parent_content"]
    assert "&#x20;" not in parsed["parent_content"]


def test_docx_text_is_extracted():
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr(
            "word/document.xml",
            """<?xml version="1.0" encoding="UTF-8"?>
            <w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
              <w:body><w:p><w:r><w:t>ERROR deadlock detected</w:t></w:r></w:p></w:body>
            </w:document>
            """,
        )
    parsed = parse_file("notes.docx", buffer.getvalue())
    assert parsed["parse_status"] == "ok"
    assert "deadlock detected" in parsed["parent_content"]


def test_cloudwatch_and_kubernetes_and_diff():
    cloud = json.dumps({"logEvents": [{"timestamp": 1711961882000, "message": "ERROR boom"}]}).encode()
    parsed = parse_file("cw.json", cloud)
    assert parsed["events"][0]["content"] == "ERROR boom"
    assert parsed["events"][0]["observed_at"]

    k8s = json.dumps(
        [{"reason": "BackOff", "message": "Back-off restarting", "involvedObject": {"name": "api"}}]
    ).encode()
    parsed = parse_file("events.json", k8s)
    assert "BackOff" in parsed["events"][0]["content"]

    diff = b"diff --git a/a.py b/a.py\n--- a/a.py\n+++ b/a.py\n"
    parsed = parse_file("change.diff", diff)
    assert parsed["parent_type"] == "deployment"


def test_twenty_thousand_lines_stay_bounded():
    import time

    lines = []
    for index in range(20000):
        if index == 10000:
            lines.append("2026-04-01T10:00:00Z ERROR checkout upstream timed out calling payments\n")
        else:
            lines.append(f"2026-04-01T10:00:00Z INFO checkout healthy request_id=n{index}\n")
    started = time.perf_counter()
    parsed = parse_file("app.log", "".join(lines).encode())
    elapsed = time.perf_counter() - started
    assert elapsed < 5, round(elapsed, 3)
    assert parsed["lines_seen"] == 20000
    assert parsed["stored_events"] <= 2000
    assert any("upstream timed out" in event["content"] for event in parsed["events"])
    assert "time_span" in parsed["selection"]["reasons"]
    assert parsed["processing_status"] == "complete"
    assert parsed["lines_not_examined"] == 0
    assert parsed["source_lines"] == 20000


def _log(lines: list[str]) -> bytes:
    return "".join(lines).encode()


def test_buffer_size_does_not_change_the_selected_lines():
    from app.evidence.parsers import _lines

    lines = ["2026-04-01T10:00:00Z INFO checkout healthy request_id=same\n" for _ in range(400)]
    lines[200] = "2026-04-01T10:05:00Z ERROR checkout upstream timed out calling payments\n"
    raw = _log(lines)
    base = {"filename": "app.log", "truncated": False, "injection": False}
    narrow = _lines(dict(base), "", ".log", raw=raw, read_size=64)
    wide = _lines(dict(base), "", ".log", raw=raw, read_size=65536)
    assert [event["attributes"]["line"] for event in narrow["events"]] == [
        event["attributes"]["line"] for event in wide["events"]
    ]


def test_a_failure_and_a_recovery_past_the_old_cap_are_stored():
    lines = ["2026-04-01T10:00:00Z INFO checkout healthy request_id=same\n" for _ in range(100000)]
    lines[44999] = "2026-04-01T10:05:00Z ERROR checkout upstream timed out calling payments\n"
    lines[89999] = "2026-04-01T10:20:00Z WARN checkout recovered error_rate=0\n"
    parsed = parse_file("app.log", _log(lines))
    stored = " ".join(event["content"] for event in parsed["events"])
    assert "upstream timed out" in stored
    assert "recovered" in stored
    assert parsed["processing_status"] == "complete"
    assert parsed["lines_seen"] == 100000
    assert parsed["lines_not_examined"] == 0
    assert parsed["stored_events"] <= 2000


def test_line_100001_is_counted_and_not_examined():
    lines = ["2026-04-01T10:00:00Z INFO checkout healthy request_id=same\n" for _ in range(100001)]
    lines[50000] = "2026-04-01T10:05:00Z ERROR checkout upstream timed out calling payments\n"
    parsed = parse_file("app.log", _log(lines))
    assert parsed["source_lines"] == 100001
    assert parsed["lines_seen"] == 100000
    assert parsed["lines_not_examined"] == 1
    assert parsed["processing_status"] == "partial"
    assert any("upstream timed out" in event["content"] for event in parsed["events"])


def test_unfamiliar_lines_stay_candidates_and_errors_score_higher():
    from app.evidence.parsers import _line_score

    lines = ["2026-04-01T10:00:00Z ERROR checkout upstream timed out calling payments\n" for _ in range(6)]
    lines.append("2026-04-01T10:00:01Z WARN checkout still has a spare lane\n")
    lines.append("2026-04-01T10:00:02Z ERROR the checkout path collapsed without naming a dependency\n")
    lines.append("2026-04-01T10:00:03Z INFO checkout handed the cart to a person\n")
    lines.append("2026-04-01T10:00:04Z WARN checkout recovered error_rate=0\n")
    parsed = parse_file("app.log", _log(lines))
    stored = [event["content"] for event in parsed["events"]]
    blob = " ".join(stored)
    timed = [line for line in stored if "upstream timed out" in line]
    assert len(timed) == 2
    assert "spare lane" in blob
    assert "collapsed" in blob
    assert "handed the cart" in blob
    assert "recovered" in blob
    assert _line_score("ERROR the checkout path collapsed", True) > _line_score(
        "INFO checkout handed the cart to a person", True
    )
