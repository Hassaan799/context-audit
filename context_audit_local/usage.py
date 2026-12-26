"""Aggregate per-message usage without retaining message bodies or exporting IDs."""

import re
from decimal import Decimal, localcontext


FIELDS = ("input_tokens", "output_tokens", "cache_read_input_tokens", "cache_creation_input_tokens")
LABELS = ("Uncached input", "Output", "Cache reads", "Cache writes")


def _identifier(*values):
    return next((v for v in values if isinstance(v, str) and v), None)


def _count(value):
    return type(value) is int and value >= 0


def is_error_placeholder(event, message, usage):
    """Exclude explicitly synthetic API errors only when no positive counts exist."""
    if event.get("isApiErrorMessage") is not True or message.get("model") != "<synthetic>":
        return False
    if not isinstance(usage, dict):
        return True
    values = [usage.get(field) for field in FIELDS]
    detail = usage.get("cache_creation")
    if isinstance(detail, dict):
        values.extend(detail.values())
    return not any(_count(value) and value > 0 for value in values)


def error_notice(usage):
    count = usage.get("synthetic_error_records", 0)
    if not count:
        return ""
    noun = "record" if count == 1 else "records"
    return f"Excluded {count:,} synthetic API error {noun} with no positive token counts."


class Usage:
    def __init__(self):
        self.synthetic_error_records = 0
        self.messages = {}
        self.streams = {}
        self.requests = {}

    def observe(self, record):
        event = record.get("event") if record.get("type") == "stream_event" else record
        if not isinstance(event, dict):
            return
        kind = event.get("type")
        # A result event may contain a turn aggregate, duplicating per-message data.
        if kind not in (None, "assistant", "message", "message_start", "message_delta", "message_stop"):
            return
        stream = _identifier(record.get("parent_tool_use_id"))
        if kind == "message_stop":
            self.streams.pop(stream, None)
            return
        msg = event.get("message", event)
        if not isinstance(msg, dict) or msg.get("role") not in (None, "assistant"):
            return
        usage = msg.get("usage", event.get("usage"))
        if is_error_placeholder(event, msg, usage):
            self.synthetic_error_records += 1
            return
        if kind is None and msg.get("role") is None and usage is None:
            return

        message_id = _identifier(msg.get("id"), event.get("message_id"))
        request_id = _identifier(record.get("requestId"), record.get("request_id"))
        if message_id:
            key = ("message", message_id)
            # Some updates identify the request before the message ID arrives.
            if request_id:
                fallback = ("request", request_id)
                if fallback in self.messages:
                    self._merge(key, self.messages.pop(fallback))
                self.requests[request_id] = key
        elif request_id:
            key = self.requests.get(request_id, ("request", request_id))
        elif kind == "message_delta" and stream in self.streams:
            key = self.streams[stream]
        else:
            # Distinct anonymous messages cannot safely be deduplicated.
            key = object()
        if kind in ("message_start", "message_delta"):
            self.streams[stream] = key
        self._merge(key, usage)

    def _merge(self, key, usage):
        counts = self.messages.setdefault(key, {})
        if not isinstance(usage, dict):
            return
        for field in FIELDS:
            value = usage.get(field)
            if field == "cache_creation_input_tokens" and not _count(value):
                detail = usage.get("cache_creation")
                if isinstance(detail, dict):
                    parts = [detail.get(k) for k in ("ephemeral_5m_input_tokens", "ephemeral_1h_input_tokens")]
                    if all(map(_count, parts)):
                        value = sum(parts)
            if _count(value):
                # Updates are cumulative. Preserve omitted fields and ignore stale replays.
                counts[field] = max(counts.get(field, 0), value)

    def summary(self):
        totals = dict.fromkeys(FIELDS)
        for counts in self.messages.values():
            for field, value in counts.items():
                totals[field] = (totals[field] or 0) + value
        reported = sum(bool(c) for c in self.messages.values())
        complete = sum(len(c) == len(FIELDS) for c in self.messages.values())
        if not reported:
            status = "unavailable"
        elif complete == len(self.messages):
            status = "complete"
        else:
            status = "partial"
        summary = dict(status=status, messages=len(self.messages), messages_with_usage=reported,
                       **totals, total_tokens=sum(v or 0 for v in totals.values()) if reported else None)
        if self.synthetic_error_records:
            summary["synthetic_error_records"] = self.synthetic_error_records
        return summary


def parse_rate(value):
    """Fixed-point USD per million, with bounded length for exact arithmetic."""
    if not re.fullmatch(r"(?:[0-9]{1,12}(?:\.[0-9]{1,12})?|\.[0-9]{1,12})", str(value)):
        raise ValueError("Rates must be non-negative decimals (up to 12 digits on each side)")
    return Decimal(str(value))


def parse_rates(rates):
    if len(rates) != len(FIELDS):
        raise ValueError("Supply all four rates: input, output, cache read and cache write")
    return dict(zip(FIELDS, map(parse_rate, rates)))


def estimate_cost(usage, prices):
    amounts = {}
    with localcontext() as ctx:
        # Allow all 24 rate digits, the token count and two guard digits.
        ctx.prec = len(str(usage["total_tokens"] or 0)) + 26
        for field, rate in prices.items():
            tokens = usage[field]
            amounts[field] = None if tokens is None else rate * tokens / 1_000_000
        total = sum(v for v in amounts.values() if v is not None)
    return {
        "status": usage["status"],
        "rates_usd_per_million": {k: format(v, "f") for k, v in prices.items()},
        "breakdown_usd": {k: None if v is None else format(v, "f") for k, v in amounts.items()},
        "total_usd": None if usage["total_tokens"] is None else format(total, "f"),
    }
