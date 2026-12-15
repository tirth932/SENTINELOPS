"""Answers a follow-up from the stored investigation. It does not invent evidence."""

from __future__ import annotations

import re

from app.agents.provider import build_provider
from app.agents.report import scrub
from app.config import get_settings

_SYSTEM = (
    "You answer a follow-up on a finished investigation. "
    "Facts may come only from the Source evidence section. "
    "Verified findings were recomputed from those rows. "
    "Previous assistant statements are conversation context, not evidence, and may be wrong. "
    "Operator notes are unverified. "
    "If the source evidence does not contain a SQL statement, duration, lock, span, or index, say it is not in the investigation. "
    "Do not promote a hypothesis into a verified cause. "
    "Cite an evidence id only when that id is in Source evidence. "
    "Do not invent traces, metrics, log lines, SQL, or evidence ids. Do not claim a change was executed. "
    "Format the reply as Markdown, not HTML. "
    "Put each numbered point title on its own line in bold, then one short paragraph. "
    "Use a bullet list for grouped findings. "
    "When the question asks for a plan, add a level-3 heading and a Markdown table with a header row and a divider row. "
    "Finish every table row on one line. Never end on a row that is only a step number. "
    "Use bold for figures and italics for the evidence mark on each point."
)


def report_text(report: dict | None) -> str:
    report = report or {}
    cause = report.get("root_cause") if isinstance(report.get("root_cause"), dict) else {}
    parts: list[str] = []
    for value in (
        report.get("summary"),
        cause.get("statement") if isinstance(cause, dict) else None,
        report.get("narrative"),
        (report.get("recovery") or {}).get("summary") if isinstance(report.get("recovery"), dict) else None,
    ):
        text = str(value or "").strip()
        if text and text not in parts:
            parts.append(text)
    return "\n\n".join(parts)


def _clip(value: object, limit: int = 2000) -> str:
    text = str(value or "").strip()
    if len(text) <= limit:
        return text
    return text[:limit].rstrip() + "…"


def _verified_findings(evidence: list[dict], context: dict) -> str:
    from app.evidence.engine import analyze_evidence

    rows = [item for item in evidence if item.get("source_type") not in {"report", "history"}]
    analysis = analyze_evidence(rows, title=str(context.get("title") or ""), description=str(context.get("description") or ""))
    if not analysis:
        return "Verified findings\nNo finding was verified from the stored evidence."
    lines = []
    for item in analysis.get("hypotheses") or []:
        status = (item.get("details") or {}).get("verification_status") or ""
        if status != "verified":
            continue
        cited = ", ".join(item.get("supporting") or []) or "none"
        lines.append(f"{item.get('category')} ({status}): {item.get('description')} Cited: {cited}")
    if not lines:
        return "Verified findings\nNo finding was verified from the stored evidence. Recomputed from stored rows, not from the saved summary."
    return "Verified findings\nRecomputed from stored evidence. The saved summary was not used.\n" + "\n".join(lines)


def record_text(record: dict | None) -> str:
    record = record or {}
    if "summary" in record or "root_cause" in record:
        record = {"report": record}
    sections: list[str] = []
    raw_context = record.get("context")
    context = raw_context if isinstance(raw_context, dict) else {}
    context_lines = [
        f"{label}: {_clip(context.get(key), 1500)}"
        for label, key in (
            ("Title", "title"),
            ("Description", "description"),
            ("Environment", "environment"),
            ("Endpoint", "endpoint"),
            ("Expected", "expected_behavior"),
            ("Actual", "actual_behavior"),
            ("Impact", "impact"),
            ("Notes", "notes"),
        )
        if str(context.get(key) or "").strip()
    ]
    if context_lines:
        sections.append("Operator-provided context, unverified\n" + "\n".join(context_lines))
    raw_evidence = record.get("evidence")
    evidence = [item for item in (raw_evidence if isinstance(raw_evidence, list) else []) if isinstance(item, dict)]
    source_lines = []
    operator_lines = []
    for item in evidence:
        evidence_id = str(item.get("id") or "").strip()
        content = _clip(item.get("content"), 2000)
        if not evidence_id or not content:
            continue
        line = f"{evidence_id} ({item.get('source_type') or 'record'}): {content}"
        if item.get("source_type") in {"report", "history"}:
            operator_lines.append(line)
        else:
            source_lines.append(line)
    if source_lines:
        sections.append("Source evidence\nOnly this section can establish a fact.\n" + "\n".join(source_lines))
    if operator_lines:
        sections.append("Operator-provided hypotheses, unverified\n" + "\n".join(operator_lines))
    sections.append(_verified_findings(evidence, context))
    findings = report_text(record.get("report") if isinstance(record.get("report"), dict) else None)
    if findings:
        sections.append(
            "Previous assistant statements from the saved report are conversation context, NOT evidence, and may be wrong.\n"
            + findings
        )
    raw_conversation = record.get("conversation")
    conversation = raw_conversation if isinstance(raw_conversation, list) else []
    turns = []
    for turn in conversation:
        if not isinstance(turn, dict):
            continue
        text = _clip(turn.get("text"), 1500)
        if not text:
            continue
        role = "Operator question" if turn.get("role") == "user" else "Previous assistant statement"
        turns.append(f"{role}: {text}")
    if turns:
        sections.append(
            "Previous assistant statements are conversation context, NOT evidence, and may be wrong.\n" + "\n".join(turns)
        )
    if not source_lines and not operator_lines and not context_lines and not findings and not turns:
        return ""
    return "\n\n".join(sections)


def grounded_answer(record: dict | None) -> str:
    body = record_text(record)
    if not body:
        return "There is no reply to answer from yet."
    return f"This answer uses the stored investigation only.\n\n{body}"


def filter_evidence(question: str, evidence: list[dict], report: dict | None = None) -> tuple[list[dict], bool]:
    """Turn a question into a filter. Keyword overlap is not semantic search."""

    rows = [item for item in evidence if isinstance(item, dict)]
    asked = question.lower()
    specific = False
    trace = re.search(r"\b(?:trace[_ ]?id|trace)\s*[=:]?\s*([a-z0-9_-]{3,})", asked)
    if trace:
        specific = True
        token = trace.group(1)
        rows = [item for item in rows if token in f"{item.get('content', '')} {(item.get('attributes') or {}).get('trace_id', '')}".lower()]
    service = re.search(r"\bservice\s+([a-z0-9_-]+)", asked)
    if service:
        specific = True
        name = service.group(1)
        rows = [item for item in rows if name in f"{item.get('service', '')} {item.get('content', '')}".lower()]
    for label, source_type in (("log", "log"), ("metric", "metric"), ("trace", "trace"), ("database", "log")):
        if re.search(rf"\b{label}s?\b", asked) and label != "trace":
            specific = True
            rows = [item for item in rows if item.get("source_type") == source_type or label in (item.get("content") or "").lower()]
            break
    if re.search(r"\b(error|fatal|warn)\b", asked):
        specific = True
        rows = [item for item in rows if re.search(r"\b(error|fatal|warn)", item.get("content") or "", re.I)]
    if "contradict" in asked:
        specific = True
        ids: set[str] = set()
        for hypothesis in (report or {}).get("hypotheses") or []:
            if isinstance(hypothesis, dict):
                ids.update(hypothesis.get("contradicting") or [])
        cause = (report or {}).get("root_cause") if isinstance((report or {}).get("root_cause"), dict) else {}
        if isinstance(cause, dict):
            ids.update(cause.get("contradicting") or [])
        if ids:
            rows = [item for item in rows if item.get("id") in ids]
    return rows[:40], specific


def _intent(question: str) -> str | None:
    asked = question.lower()
    if re.search(r"reassess|ignore the previous|ignore previous conclusion|set aside the previous", asked):
        return "reassess"
    if re.search(r"earliest anomaly|first anomaly|first failure|earliest failure|earliest confirmed", asked):
        return "earliest"
    if re.search(r"strongest alternative|alternative hypothesis|next hypothesis", asked):
        return "alternative"
    if re.search(r"inferred|which part of the chain|proven and which", asked):
        return "chain_basis"
    if re.search(r"disprove|reject the leading|would reject", asked):
        return "disprove"
    if re.search(r"contradict", asked):
        return "contradict"
    if re.search(r"without\s+([a-z0-9_.-]+\.[a-z0-9]+)", asked):
        return "without_file"
    if re.search(r"deployment evidence|exclude the deploy|without the deploy|ignore the deploy", asked):
        return "without_deploy"
    if re.search(r"still active|still failing|has the incident recovered|is the incident still", asked):
        return "active"
    if re.search(r"latest upload|new evidence|what changed after", asked):
        return "upload_delta"
    if re.search(r"propagation|failure chain|what caused what", asked):
        return "chain"
    if re.search(r"diagnostic|how would you tell|separate the|most useful", asked):
        return "diagnostic"
    if re.search(r"database (evidence|was healthy|set aside)|ignore the database|without the database", asked):
        return "without_db"
    if re.search(
        r"exact sql|sql statement|query duration|execution duration|"
        r"which (?:database )?index|what index|index name|index should i|"
        r"explain analyze|explain plan|blocking (?:transaction|session|pid)|database span",
        asked,
    ):
        return "artifact_request"
    return None


def _artifact_answer(question: str, evidence: list[dict]) -> str:
    from app.evidence.grounding import find_artifacts

    asked = question.lower()
    kinds: list[str] = []
    if re.search(r"sql", asked):
        kinds.append("sql")
    if re.search(r"duration|how long", asked):
        kinds.append("query_duration")
    if re.search(r"index", asked):
        kinds.extend(["sql", "explain", "index"])
    if re.search(r"lock|blocking", asked):
        kinds.append("lock")
    if re.search(r"explain", asked):
        kinds.append("explain")
    if re.search(r"span", asked):
        kinds.append("db_span")
    if not kinds:
        kinds = ["sql", "query_duration"]
    found: list[dict[str, str]] = []
    seen: set[tuple[str, str]] = set()
    for kind in kinds:
        for item in find_artifacts(kind, evidence):
            key = (item["id"], item["kind"])
            if key in seen:
                continue
            seen.add(key)
            found.append(item)
    if found and "index" not in asked:
        lines = [f"{item['kind']} in {item['id']}: {item['quote']}" for item in found]
        return (
            "Confirmed from stored evidence:\n"
            + "\n".join(lines)
            + "\nPrevious assistant statements were not used as evidence."
        )
    if "index" in asked:
        from app.evidence.grounding import index_evidence_present, index_target

        if index_evidence_present(evidence):
            table, columns = index_target(evidence)
            target = f"{table} ({columns})" if table and columns else table or columns
            cited = ", ".join(item["id"] for item in found) or "the cited rows"
            return (
                f"Confirmed: an index review is limited to {target}, cited in {cited}. "
                "No index was invented.\n"
                "Previous assistant statements were not used as evidence."
            )
        return (
            "Confirmed: the stored evidence does not support an index recommendation.\n"
            "Unknown: which index to create.\n"
            "Missing evidence: the SQL statement, its WHERE or JOIN columns, EXPLAIN ANALYZE output, and index metadata.\n"
            "Required to verify: those four artifacts for the same statement.\n"
            "Previous assistant statements were not used as evidence."
        )
    missing = []
    if "sql" in kinds:
        missing.append("the SQL statement")
    if "query_duration" in kinds:
        missing.append("the execution duration")
    if "lock" in kinds:
        missing.append("a blocking transaction or lock diagnostic")
    if "db_span" in kinds:
        missing.append("a database span")
    if "explain" in kinds:
        missing.append("EXPLAIN ANALYZE output")
    joined = ", ".join(missing) or "the requested artifact"
    return (
        f"Confirmed: the investigation does not contain {joined}.\n"
        "Unknown: that value was not measured in the stored rows.\n"
        f"Missing evidence: {joined}.\n"
        "Required to verify: a stored row that contains that artifact.\n"
        "Previous assistant statements were not used as evidence."
    )


def _looks_like_database(item: dict) -> bool:
    text = f"{item.get('source_type', '')} {item.get('content', '')}".lower()
    return bool(
        re.search(
            r"postgres|pg_stat|deadlock|too many clients|connection pool|slow query|replica_lag|checked_out|max_connections|pool_size",
            text,
        )
    )


def _named_file(question: str) -> str:
    match = re.search(r"without\s+([a-z0-9_.-]+\.[a-z0-9]+)", question.lower())
    return match.group(1) if match else ""


def _looks_like_deploy(item: dict) -> bool:
    text = f"{item.get('source_type', '')} {item.get('content', '')}".lower()
    return bool(re.search(r"deployment started|deployed revision|diff --git|revision [0-9a-f]{6,}", text))


def deterministic_followup(question: str, record: dict | None) -> str | None:
    """Recompute a follow-up from stored rows. The previous report is history, not evidence."""

    intent = _intent(question)
    if intent is None:
        return None
    record = record or {}
    raw_rows = record.get("evidence")
    evidence = [item for item in (raw_rows if isinstance(raw_rows, list) else []) if isinstance(item, dict)]
    if intent == "artifact_request":
        return _artifact_answer(question, evidence)
    raw_report = record.get("report")
    report = raw_report if isinstance(raw_report, dict) else {}
    raw_cause = report.get("root_cause")
    cause = raw_cause if isinstance(raw_cause, dict) else {}
    previous = str(cause.get("category") or "")
    rows = evidence
    if intent == "without_db":
        rows = [item for item in evidence if not _looks_like_database(item)]
    if intent == "without_deploy":
        rows = [item for item in evidence if not _looks_like_deploy(item)]
    if intent == "without_file":
        name = _named_file(question)
        rows = [
            item
            for item in evidence
            if name not in str((item.get("attributes") or {}).get("filename") or "").lower()
            and name not in str(item.get("source_ref") or "").lower()
        ]
    from app.evidence.engine import analyze_evidence

    raw_context = record.get("context")
    context = raw_context if isinstance(raw_context, dict) else {}
    analysis = analyze_evidence(rows, title=str(context.get("title") or ""), description=str(context.get("description") or ""))
    if analysis is None:
        if intent == "without_file":
            name = _named_file(question)
            saved = previous.replace("_", " ") if previous else "was not recorded"
            return (
                f"Previous conclusion (history): {previous or 'none recorded'}. "
                f"With {name} set aside, stored evidence was not enough to recompute a ranking. "
                f"The saved leading category {saved} no longer holds from the remaining evidence. "
                "Nothing was invented."
            )
        return (
            f"Previous conclusion (history): {previous or 'none recorded'}. "
            "Stored evidence was not enough to recompute a ranking. Nothing was invented."
        )
    leading = analysis["leading_category"]
    changed = "yes" if previous and previous != leading else "no" if previous else "unknown"
    cited = ", ".join(analysis["hypotheses"][0]["supporting"]) or "none"
    if intent == "earliest":
        reading = analysis.get("timeline_reading") or []
        body = next((line for line in reading if line.startswith("First confirmed")), "No timezone-aware failure was stored.")
    elif intent == "alternative":
        second = analysis["hypotheses"][1]["category"].replace("_", " ") if len(analysis["hypotheses"]) > 1 else "none"
        body = f"The strongest alternative is {second}."
    elif intent == "chain":
        edges = analysis.get("propagation") or []
        if not edges:
            body = "No propagation edge was built. A chain needs two cited signals with timezone-aware times."
        else:
            body = " ".join(
                f"{edge['from_category'].replace('_', ' ')} {edge['relation']} {edge['to_category'].replace('_', ' ')} "
                f"({', '.join(edge['evidence_ids'])}). {edge['limit']}"
                for edge in edges
            )
    elif intent == "diagnostic":
        tests = analysis.get("diagnostics") or []
        step = tests[0] if tests else {}
        body = (
            f"{step.get('name', 'No diagnostic step')}: {step.get('objective', '')} "
            f"Required evidence: {step.get('required_evidence', 'none')}. "
            f"Inconclusive when: {step.get('inconclusive', 'the measurement is missing')}. "
            f"executable={step.get('executable', False)}."
        )
    elif intent == "without_db":
        body = f"With database evidence set aside, the leading category is {leading.replace('_', ' ')} ({analysis['decision']})."
    elif intent == "without_deploy":
        body = f"With deployment evidence set aside, the leading category is {leading.replace('_', ' ')} ({analysis['decision']})."
    elif intent == "without_file":
        name = _named_file(question)
        label = (analysis["hypotheses"][0].get("details") or {}).get("support_label") or ""
        if previous and previous != leading:
            held = f"The saved leading category {previous.replace('_', ' ')} no longer holds."
        elif previous:
            held = f"The saved leading category {previous.replace('_', ' ')} still holds."
        else:
            held = "No saved leading category was recorded."
        body = (
            f"With {name} set aside, the leading category is {leading.replace('_', ' ')} "
            f"({analysis['decision']}, {label.replace('_', ' ')}). {held}"
        )
    elif intent == "chain_basis":
        edges = analysis.get("propagation") or []
        if not edges:
            body = "No propagation edge was built. Nothing was marked established."
        else:
            body = " ".join(
                f"{edge['from_category'].replace('_', ' ')} to {edge['to_category'].replace('_', ' ')} is {edge.get('basis', 'inferred')} "
                f"and established={edge.get('established', False)}."
                for edge in edges
            )
    elif intent == "contradict":
        ids = analysis["hypotheses"][0].get("contradicting") or []
        body = f"Contradicting evidence: {', '.join(ids) or 'none'}."
    elif intent == "disprove":
        reject = (analysis["hypotheses"][0].get("details") or {}).get("reject_if") or ["No reject condition was stored."]
        body = f"Would reject the leading hypothesis: {reject[0]}"
    elif intent == "active":
        reading = " ".join(analysis.get("timeline_reading") or []).lower()
        if "recovery" in reading:
            body = "A recovery line is present. The earlier failure remains historical. The incident is not described as still failing without that qualification."
        else:
            body = "No recovery line was stored, so the cited failure is still the current evidence."
    elif intent == "upload_delta":
        saved_ids: set[str] = set()
        raw_claims = report.get("claims")
        for claim in raw_claims if isinstance(raw_claims, list) else []:
            if isinstance(claim, dict):
                saved_ids.update(str(item) for item in claim.get("evidence_ids") or [])
        fresh = [str(item.get("id")) for item in evidence if item.get("id") and str(item.get("id")) not in saved_ids]
        body = (
            f"Recomputed leading category is {leading.replace('_', ' ')} ({analysis['decision']}). "
            f"The saved conclusion stays history. Evidence ids not in the saved claims: {', '.join(fresh) or 'none'}."
        )
    else:
        body = f"Recomputed leading category is {leading.replace('_', ' ')} ({analysis['decision']})."
    return (
        f"Previous conclusion (history): {previous or 'none recorded'}.\n"
        f"{body}\n"
        f"Ranking changed: {changed}.\n"
        f"Cited evidence: {cited}."
    )


def _verified_categories(evidence: list[dict], context: dict) -> set[str]:
    from app.evidence.engine import analyze_evidence

    rows = [item for item in evidence if isinstance(item, dict) and item.get("source_type") not in {"report", "history"}]
    analysis = analyze_evidence(rows, title=str(context.get("title") or ""), description=str(context.get("description") or ""))
    if not analysis:
        return set()
    return {
        str(item.get("category"))
        for item in analysis.get("hypotheses") or []
        if (item.get("details") or {}).get("verification_status") == "verified" and item.get("category")
    }


def _usage_from(raw: dict | None) -> dict:
    raw = raw or {}
    return {
        "input_tokens": int(raw.get("input_tokens") or 0),
        "output_tokens": int(raw.get("output_tokens") or 0),
        "estimated_cost_usd": float(raw.get("estimated_cost_usd") or 0.0),
    }


async def answer_question_full(question: str, record: dict | None) -> dict:
    """Answer a follow-up and return the text, token usage, and grounding result."""

    record = dict(record or {})
    empty_usage = _usage_from({})
    direct = deterministic_followup(question, record)
    if direct:
        return {"text": direct, "usage": empty_usage, "grounding": {"accepted": True, "reasons": [], "missing": []}}
    raw_evidence = record.get("evidence")
    evidence = [item for item in (raw_evidence if isinstance(raw_evidence, list) else []) if isinstance(item, dict)]
    raw_report = record.get("report")
    report = raw_report if isinstance(raw_report, dict) else {}
    matched, specific = filter_evidence(question, evidence, report)
    if specific and not matched:
        text = "No stored evidence matched that question. Nothing was invented."
        return {"text": text, "usage": empty_usage, "grounding": {"accepted": True, "reasons": [], "missing": []}}
    if specific:
        record = {**record, "evidence": matched}
        evidence = matched
    fallback = grounded_answer(record)
    dossier = scrub(record_text(record))
    if not dossier:
        return {"text": fallback, "usage": empty_usage, "grounding": {"accepted": True, "reasons": [], "missing": []}}
    provider = build_provider(get_settings())
    if provider.name != "groq":
        return {"text": fallback, "usage": empty_usage, "grounding": {"accepted": True, "reasons": ["model_unconfigured"], "missing": []}}
    try:
        text, raw_usage = await provider.narrate(
            _SYSTEM,
            f"Investigation record:\n{dossier[:12000]}\n\nQuestion:\n{question.strip()}",
            max_tokens=4096,
        )
    except Exception:  # noqa: BLE001 — a model failure still leaves the stored record as the reply
        return {"text": fallback, "usage": empty_usage, "grounding": {"accepted": False, "reasons": ["model_error"], "missing": []}}
    usage = _usage_from(raw_usage if isinstance(raw_usage, dict) else {})
    cleaned = text.strip()
    raw_context = record.get("context")
    context = raw_context if isinstance(raw_context, dict) else {}
    verified = _verified_categories(evidence, context)
    from app.evidence.grounding import guard_answer

    accepted_guard, reasons = guard_answer(cleaned, evidence, verified)
    if not accepted_guard:
        replacement = _artifact_answer(question, evidence)
        return {
            "text": replacement,
            "usage": usage,
            "grounding": {"accepted": False, "reasons": reasons, "missing": reasons, "verified_categories": sorted(verified)},
        }
    from app.agents.report import accept_narrative

    evidence_ids = {str(item.get("id")) for item in evidence if item.get("id")}
    accepted = accept_narrative(cleaned, evidence_ids, False)
    if not accepted:
        return {
            "text": fallback,
            "usage": usage,
            "grounding": {"accepted": False, "reasons": ["narrative_rejected"], "missing": [], "verified_categories": sorted(verified)},
        }
    return {
        "text": accepted,
        "usage": usage,
        "grounding": {"accepted": True, "reasons": [], "missing": [], "verified_categories": sorted(verified)},
    }


async def answer_question(question: str, record: dict | None) -> str:
    result = await answer_question_full(question, record)
    return str(result.get("text") or "")
