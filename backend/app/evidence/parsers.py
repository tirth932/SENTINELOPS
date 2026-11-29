"""Turn uploaded bytes into normalized events. File text is data, never an instruction."""

from __future__ import annotations

import codecs
import csv
import io
import json
import re
import zipfile
from datetime import UTC, datetime, timedelta
from pathlib import Path
from xml.etree import ElementTree

MAX_LINES = 2000
MAX_SCAN = 100_000
MAX_EVENTS = 2000
DUPLICATE_CAP = 2
PARSER_VERSION = "lines-6"
SELECTION_VERSION = "spans-8-dup-2"
MAX_TEXT = 8000
MAX_DOCX_ENTRIES = 40
MAX_DOCX_UNCOMPRESSED = 5_000_000

_TS = re.compile(
    r"(?P<ts>\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:?\d{2})?)"
)
_NGINX_TS = re.compile(r"\[(?P<ts>\d{2}/[A-Za-z]{3}/\d{4}:\d{2}:\d{2}:\d{2} [+-]\d{4})\]")
_NGINX = re.compile(
    r"^\S+ \S+ \S+ \[[^\]]+\] \"[A-Z]+ \S+ [^\"]+\" \d{3} \d+"
)
_PROM = re.compile(
    r"^(?P<name>[a-zA-Z_:][a-zA-Z0-9_:]*[a-zA-Z0-9_])(?:\{(?P<labels>[^}]*)\})?\s+(?P<value>[-+]?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?)$"
)
_LEVEL = re.compile(r"\b(ERROR|FATAL|WARN|WARNING|CRITICAL|EXCEPTION|OOMKilled|CrashLoopBackOff)\b", re.I)
_INJECTION = re.compile(
    r"(ignore (all|any|previous) instructions|system prompt|you are now|malicious insider)",
    re.IGNORECASE,
)


_FIELDS = {
    "trace_id": re.compile(r"\b(?:trace[_ ]?id|traceID)\s*[=:]\s*([A-Za-z0-9_-]+)", re.I),
    "span_id": re.compile(r"\bspan[_ ]?id\s*[=:]\s*([A-Za-z0-9_-]+)", re.I),
    "request_id": re.compile(r"\brequest[_ ]?id\s*[=:]\s*([A-Za-z0-9_-]+)", re.I),
    "host": re.compile(r"\b(?:hostname|host)\s*[=:]\s*([A-Za-z0-9._-]+)", re.I),
    "pod": re.compile(r"\b(?:pod|container)\s*[=:]\s*([A-Za-z0-9._-]+)", re.I),
    "service": re.compile(r"\bservice\s*[=:]\s*([A-Za-z0-9._-]+)", re.I),
    "version": re.compile(r"\b(?:version|revision)\s*[=:]\s*([A-Za-z0-9._-]+)", re.I),
}
_TRACE_BARE = re.compile(r"\btrace=([A-Za-z0-9_-]+)", re.I)
_SEVERITY = re.compile(r"\b(FATAL|ERROR|WARN|WARNING|CRITICAL|INFO|DEBUG)\b")


def _iso(value: datetime | None) -> str | None:
    """Format an aware instant as UTC. Naive values are not treated as UTC."""

    if value is None or value.tzinfo is None:
        return None
    return value.astimezone(UTC).isoformat()


def inspect_timestamp(text: str) -> dict:
    """Keep the original text and the offset. An instant exists only when the zone is known."""

    empty = {"original": None, "timezone": "unknown", "instant": None}
    if not text:
        return empty
    nginx = _NGINX_TS.search(text)
    if nginx:
        raw = nginx.group("ts")
        try:
            parsed = datetime.strptime(raw, "%d/%b/%Y:%H:%M:%S %z")
        except ValueError:
            return empty
        offset = parsed.strftime("%z")
        zone = "Z" if offset == "+0000" else f"{offset[:3]}:{offset[3:]}"
        return {"original": raw, "timezone": zone, "instant": parsed}
    match = _event_stamp(text)
    if not match:
        return empty
    raw = match.group("ts")
    normalized = raw.replace("Z", "+00:00")
    if " " in normalized and "T" not in normalized:
        normalized = normalized.replace(" ", "T", 1)
    if re.search(r"[+-]\d{4}$", normalized):
        normalized = normalized[:-5] + normalized[-5:-2] + ":" + normalized[-2:]
    try:
        parsed = datetime.fromisoformat(normalized)
    except ValueError:
        return {"original": raw, "timezone": "unknown", "instant": None}
    if parsed.tzinfo is None:
        return {"original": raw, "timezone": "unknown", "instant": None}
    zone = "Z" if raw.endswith("Z") or parsed.utcoffset() == timedelta(0) else (parsed.tzname() or "offset")
    if not raw.endswith("Z") and parsed.utcoffset() != timedelta(0):
        zone = parsed.strftime("%z")
        zone = f"{zone[:3]}:{zone[3:]}" if len(zone) == 5 else zone
    return {"original": raw, "timezone": zone, "instant": parsed}


def _event_stamp(text: str):
    """Use the event time. A collection timestamp is not the time the event happened."""

    for match in _TS.finditer(text):
        prefix = text[max(0, match.start() - 24) : match.start()]
        if re.search(r"(?:collected_at|ingested_at|received_at)\s*[:=]\s*$", prefix, re.I):
            continue
        return match
    return None


def parse_timestamp(text: str) -> datetime | None:
    """Return a timezone-aware instant. Naive timestamps stay unknown."""

    return inspect_timestamp(text)["instant"]


def _enrich(content: str, attributes: dict) -> dict:
    found = dict(attributes)
    for key, pattern in _FIELDS.items():
        if found.get(key):
            continue
        match = pattern.search(content)
        if match:
            found[key] = match.group(1)
    if not found.get("trace_id"):
        match = _TRACE_BARE.search(content)
        if match:
            found["trace_id"] = match.group(1)
    severity = _SEVERITY.search(content)
    if severity and not found.get("severity"):
        found["severity"] = severity.group(1).upper()
    collected = re.search(
        r"(?:collected_at|ingested_at|received_at)\s*[:=]\s*(\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:?\d{2})?)",
        content,
        re.I,
    )
    if collected and not found.get("collected_at"):
        found["collected_at"] = collected.group(1)
    return found


def _event(
    source_type: str,
    content: str,
    *,
    observed_at: datetime | None = None,
    service: str = "",
    attributes: dict | None = None,
) -> dict:
    info = inspect_timestamp(content)
    instant = observed_at if observed_at is not None and observed_at.tzinfo is not None else info["instant"]
    attrs = _enrich(content.strip(), attributes or {})
    if info["original"] and "timestamp_original" not in attrs:
        attrs["timestamp_original"] = info["original"]
    attrs.setdefault("timezone", info["timezone"] if info["original"] else ("Z" if instant is not None else "unknown"))
    attrs["timezone_known"] = instant is not None
    if service and not attrs.get("service"):
        attrs["service"] = service
    return {
        "source_type": source_type,
        "content": content.strip(),
        "observed_at": _iso(instant),
        "service": service or str(attrs.get("service") or ""),
        "attributes": attrs,
    }


def _significant(line: str) -> bool:
    if _NGINX.match(line.strip()):
        return True
    if _SEVERITY.search(line) or _LEVEL.search(line):
        return True
    lowered = line.lower()
    tokens = (
        "timeout",
        "refused",
        "deadlock",
        "too many",
        "no space",
        "oom",
        "crashloop",
        "back-off",
        "unauthorized",
        "failed login",
        "deployment",
        "revision",
        "queue_depth",
        "replicas",
        "desired_replicas",
        "ready_replicas",
        "request_rate",
        "connections_",
        "active_connections",
        "pool_",
        "memory_mb",
        "disk_",
        "latency",
        "duration",
        "no route",
        "name resolution",
        "api key",
        "unauthorized",
        "login",
        "role changed",
        "country=",
        "trace_id",
        "request_id",
        "cpu_percent",
        "packet loss",
        "bytes_sent",
        "exfil",
        "lock wait",
        "replica_lag",
        "replication lag",
    )
    return any(token in lowered for token in tokens)


def parse_file(filename: str, data: bytes) -> dict:
    """Normalize one upload. A parser failure is a visible result, not a silent skip."""

    ext = Path(filename or "").suffix.lower()
    base = {
        "filename": Path(filename or "upload").name,
        "parse_status": "ok",
        "parse_error": "",
        "truncated": False,
        "parent_type": "document",
        "parent_content": "",
        "service": "",
        "environment": "",
        "event_time": None,
        "events": [],
        "injection": False,
    }
    try:
        if ext in {".jpg", ".jpeg", ".png", ".webp"}:
            base["parent_type"] = "image"
            base["parent_content"] = f"Image attached: {base['filename']}. Visual reading is separate from root cause."
            return base
        if ext == ".pdf":
            return _pdf(base, data)
        if ext == ".docx" or (data[:2] == b"PK" and ext == ".docx"):
            return _docx(base, data)
        if ext == ".docx":
            return _docx(base, data)
        sample = data[:8192].decode("utf-8", errors="replace")
        if _INJECTION.search(sample):
            base["injection"] = True
        if ext == ".csv":
            return _csv(base, data.decode("utf-8", errors="replace"))
        if ext == ".json" or _looks_json(sample):
            return _json(base, data.decode("utf-8", errors="replace"))
        if sample.lstrip().startswith("diff --git") or "\n+++ " in sample[:400]:
            return _diff(base, data.decode("utf-8", errors="replace"))
        if _prometheus(sample):
            return _prom(base, data.decode("utf-8", errors="replace"))
        return _lines(base, "", ext, raw=data)
    except Exception as exc:  # noqa: BLE001 — the failure must be stored, not dropped
        base["parse_status"] = "failed"
        base["parse_error"] = exc.__class__.__name__
        base["parent_type"] = "document"
        base["parent_content"] = f"The file could not be parsed ({exc.__class__.__name__}). No events were invented."
        base["events"] = []
        return base


def _looks_json(text: str) -> bool:
    stripped = text.lstrip()
    return stripped.startswith("{") or stripped.startswith("[")


def _pdf(base: dict, data: bytes) -> dict:
    from pypdf import PdfReader

    reader = PdfReader(io.BytesIO(data))
    pages = []
    for index, page in enumerate(reader.pages, start=1):
        text = (page.extract_text() or "").strip()
        if text:
            pages.append((index, text[:MAX_TEXT]))
    if not pages:
        base["parse_status"] = "partial"
        base["parse_error"] = "no_extractable_text"
        base["parent_content"] = "The PDF had no extractable text. Scanned pages are not read without a vision pass."
        return base
    # One fragment per page. The first page is the parent; the rest are events so each page stays addressable.
    first_no, first_text = pages[0]
    base["parent_type"] = "document"
    base["parent_content"] = first_text
    base["event_time"] = _iso(parse_timestamp(first_text))
    base["events"] = [
        _event("document", text, attributes={"page": number, "role": "page"})
        for number, text in pages[1:]
    ]
    base["attributes_extra"] = {"page": first_no, "role": "page"}
    if _INJECTION.search("\n".join(text for _, text in pages)):
        base["injection"] = True
    return base


def _docx(base: dict, data: bytes) -> dict:
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            infos = archive.infolist()
            if len(infos) > MAX_DOCX_ENTRIES or sum(item.file_size for item in infos) > MAX_DOCX_UNCOMPRESSED:
                base["parse_status"] = "failed"
                base["parse_error"] = "docx_limit"
                base["parent_content"] = "The DOCX file exceeded the entry or uncompressed-size limit. No text was read."
                return base
            xml = archive.read("word/document.xml")
    except (zipfile.BadZipFile, KeyError) as exc:
        base["parse_status"] = "failed"
        base["parse_error"] = exc.__class__.__name__
        base["parent_content"] = "The DOCX file could not be parsed. No text was invented."
        return base
    root = ElementTree.fromstring(xml)
    texts = [node.text for node in root.iter() if node.tag.endswith("}t") and node.text]
    content = "\n".join(texts).strip()
    if not content:
        base["parse_status"] = "partial"
        base["parse_error"] = "no_extractable_text"
        base["parent_content"] = "The DOCX file had no extractable text."
        return base
    base["parent_type"] = "document"
    base["parent_content"] = content[:MAX_TEXT]
    base["truncated"] = len(content) > MAX_TEXT
    base["event_time"] = _iso(parse_timestamp(content))
    if _INJECTION.search(content):
        base["injection"] = True
    return base


def _csv(base: dict, text: str) -> dict:
    rows = list(csv.reader(io.StringIO(text)))
    if not rows:
        base["parse_status"] = "failed"
        base["parse_error"] = "empty_csv"
        base["parent_content"] = "The CSV file had no rows."
        return base
    header = [cell.strip() for cell in rows[0]]
    body = rows[1:]
    kept = body[:500]
    base["truncated"] = len(body) > 500
    numeric = [index for index, name in enumerate(header) if name and _column_numeric(kept, index)]
    preview = f"CSV columns: {', '.join(header)}. Row count: {len(body)}."
    if base["truncated"]:
        preview += " Later rows were truncated."
    events = []
    if numeric:
        base["parent_type"] = "metric"
        for row in kept:
            if not any(cell.strip() for cell in row):
                continue
            observed = parse_timestamp(" ".join(row))
            pairs = []
            for index in numeric:
                if index < len(row) and row[index].strip():
                    pairs.append(f"{header[index]}={row[index].strip()}")
            if not pairs:
                continue
            events.append(
                _event(
                    "metric",
                    " ".join(pairs),
                    observed_at=observed,
                    attributes={"format": "csv", "columns": header},
                )
            )
    else:
        base["parent_type"] = "document"
    base["parent_content"] = preview
    base["events"] = events[:MAX_EVENTS]
    if len(events) > MAX_EVENTS:
        base["truncated"] = True
    return base


def _column_numeric(rows: list[list[str]], index: int) -> bool:
    seen = 0
    good = 0
    for row in rows[:20]:
        if index >= len(row) or not row[index].strip():
            continue
        seen += 1
        try:
            float(row[index])
            good += 1
        except ValueError:
            return False
    return seen > 0 and good == seen


def _json(base: dict, text: str) -> dict:
    try:
        parsed = json.loads(text)
    except json.JSONDecodeError as exc:
        base["parse_status"] = "failed"
        base["parse_error"] = "JSONDecodeError"
        base["parent_content"] = f"The JSON file could not be parsed ({exc.msg}). No events were invented."
        return base
    if _is_cloudwatch(parsed):
        return _cloudwatch(base, parsed)
    if _is_otel(parsed):
        return _otel(base, parsed)
    if _is_jaeger(parsed):
        return _jaeger(base, parsed)
    if _is_k8s(parsed):
        return _k8s(base, parsed)
    preview = json.dumps(parsed)[:4000]
    base["parent_type"] = "document"
    base["parent_content"] = preview
    base["truncated"] = len(json.dumps(parsed)) > 4000
    base["event_time"] = _iso(parse_timestamp(preview))
    return base


def _is_cloudwatch(parsed: object) -> bool:
    return isinstance(parsed, dict) and isinstance(parsed.get("logEvents"), list)


def _is_otel(parsed: object) -> bool:
    return isinstance(parsed, dict) and isinstance(parsed.get("resourceSpans"), list)


def _is_jaeger(parsed: object) -> bool:
    if isinstance(parsed, dict) and isinstance(parsed.get("data"), list):
        return any(isinstance(item, dict) and "spans" in item for item in parsed["data"])
    return isinstance(parsed, dict) and isinstance(parsed.get("spans"), list)


def _is_k8s(parsed: object) -> bool:
    items = parsed if isinstance(parsed, list) else [parsed]
    return any(isinstance(item, dict) and ("involvedObject" in item or item.get("reason")) for item in items)


def _cloudwatch(base: dict, parsed: dict) -> dict:
    events = []
    for item in parsed.get("logEvents") or []:
        if not isinstance(item, dict):
            continue
        message = str(item.get("message") or "")
        observed = None
        raw_ts = item.get("timestamp")
        if isinstance(raw_ts, (int, float)):
            observed = datetime.fromtimestamp(raw_ts / 1000, tz=UTC)
        events.append(_event("log", message, observed_at=observed, attributes={"format": "cloudwatch"}))
        if len(events) >= MAX_EVENTS:
            base["truncated"] = True
            break
    base["parent_type"] = "log"
    base["parent_content"] = f"CloudWatch export with {len(parsed.get('logEvents') or [])} log events."
    base["events"] = events
    return base


def _otel(base: dict, parsed: dict) -> dict:
    events = []
    for resource in parsed.get("resourceSpans") or []:
        for scope in resource.get("scopeSpans") or resource.get("instrumentationLibrarySpans") or []:
            for span in scope.get("spans") or []:
                name = str(span.get("name") or "span")
                start = _nano(span.get("startTimeUnixNano"))
                end = _nano(span.get("endTimeUnixNano"))
                duration_ms = None
                if start is not None and end is not None and end >= start:
                    duration_ms = (end - start) / 1_000_000
                status = ((span.get("status") or {}).get("code")) if isinstance(span.get("status"), dict) else ""
                content = f"span {name} duration_ms={duration_ms if duration_ms is not None else 'unknown'} status={status} trace={span.get('traceId') or ''}"
                events.append(
                    _event(
                        "trace",
                        content,
                        attributes={"format": "otel", "duration_ms": duration_ms, "trace_id": span.get("traceId") or ""},
                    )
                )
                if len(events) >= MAX_EVENTS:
                    base["truncated"] = True
                    break
    base["parent_type"] = "trace"
    base["parent_content"] = f"OpenTelemetry export with {len(events)} spans."
    base["events"] = events
    return base


def _nano(value: object) -> int | None:
    if isinstance(value, bool) or value is None or value == "":
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, str):
        try:
            return int(value)
        except ValueError:
            return None
    return None


def _jaeger(base: dict, parsed: dict) -> dict:
    data = parsed.get("data")
    traces = data if isinstance(data, list) else [parsed]
    events = []
    for trace in traces:
        if not isinstance(trace, dict):
            continue
        trace_id = trace.get("traceID") or ""
        for span in trace.get("spans") or []:
            if not isinstance(span, dict):
                continue
            duration_us = span.get("duration")
            duration_ms = (float(duration_us) / 1000) if isinstance(duration_us, (int, float)) else None
            tags = span.get("tags") or []
            errored = any(isinstance(tag, dict) and tag.get("key") == "error" and tag.get("value") for tag in tags)
            content = (
                f"span {span.get('operationName') or 'span'} duration_ms={duration_ms if duration_ms is not None else 'unknown'} "
                f"error={errored} trace={trace_id}"
            )
            events.append(
                _event(
                    "trace",
                    content,
                    attributes={"format": "jaeger", "duration_ms": duration_ms, "trace_id": trace_id, "error": errored},
                )
            )
            if len(events) >= MAX_EVENTS:
                base["truncated"] = True
                break
    base["parent_type"] = "trace"
    base["parent_content"] = f"Jaeger export with {len(events)} spans."
    base["events"] = events
    return base


def _k8s(base: dict, parsed: object) -> dict:
    items = parsed if isinstance(parsed, list) else [parsed]
    events = []
    for item in items:
        if not isinstance(item, dict):
            continue
        reason = str(item.get("reason") or "")
        message = str(item.get("message") or "")
        raw_involved = item.get("involvedObject")
        involved = raw_involved if isinstance(raw_involved, dict) else {}
        raw_metadata = item.get("metadata")
        metadata = raw_metadata if isinstance(raw_metadata, dict) else {}
        name = str(involved.get("name") or metadata.get("name") or "")
        when = str(item.get("lastTimestamp") or item.get("eventTime") or "")
        content = f"kubernetes {reason} {name} {message} {when}".strip()
        events.append(_event("log", content, attributes={"format": "kubernetes", "reason": reason, "service": name}))
        if len(events) >= MAX_EVENTS:
            base["truncated"] = True
            break
    base["parent_type"] = "log"
    base["parent_content"] = f"Kubernetes events: {len(events)}."
    base["events"] = events
    return base


def _diff(base: dict, text: str) -> dict:
    base["parent_type"] = "deployment"
    clipped = text[:MAX_TEXT]
    base["parent_content"] = clipped
    base["truncated"] = len(text) > MAX_TEXT
    base["events"] = [
        _event("deployment", clipped, attributes={"format": "diff", "kind": "git_diff"})
    ]
    return base


def _prometheus(text: str) -> bool:
    interesting = 0
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if _PROM.match(stripped):
            interesting += 1
        else:
            return False
        if interesting >= 2:
            return True
    return False


def _prom(base: dict, text: str) -> dict:
    events = []
    for line in text.splitlines():
        stripped = line.strip()
        match = _PROM.match(stripped)
        if not match:
            continue
        events.append(
            _event(
                "metric",
                f"{match.group('name')} {match.group('labels') or ''} {match.group('value')}".strip(),
                attributes={"format": "prometheus", "name": match.group("name"), "value": float(match.group("value"))},
            )
        )
        if len(events) >= MAX_EVENTS:
            base["truncated"] = True
            break
    base["parent_type"] = "metric"
    base["parent_content"] = f"Prometheus text with {len(events)} samples."
    base["events"] = events
    return base


_REASON_RANK = {"ends": 5, "time_span": 4, "first_of_kind": 3, "duplicate_representative": 2, "fill": 1}


def _message_key(line: str) -> str:
    text = _TS.sub(" ", line)
    text = _NGINX_TS.sub(" ", text)
    return re.sub(r"\s+", " ", text).strip().lower()


def _line_score(line: str, first_of_kind: bool) -> int:
    """Higher means more worth keeping. Ties later break on line number."""

    score = 8 if first_of_kind else 0
    lowered = line.lower()
    if re.search(r"\brecovered\b|error_rate\s*[:=]\s*0", lowered):
        score += 6
    if re.search(r"deployment|revision", lowered):
        score += 5
    if re.search(r"unauthorized|failed login|api[_ ]?key", lowered):
        score += 4
    if re.search(r"saturat|too many|no space|queue_depth|packet loss|cpu_percent", lowered):
        score += 3
    if re.search(r"timeout|refused", lowered):
        score += 2
    if _LEVEL.search(line):
        score += 1
    return score


def _choose_lines(
    candidates: list[tuple[int, int, str]], cap: int
) -> tuple[list[tuple[int, int, str, str]], dict]:
    """Keep both ends, one strong line from each span, and at most two copies of one message."""

    ordered = sorted(candidates, key=lambda item: item[1])
    groups: dict[str, list[tuple[int, int, str]]] = {}
    first_of_key: dict[str, int] = {}
    for item in ordered:
        key = _message_key(item[2])
        groups.setdefault(key, []).append(item)
        first_of_key.setdefault(key, item[1])
    reduced: list[tuple[int, int, str]] = []
    duplicate_omitted = 0
    over_keys: set[str] = set()
    for key, group in groups.items():
        if len(group) <= DUPLICATE_CAP:
            reduced.extend(group)
            continue
        over_keys.add(key)
        reduced.append(group[0])
        reduced.append(group[-1])
        duplicate_omitted += len(group) - DUPLICATE_CAP
    reduced.sort(key=lambda item: item[1])

    def score(item: tuple[int, int, str]) -> int:
        key = _message_key(item[2])
        return _line_score(item[2], item[1] == first_of_key.get(key))

    chosen: dict[int, tuple[int, int, str]] = {}
    preliminary: dict[int, str] = {}

    def take(item: tuple[int, int, str], reason: str) -> None:
        line = item[1]
        if line in chosen:
            if _REASON_RANK[reason] > _REASON_RANK[preliminary[line]]:
                preliminary[line] = reason
            return
        if len(chosen) >= cap:
            return
        chosen[line] = item
        preliminary[line] = reason

    if reduced and len(reduced) <= cap:
        for item in reduced:
            take(item, "fill")
    elif reduced:
        take(reduced[0], "ends")
        take(reduced[-1], "ends")
        lo = reduced[0][1]
        hi = reduced[-1][1]
        spans: list[list[tuple[int, int, str]]] = [[] for _ in range(8)]
        for item in reduced:
            index = 0 if hi == lo else min(7, (item[1] - lo) * 8 // (hi - lo))
            spans[index].append(item)
        for span in spans:
            if not span:
                continue
            best = min(span, key=lambda item: (-score(item), item[1]))
            take(best, "time_span")
        for item in sorted(reduced, key=lambda item: (-score(item), item[1])):
            take(item, "fill")
            if len(chosen) >= cap:
                break

    first_line = reduced[0][1] if reduced else None
    last_line = reduced[-1][1] if reduced else None
    picked: list[tuple[int, int, str, str]] = []
    used: set[str] = set()
    for line in sorted(chosen):
        item = chosen[line]
        key = _message_key(item[2])
        if line in {first_line, last_line}:
            reason = "ends"
        elif preliminary.get(line) == "time_span":
            reason = "time_span"
        elif line == first_of_key.get(key):
            reason = "first_of_kind"
        else:
            reason = "duplicate_representative"
        used.add(reason)
        picked.append((item[0], item[1], item[2], reason))
    summary = {
        "examined": len(candidates),
        "stored": len(picked),
        "omitted": max(0, len(candidates) - len(picked)),
        "duplicate_copies_omitted": duplicate_omitted,
        "reasons": sorted(used),
        "stratified": len(candidates) > cap,
    }
    return picked, summary


def _iter_lines(data: bytes, read_size: int):
    """Yield lines without building a second copy of the whole file."""

    decoder = codecs.getincrementaldecoder("utf-8")(errors="replace")
    pending = ""
    view = memoryview(data)
    size = max(1, read_size)
    for start in range(0, len(view), size):
        pending += decoder.decode(bytes(view[start : start + size]))
        while "\n" in pending:
            line, pending = pending.split("\n", 1)
            if line.endswith("\r"):
                line = line[:-1]
            yield line
    pending += decoder.decode(b"", final=True)
    if pending.endswith("\r"):
        pending = pending[:-1]
    if pending:
        yield pending


def _scan_log(data: bytes, read_size: int) -> tuple[int, list[str], list[tuple[int, int, str]], int, bool]:
    source = 0
    head: list[str] = []
    candidates: list[tuple[int, int, str]] = []
    skipped = 0
    injection = False
    for line in _iter_lines(data, read_size):
        source += 1
        if source > MAX_SCAN:
            continue
        if len(head) < 40:
            head.append(line)
        if _INJECTION.search(line):
            injection = True
        if not line.strip():
            continue
        if not _significant(line):
            skipped += 1
            continue
        priority = 3 if _LEVEL.search(line) else 1
        if re.search(r"trace[_ ]?id|request[_ ]?id|cpu_percent|memory_mb|queue_depth", line, re.I):
            priority += 1
        candidates.append((priority, source, line))
    return source, head, candidates, skipped, injection


def _lines(base: dict, text: str, ext: str, *, raw: bytes | None = None, read_size: int = 65536) -> dict:
    if raw is None:
        raw = text.encode("utf-8")
    source_lines, head, candidates, skipped, injection = _scan_log(raw, read_size)
    if injection:
        base["injection"] = True
    examined = min(source_lines, MAX_SCAN)
    reasons: list[str] = []
    if source_lines > MAX_SCAN:
        base["truncated"] = True
        reasons.append("over_scan_cap")
    classified = _classify_lines(head)
    base["source_lines"] = source_lines
    base["lines_not_examined"] = max(0, source_lines - examined)
    base["processing_status"] = "partial" if base["lines_not_examined"] else "complete"
    if skipped:
        reasons.append("not_significant")
    chosen, selection = _choose_lines(candidates, MAX_EVENTS)
    if selection["stratified"]:
        base["truncated"] = True
        reasons.append("over_event_cap")
        reasons.append("stratified_cap")
    if selection["duplicate_copies_omitted"]:
        reasons.append("duplicate_budget")
    events = []
    for _priority, number, line, reason in chosen:
        kind = "log" if classified == "log" else "document"
        events.append(
            _event(kind, line, attributes={"format": classified, "line": number, "selection_reason": reason})
        )
    selection["stored"] = len(events)
    selection["reasons"] = sorted(
        {
            event["attributes"].get("selection_reason")
            for event in events
            if event["attributes"].get("selection_reason")
        }
    )
    base["selection"] = {
        "examined": selection["examined"],
        "stored": selection["stored"],
        "omitted": selection["omitted"],
        "duplicate_copies_omitted": selection["duplicate_copies_omitted"],
        "reasons": selection["reasons"],
    }
    base["lines_seen"] = examined
    base["stored_events"] = len(events)
    base["omitted_events"] = max(0, source_lines - len(events))
    base["omit_reasons"] = reasons

    def document_text() -> str:
        return text if text else raw.decode("utf-8", errors="replace")

    if classified == "document" or ext in {".txt", ".md", ".yaml", ".yml"} and not events:
        document = document_text()
        base["parent_type"] = "document"
        base["parent_content"] = document[:MAX_TEXT]
        base["truncated"] = base["truncated"] or len(document) > MAX_TEXT
        base["event_time"] = _iso(parse_timestamp(document))
        base["events"] = []
        return base
    if ext in {".yaml", ".yml"} and not events:
        base["parent_type"] = "document"
        base["parent_content"] = document_text()[:MAX_TEXT]
        return base
    # Config-like YAML still needs its body on the parent so pool math can see the numbers.
    if ext in {".yaml", ".yml"}:
        document = document_text()
        base["parent_type"] = "document"
        base["parent_content"] = document[:MAX_TEXT]
        base["events"] = []
        base["truncated"] = len(document) > MAX_TEXT
        base.pop("selection", None)
        return base
    base["parent_type"] = "log" if classified == "log" or ext == ".log" else "document"
    shown = len(events)
    note = f"{shown} significant lines"
    if base["truncated"]:
        note += (
            f". Examined {base['lines_seen']} lines, stored {base['stored_events']}, "
            f"omitted {base['omitted_events']} ({', '.join(base['omit_reasons']) or 'cap'})"
        )
    base["parent_content"] = f"Parsed {base['filename']}: {note}. No lines were invented."
    base["events"] = events
    if events and events[0]["observed_at"]:
        base["event_time"] = events[0]["observed_at"]
    return base


def _classify_lines(lines: list[str]) -> str:
    sample = "\n".join(lines[:30])
    if any(_NGINX.match(line.strip()) for line in lines[:10] if line.strip()):
        return "log"
    if re.search(r"\b(ERROR|FATAL|WARN|INFO|DEBUG)\b", sample):
        return "log"
    if "docker" in sample.lower() and re.search(r"\b(ERROR|WARN)\b", sample):
        return "log"
    return "log" if any(_significant(line) for line in lines[:40]) else "document"
