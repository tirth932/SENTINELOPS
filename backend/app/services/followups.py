"""Answers a follow-up from the stored investigation. It does not invent evidence."""

from __future__ import annotations

import re

from app.agents.provider import build_provider
from app.agents.report import scrub
from app.config import get_settings

_SYSTEM = (
    "You answer a follow-up on a finished investigation. Use only the investigation record. "
    "Answer every numbered point. Use figures and names that are written in the record. "
    "If one point is not in the record, say that for that point only and continue. "
    "Mark each point as confirmed from stored evidence, stated by the operator, or not in the record. "
    "Cite an evidence id only when that id is in the record. "
    "Do not invent traces, metrics, log lines, or evidence ids. Do not claim a change was executed. "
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
        sections.append("Operator record\n" + "\n".join(context_lines))
    raw_evidence = record.get("evidence")
    evidence = raw_evidence if isinstance(raw_evidence, list) else []
    evidence_lines = []
    for item in evidence:
        if not isinstance(item, dict):
            continue
        evidence_id = str(item.get("id") or "").strip()
        content = _clip(item.get("content"), 2000)
        if evidence_id and content:
            evidence_lines.append(f"{evidence_id} ({item.get('source_type') or 'record'}): {content}")
    if evidence_lines:
        sections.append("Stored evidence\n" + "\n".join(evidence_lines))
    findings = report_text(record.get("report") if isinstance(record.get("report"), dict) else None)
    if findings:
        sections.append("Written findings\n" + findings)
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
    return None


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


async def answer_question(question: str, record: dict | None) -> str:
    record = dict(record or {})
    direct = deterministic_followup(question, record)
    if direct:
        return direct
    raw_evidence = record.get("evidence")
    evidence = [item for item in (raw_evidence if isinstance(raw_evidence, list) else []) if isinstance(item, dict)]
    raw_report = record.get("report")
    report = raw_report if isinstance(raw_report, dict) else {}
    matched, specific = filter_evidence(question, evidence, report)
    if specific and not matched:
        return "No stored evidence matched that question. Nothing was invented."
    if specific:
        record = {**record, "evidence": matched}
    fallback = grounded_answer(record)
    dossier = scrub(record_text(record))
    if not dossier:
        return fallback
    provider = build_provider(get_settings())
    if provider.name != "groq":
        return fallback
    try:
        text, _usage = await provider.narrate(
            _SYSTEM,
            f"Investigation record:\n{dossier[:12000]}\n\nQuestion:\n{question.strip()}",
            max_tokens=4096,
        )
    except Exception:  # noqa: BLE001 — a model failure still leaves the stored record as the reply
        return fallback
    cleaned = text.strip()
    if not cleaned:
        return fallback
    from app.agents.report import accept_narrative

    raw_evidence = record.get("evidence") if isinstance(record, dict) else None
    evidence_rows = raw_evidence if isinstance(raw_evidence, list) else []
    evidence_ids = {
        str(item.get("id"))
        for item in evidence_rows
        if isinstance(item, dict) and item.get("id")
    }
    accepted = accept_narrative(cleaned, evidence_ids, False)
    return accepted or fallback
