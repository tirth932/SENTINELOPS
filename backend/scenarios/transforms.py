"""Evidence transformations. Factual comparisons belong to the evaluator, not to wording."""

from __future__ import annotations

import random
import re
from collections.abc import Callable
from datetime import UTC

_TS = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z")


def _logs(files: dict[str, str]) -> list[str]:
    return [name for name, body in files.items() if "\n" in body and not name.endswith((".yaml", ".yml", ".json"))]


def shuffle_lines(files: dict[str, str], seed: int = 1) -> dict[str, str]:
    rng = random.Random(seed)
    out = dict(files)
    for name in _logs(out):
        lines = [line for line in out[name].splitlines() if line.strip()]
        rng.shuffle(lines)
        out[name] = "\n".join(lines) + "\n"
    return out


def duplicate_records(files: dict[str, str]) -> dict[str, str]:
    out = dict(files)
    for name in _logs(out):
        lines = [line for line in out[name].splitlines() if line.strip()]
        if lines:
            out[name] = out[name].rstrip() + "\n" + lines[0] + "\n" + lines[0] + "\n"
    return out


def harmless_repeats(files: dict[str, str]) -> dict[str, str]:
    out = dict(files)
    for name in _logs(out):
        out[name] = out[name].rstrip() + "\n2026-04-12T07:00:00Z INFO service heartbeat status=200 path=/healthz\n" * 5
    return out


def high_volume_noise(files: dict[str, str]) -> dict[str, str]:
    out = dict(files)
    noise = "".join(
        f"2026-04-12T07:30:{index % 60:02d}Z INFO service request completed status=200 path=/browse id={index}\n"
        for index in range(200)
    )
    for name in _logs(out):
        out[name] = noise + out[name]
        break
    return out


def split_file(files: dict[str, str]) -> dict[str, str]:
    out = dict(files)
    name = next(iter(_logs(out)), None)
    if name is None:
        return out
    lines = [line for line in out.pop(name).splitlines() if line.strip()]
    mid = max(1, len(lines) // 2)
    stem = name.rsplit(".", 1)[0]
    out[f"{stem}-part-a.log"] = "\n".join(lines[:mid]) + "\n"
    out[f"{stem}-part-b.log"] = "\n".join(lines[mid:]) + "\n"
    return out


def merge_files(files: dict[str, str]) -> dict[str, str]:
    logs = _logs(files)
    if len(logs) < 2:
        return dict(files)
    out = {name: body for name, body in files.items() if name not in logs}
    merged = "\n".join(files[name].rstrip() for name in logs)
    out["merged.log"] = merged + "\n"
    return out


def shift_timezone(files: dict[str, str]) -> dict[str, str]:
    """Rewrite Zulu timestamps to the same instant in +05:30."""

    def _convert(match: re.Match[str]) -> str:
        from datetime import datetime, timedelta, timezone

        parsed = datetime.strptime(match.group(0), "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=UTC)
        local = parsed.astimezone(timezone(timedelta(hours=5, minutes=30)))
        return local.strftime("%Y-%m-%dT%H:%M:%S+05:30")

    return {name: _TS.sub(_convert, body) for name, body in files.items()}


def clock_skew(files: dict[str, str]) -> dict[str, str]:
    """Shift one timestamp and share a request id with the next distinct line.

    One tagged line cannot disclose skew. The engine still requires two rows.
    """

    out = dict(files)
    names = _logs(out)
    if not names:
        return out
    name = names[-1]
    original = out[name]
    newline = "\n" if original.endswith("\n") else ""
    lines = original.splitlines()
    stamped = [index for index, line in enumerate(lines) if _TS.search(line)]
    if len(stamped) < 2:
        return out

    def _shift(match: re.Match[str]) -> str:
        from datetime import datetime, timedelta

        parsed = datetime.strptime(match.group(0), "%Y-%m-%dT%H:%M:%SZ") + timedelta(minutes=3)
        return parsed.strftime("%Y-%m-%dT%H:%M:%SZ")

    first, second = stamped[0], stamped[1]
    lines[first] = _TS.sub(_shift, lines[first], count=1)
    for index in (first, second):
        if "request_id=" not in lines[index] and "trace_id=" not in lines[index]:
            lines[index] = f"{lines[index]} request_id=skew-1"
    out[name] = "\n".join(lines) + newline
    return out


def remove_critical(files: dict[str, str]) -> dict[str, str]:
    out = dict(files)
    logs = _logs(out)
    if not logs:
        return out
    longest = max(logs, key=lambda name: len(out[name]))
    del out[longest]
    return out


def contradictory_measurements(files: dict[str, str]) -> dict[str, str]:
    out = dict(files)
    out["monitor-conflict.log"] = (
        "2026-04-12T10:18:21Z INFO checkout pool_used=12 pool_max=100\n"
        "2026-04-12T10:18:22Z INFO checkout active_connections=90\n"
    )
    return out


def deploy_after_failure(files: dict[str, str]) -> dict[str, str]:
    out = dict(files)
    name = next(iter(_logs(out)), None)
    if name is None:
        return out
    out[name] = out[name].rstrip() + "\n2026-04-12T23:50:00Z INFO deployment started revision abc123def999 service checkout\n"
    return out


def reword(files: dict[str, str]) -> dict[str, str]:
    out = {}
    for name, body in files.items():
        out[name] = body.replace("ERROR", "ERROR service-note").replace("INFO", "INFO service-note")
    return out


def low_severity_important(files: dict[str, str]) -> dict[str, str]:
    return {name: body.replace("ERROR", "INFO") for name, body in files.items()}


def high_severity_irrelevant(files: dict[str, str]) -> dict[str, str]:
    out = dict(files)
    name = next(iter(_logs(out)), None)
    if name is None:
        return out
    out[name] = out[name].rstrip() + "\n2026-04-12T06:00:00Z ERROR checkout NullPointerException in UnusedBanner\n"
    return out


def malformed_records(files: dict[str, str]) -> dict[str, str]:
    out = dict(files)
    name = next(iter(_logs(out)), None)
    if name is None:
        return out
    out[name] = "not-a-timestamp ??? garbage line\n" + out[name] + "truncated-tail\n"
    return out


TRANSFORMS: dict[str, Callable[[dict[str, str]], dict[str, str]]] = {
    "shuffle": shuffle_lines,
    "duplicate": duplicate_records,
    "harmless": harmless_repeats,
    "noise": high_volume_noise,
    "split": split_file,
    "merge": merge_files,
    "timezone": shift_timezone,
    "skew": clock_skew,
    "remove": remove_critical,
    "contradict": contradictory_measurements,
    "late_deploy": deploy_after_failure,
    "reword": reword,
    "low_severity": low_severity_important,
    "irrelevant_error": high_severity_irrelevant,
    "malformed": malformed_records,
}

# These may change the leading decision. The others should not.
EXPECT_CHANGE = {"remove", "contradict"}
