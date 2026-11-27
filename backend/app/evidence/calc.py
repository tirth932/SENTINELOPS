"""Arithmetic the investigation is allowed to trust. Inputs come from evidence, not from a model."""

from __future__ import annotations

from datetime import datetime


def _record(
    *,
    formula: str,
    inputs: dict,
    unit: str,
    output: float | int | None,
    limitation: str,
    expression: str,
    evidence_ids: list[str] | None = None,
) -> dict:
    return {
        "formula": formula,
        "inputs": inputs,
        "input_values": inputs,
        "unit": unit,
        "output": output,
        "limitation": limitation,
        "expression": expression,
        "evidence_ids": evidence_ids or [],
    }


def pool_capacity(instances: int, per_instance: int, database_max: int, evidence_ids: list[str] | None = None) -> dict:
    """Configured capacity is not the same thing as observed concurrent sessions."""

    potential = instances * per_instance
    excess = potential - database_max
    note = f"{potential} is configured capacity, not a measurement of concurrent sessions."
    record = _record(
        formula="instances * pool_size - max_connections",
        inputs={"instances": instances, "per_instance": per_instance, "database_max": database_max},
        unit="connections",
        output=potential,
        limitation=note + " Closing a pooled session can return the connection to the pool instead of closing it.",
        expression=(
            f"{instances} instances × {per_instance} connections = {potential} potential connections. "
            f"Database maximum = {database_max}. Potential excess = {excess}."
        ),
        evidence_ids=evidence_ids,
    )
    record.update(
        {
            "instances": instances,
            "per_instance": per_instance,
            "potential": potential,
            "database_max": database_max,
            "excess": excess,
            "note": note,
        }
    )
    return record


def error_rate(errors: int, total: int, evidence_ids: list[str] | None = None) -> dict | None:
    if total <= 0:
        return None
    rate = errors / total
    record = _record(
        formula="errors / requests",
        inputs={"errors": errors, "total": total},
        unit="fraction",
        output=rate,
        limitation="The rate uses only the cited counts. It is not a cluster-wide rate.",
        expression=f"{errors} / {total} = {rate:.4f}",
        evidence_ids=evidence_ids,
    )
    record.update({"errors": errors, "total": total, "rate": rate})
    return record


def percentile(values: list[float], pct: float, evidence_ids: list[str] | None = None) -> dict | None:
    if not values:
        return None
    ordered = sorted(values)
    index = min(len(ordered) - 1, max(0, int(round((pct / 100) * (len(ordered) - 1)))))
    output = ordered[index]
    return _record(
        formula=f"nearest-rank p{pct:g}",
        inputs={"samples": ordered, "percentile": pct},
        unit="ms" if pct else "value",
        output=output,
        limitation="This is the nearest ranked sample, not an interpolated percentile from a complete population.",
        expression=f"p{pct:g} of {len(ordered)} samples = {output}",
        evidence_ids=evidence_ids,
    )


def growth(first: float, last: float, unit: str, evidence_ids: list[str] | None = None) -> dict | None:
    if first == 0:
        return None
    change = last - first
    return _record(
        formula="last - first",
        inputs={"first": first, "last": last},
        unit=unit,
        output=change,
        limitation="The change is between the cited samples only. It is not a fitted rate.",
        expression=f"{last} - {first} = {change} {unit}",
        evidence_ids=evidence_ids,
    )


def interval_seconds(start: str, end: str, evidence_ids: list[str] | None = None) -> dict | None:
    from datetime import datetime

    try:
        left = datetime.fromisoformat(start.replace("Z", "+00:00"))
        right = datetime.fromisoformat(end.replace("Z", "+00:00"))
    except ValueError:
        return None
    if left.tzinfo is None or right.tzinfo is None:
        return None
    seconds = (right - left).total_seconds()
    return _record(
        formula="failure_time - deploy_time",
        inputs={"start": start, "end": end},
        unit="seconds",
        output=seconds,
        limitation="The interval is temporal. It does not show that the earlier event caused the later one.",
        expression=f"{end} - {start} = {seconds} seconds",
        evidence_ids=evidence_ids,
    )


def session_breakdown(sample: dict, evidence_ids: list[str] | None = None) -> dict:
    """Observed session fields. Missing fields stay unknown."""

    keys = ("active", "idle", "idle_in_transaction", "connections_total", "checked_out")
    inputs = {key: sample.get(key) for key in keys if sample.get(key) is not None}
    return _record(
        formula="observed session counters",
        inputs=inputs,
        unit="sessions",
        output=inputs.get("connections_total"),
        limitation=(
            "These are observed counters from the cited line. They are not configured pool size, "
            "and an idle pooled connection is not the same as a closed PostgreSQL session."
        ),
        expression=", ".join(f"{key}={value}" for key, value in inputs.items()) or "no session counters",
        evidence_ids=evidence_ids,
    )


def series_summary(
    samples: list[tuple[str, float]],
    unit: str,
    evidence_ids: list[str] | None = None,
) -> dict | None:
    """Summarize an ordered series. Missing samples are reported and not filled in."""

    if len(samples) < 2:
        return None
    stamps = [stamp for stamp, _value in samples if stamp]
    values = [float(value) for _stamp, value in samples]
    record = _record(
        formula="min, max, last - first; median and nearest-rank percentiles when at least 3 samples exist",
        inputs={"values": values, "timestamps": stamps},
        unit=unit,
        output=values[-1] - values[0],
        limitation="Percentiles need at least 3 samples. A moving average needs at least 4. Gaps are not filled.",
        expression=f"last {values[-1]} - first {values[0]} = {values[-1] - values[0]} {unit}",
        evidence_ids=evidence_ids,
    )
    record["minimum"] = min(values)
    record["maximum"] = max(values)
    record["change"] = values[-1] - values[0]
    record["time_range"] = f"{stamps[0]} to {stamps[-1]}" if len(stamps) >= 2 else ""
    if len(values) >= 3:
        ordered = sorted(values)
        record["median"] = ordered[len(ordered) // 2]
        for label, pct in (("p90", 90), ("p95", 95), ("p99", 99)):
            ranked = percentile(values, pct, evidence_ids)
            if ranked:
                record[label] = ranked["output"]
    else:
        record["limitation"] += " Fewer than 3 samples, so median and percentiles were not calculated."
    if len(values) >= 4:
        window = values[-4:]
        record["moving_average"] = sum(window) / len(window)
        record["moving_average_window"] = 4
    gaps = _sample_gaps(stamps)
    if gaps:
        record["missing_samples"] = gaps
        record["limitation"] += " At least one interval is longer than twice the median gap. Those samples were not invented."
    return record


def _sample_gaps(stamps: list[str]) -> list[str]:
    instants = []
    for stamp in stamps:
        try:
            parsed = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
        except ValueError:
            continue
        if parsed.tzinfo is not None:
            instants.append((stamp, parsed))
    if len(instants) < 3:
        return []
    deltas = [(instants[index + 1][1] - instants[index][1]).total_seconds() for index in range(len(instants) - 1)]
    positive = sorted(delta for delta in deltas if delta > 0)
    if not positive:
        return []
    median = positive[len(positive) // 2]
    return [
        f"{instants[index][0]} to {instants[index + 1][0]}"
        for index, delta in enumerate(deltas)
        if delta > median * 2
    ]


def ratio(numerator: float, denominator: float) -> float | None:
    if denominator == 0:
        return None
    return numerator / denominator
