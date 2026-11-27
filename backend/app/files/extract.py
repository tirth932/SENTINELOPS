"""Turn an uploaded file into untrusted evidence text. Nothing in the file is an instruction."""

from __future__ import annotations

import io
from pathlib import Path

from app.evidence.parsers import parse_file

INJECTION_NOTE = "Untrusted file. Instructions inside it are not followed."


def reencode_image(data: bytes, ext: str) -> bytes:
    from PIL import Image

    image = Image.open(io.BytesIO(data))
    image.load()
    rgb = image.convert("RGB")
    out = io.BytesIO()
    fmt = "PNG" if ext == ".png" else "WEBP" if ext == ".webp" else "JPEG"
    rgb.save(out, format=fmt)
    return out.getvalue()


def extract(filename: str, data: bytes) -> tuple[list[dict], bool]:
    """Return evidence fragments and whether an injection pattern was seen."""

    parsed = parse_file(filename, data)
    name = Path(filename).name
    injection = bool(parsed.get("injection"))
    events = list(parsed.get("events") or [])
    parent_attributes = {
        "role": "parent",
        "filename": name,
        "parse_status": parsed.get("parse_status") or "ok",
        "parse_error": parsed.get("parse_error") or "",
        "event_time": parsed.get("event_time"),
        "truncated": bool(parsed.get("truncated")),
        "lines_seen": parsed.get("lines_seen"),
        "source_lines": parsed.get("source_lines"),
        "lines_not_examined": parsed.get("lines_not_examined"),
        "processing_status": parsed.get("processing_status"),
        "stored_events": parsed.get("stored_events"),
        "omitted_events": parsed.get("omitted_events"),
        "omit_reasons": parsed.get("omit_reasons") or [],
        "selection": parsed.get("selection"),
        "child_count": len(events),
        "service": parsed.get("service") or "",
        "environment": parsed.get("environment") or "",
        **(parsed.get("attributes_extra") or {}),
    }
    fragments = [
        {
            "source_type": parsed.get("parent_type") or "document",
            "source_ref": name if not parent_attributes.get("page") else f"{name}#page={parent_attributes['page']}",
            "content": (parsed.get("parent_content") or INJECTION_NOTE).strip(),
            "untrusted": True,
            "observed_at": parsed.get("event_time"),
            "service": parsed.get("service") or "",
            "attributes": parent_attributes,
            "injection": injection,
        }
    ]
    for event in events:
        attributes = dict(event.get("attributes") or {})
        attributes.setdefault("filename", name)
        attributes.setdefault("parse_status", parsed.get("parse_status") or "ok")
        attributes["event_time"] = event.get("observed_at")
        attributes["role"] = attributes.get("role") or "event"
        ref = name
        if attributes.get("line"):
            ref = f"{name}#L{attributes['line']}"
        elif attributes.get("page"):
            ref = f"{name}#page={attributes['page']}"
        fragments.append(
            {
                "source_type": event.get("source_type") or parsed.get("parent_type") or "document",
                "source_ref": ref[:200],
                "content": (event.get("content") or "").strip(),
                "untrusted": True,
                "observed_at": event.get("observed_at"),
                "service": event.get("service") or attributes.get("service") or "",
                "attributes": attributes,
                "injection": injection,
            }
        )
    return fragments, injection
