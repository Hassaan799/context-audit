import json
import unittest

from context_audit import audit


def analyze(*events, rates=None):
    return audit(map(json.dumps, events), rates=rates)


def assistant(uid, **fields):
    return {"type": "assistant", "message": {"id": uid, "usage": fields}}


class UsageTests(unittest.TestCase):
    def test_stream_snapshots_replays_and_missing_fields(self):
        early = assistant("PRIVATE", input_tokens=25, output_tokens=1)
        later = assistant("PRIVATE", output_tokens=7, cache_read_input_tokens=30)
        report = analyze(early, later, early, assistant("other", output_tokens=2))
        self.assertEqual(report["usage"], dict(
            messages=2, messages_with_usage=2, status="partial",
            input_tokens=25, output_tokens=9, cache_read_input_tokens=30,
            cache_creation_input_tokens=None, total_tokens=64))
        self.assertNotIn("PRIVATE", json.dumps(report))
        self.assertNotIn("cost", report)

    def test_wrapped_and_raw_streams_with_interleaved_subagent(self):
        def wrapped(event):
            return {"type": "stream_event", "parent_tool_use_id": "sub", "event": event}

        start = {"type": "message_start", "message": {"id": "a", "usage": {"input_tokens": 9}}}
        sub = {"type": "message_start", "message": {"id": "b", "usage": {"input_tokens": 7}}}
        delta = {"type": "message_delta", "usage": {"output_tokens": 3}}
        report = analyze(start, wrapped(sub), delta, wrapped(delta), wrapped({"type": "message_stop"}),
                         {"type": "message_delta", "usage": {"output_tokens": 6}},
                         {"type": "message_stop"}, assistant("a", output_tokens=6),
                         {"type": "result", "usage": {"output_tokens": 999}})
        self.assertEqual(report["usage"]["messages"], 2)
        self.assertEqual(report["usage"]["total_tokens"], 25)

    def test_anonymous_and_request_fallback(self):
        row = dict(type="assistant", usage={"input_tokens": 3})
        self.assertEqual(analyze(row, row)["usage"]["input_tokens"], 6)
        row["requestId"] = "request"
        self.assertEqual(analyze(row, row)["usage"]["input_tokens"], 3)
        row.update(message_id="a")
        self.assertEqual(analyze(row, dict(row, message_id="b"))["usage"]["input_tokens"], 6)

    def test_request_identified_before_message(self):
        start = dict(type="assistant", requestId="q", usage={"input_tokens": 10})
        update = dict(assistant("a", input_tokens=10, output_tokens=8), requestId="q")
        usage = analyze(start, update, start)["usage"]
        self.assertEqual(usage["total_tokens"], 18)
        self.assertEqual(usage["messages"], 1)

    def test_request_ids_disambiguate_interleaved_deltas(self):
        def event(request_id, kind, **usage):
            return dict(type=kind, requestId=request_id, usage=usage)

        usage = analyze(event("one", "message_start", input_tokens=2),
                        event("two", "message_start", input_tokens=3),
                        event("one", "message_delta", output_tokens=7),
                        event("two", "message_delta", output_tokens=11))["usage"]
        self.assertEqual(usage["total_tokens"], 23)
        self.assertEqual(usage["messages"], 2)

    def test_anonymous_deltas_until_stop(self):
        delta = {"type": "message_delta", "usage": {"output_tokens": 3}}
        usage = analyze(delta, delta, {"type": "message_stop"}, delta)["usage"]
        self.assertEqual(usage["total_tokens"], 6)

    def test_ignore_unrelated_records_and_malformed_counters(self):
        rows = [assistant("a", input_tokens=v) for v in [True, -3, 0.4, "55", {}, None]]
        rows += [{"role": "user", "usage": {"input_tokens": 33}},
                 {"type": "system", "usage": {"output_tokens": 9}},
                 {"type": "assistant", "message": {"id": "b", "usage": []}}]
        usage = analyze(*rows)["usage"]
        self.assertEqual(usage["messages"], 2)
        self.assertEqual(usage["status"], "unavailable")
        self.assertIsNone(usage["total_tokens"])

    def test_cache_breakdown_is_never_added_twice(self):
        parts = dict(ephemeral_5m_input_tokens=20, ephemeral_1h_input_tokens=15)
        usage = analyze(assistant("a", cache_creation=parts, cache_creation_input_tokens=35),
                        assistant("b", cache_creation=parts))["usage"]
        self.assertEqual(usage["cache_creation_input_tokens"], 70)

    def test_exact_cost_for_all_categories_and_zero(self):
        row = assistant("a", input_tokens=2, output_tokens=3,
                        cache_read_input_tokens=4, cache_creation_input_tokens=5)
        report = analyze(row, rates=["1.25", "2", ".1", "3"])
        self.assertEqual(report["usage"]["status"], "complete")
        self.assertEqual(report["usage"]["total_tokens"], 14)
        self.assertEqual(report["cost"]["total_usd"], "0.0000239")
        self.assertEqual(report["cost"]["breakdown_usd"]["cache_read_input_tokens"], "0.0000004")
        self.assertEqual(analyze(row, rates=[0]*4)["cost"]["total_usd"], "0")

    def test_partial_and_absent_usage_cost(self):
        rates = [1]*4
        report = analyze(assistant("a", input_tokens=0), assistant("b"), rates=rates)
        self.assertEqual(report["cost"]["status"], "partial")
        self.assertEqual(report["cost"]["total_usd"], "0")
        self.assertIsNone(report["cost"]["breakdown_usd"]["output_tokens"])
        absent = analyze(assistant("a"), rates=rates)
        self.assertIsNone(absent["cost"]["total_usd"])
        self.assertEqual(absent["cost"]["status"], "unavailable")

    def test_missing_message_keeps_totals_partial(self):
        full = assistant("a", input_tokens=1, output_tokens=0,
                         cache_read_input_tokens=0, cache_creation_input_tokens=0)
        report = analyze(full, {"type": "assistant", "message": {"id": "b"}},
                         rates=["0.000000000001", 0, 0, 0])
        self.assertEqual(report["usage"]["messages_with_usage"], 1)
        self.assertEqual(report["cost"]["status"], "partial")
        self.assertEqual(report["cost"]["total_usd"], "0.000000000000000001")

    def test_synthetic_error_only_is_unavailable_not_free(self):
        error = assistant("placeholder", **dict.fromkeys(
            ("input_tokens", "output_tokens", "cache_read_input_tokens", "cache_creation_input_tokens"), 0))
        error["isApiErrorMessage"] = True
        error["message"]["model"] = "<synthetic>"
        report = analyze(error, rates=[1, 2, 3, 4])
        self.assertEqual(report["usage"]["status"], "unavailable")
        self.assertEqual(report["usage"]["messages"], 0)
        self.assertEqual(report["usage"]["synthetic_error_records"], 1)
        self.assertIsNone(report["usage"]["total_tokens"])
        self.assertIsNone(report["cost"]["total_usd"])

    def test_only_explicit_empty_synthetic_errors_are_excluded(self):
        zero = assistant("zero", input_tokens=0, output_tokens=0,
                         cache_read_input_tokens=0, cache_creation_input_tokens=0)
        error = dict(assistant("placeholder"), isApiErrorMessage=True)
        error["message"]["model"] = "<synthetic>"
        positive = dict(assistant("real", input_tokens=6), isApiErrorMessage=True)
        positive["message"]["model"] = "<synthetic>"
        data = analyze(error, zero)["usage"]
        self.assertEqual(data["total_tokens"], 0)
        self.assertEqual(data["messages"], 1)
        self.assertEqual(data["status"], "complete")
        self.assertEqual(analyze(error, positive)["usage"]["total_tokens"], 6)
        self.assertEqual(analyze(dict(error, isApiErrorMessage=False))["usage"]["messages"], 1)

    def test_invalid_rates(self):
        for rate in ("nan", "Infinity", "-1", "0e99", "", "2x", "1.0000000000001"):
            with self.subTest(rate=rate), self.assertRaises(ValueError):
                analyze(rates=[1, 2, 3, rate])
        with self.assertRaises(ValueError):
            analyze(rates=[1, 2])
