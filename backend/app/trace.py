"""W3C traceparent helpers. The header is propagated. Prompt text is not."""

from __future__ import annotations


def current_traceparent() -> str:
    try:
        from opentelemetry import trace

        ctx = trace.get_current_span().get_span_context()
        if ctx is None or not ctx.trace_id or not ctx.span_id:
            return ""
        flags = int(ctx.trace_flags)
        return f"00-{ctx.trace_id:032x}-{ctx.span_id:016x}-{flags:02x}"
    except Exception:
        return ""


def attach_traceparent(value: str) -> object | None:
    """Return an OpenTelemetry context token, or None when the header is empty."""

    parts = (value or "").strip().split("-")
    if len(parts) != 4 or parts[0] != "00":
        return None
    try:
        trace_id = int(parts[1], 16)
        span_id = int(parts[2], 16)
        if trace_id == 0 or span_id == 0:
            return None
        from opentelemetry import context, trace
        from opentelemetry.trace import NonRecordingSpan, SpanContext, TraceFlags

        span_context = SpanContext(
            trace_id=trace_id,
            span_id=span_id,
            is_remote=True,
            trace_flags=TraceFlags(int(parts[3], 16)),
        )
        ctx = trace.set_span_in_context(NonRecordingSpan(span_context))
        return context.attach(ctx)
    except Exception:
        return None


def detach_traceparent(token) -> None:
    if token is None:
        return
    try:
        from opentelemetry import context

        context.detach(token)
    except Exception:
        return
