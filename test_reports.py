"""Integration checks with synthetic input only."""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from context_audit import audit
from context_audit_local.html import render


ROOT = Path(__file__).resolve().parent
RATES = ["--rates", "3", "15", "0.30", "3.75"]


class ReportTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.source = Path(directory.name, "PRIVATE-session.jsonl")
        self.destination = self.source.with_suffix(".html")
        self.source.write_bytes((ROOT / "example.jsonl").read_bytes())

    def run_cli(self, *args, expected=0):
        proc = subprocess.run(
            [sys.executable, str(ROOT / "context_audit.py"), str(self.source), *args],
            capture_output=True, text=True, encoding="utf-8",
        )
        self.assertEqual(proc.returncode, expected, proc.stderr)
        self.assertNotIn("PRIVATE", proc.stderr + proc.stdout)
        return proc.stdout

    def test_version_without_transcript(self):
        from context_audit_local import __version__
        for script in ("context_audit.py", "context_audit_benchmark.py"):
            output = subprocess.check_output([sys.executable, str(ROOT / script), "--version"], text=True)
            self.assertEqual(output.strip(), f"{script} {__version__}")

    def test_exact_example_cost_independent_of_repetition_threshold(self):
        report = json.loads(self.run_cli("--json", *RATES))
        self.assertEqual(report["usage"]["total_tokens"], 9216)
        self.assertEqual(report["estimated_repeated_tokens"], 48)
        self.assertEqual(report["cost"]["total_usd"], "0.0304128")
        high = json.loads(self.run_cli("--json", *RATES, "--min-chars", "500"))
        self.assertFalse(high["matches"])
        self.assertEqual(high["cost"], report["cost"])
        self.assertIn("Subscription limits", self.run_cli(*RATES))
        self.assertNotIn("cost", json.loads(self.run_cli("--json")))

    def test_feedback_is_independent_of_report_data(self):
        from context_audit_local import feedback
        from context_audit_local.benchmark import compare, summarize
        from context_audit_local.demo import tasks
        from context_audit_local.html import render_benchmark

        with self.source.open(encoding="utf-8") as stream:
            session = render(audit(stream, rates=RATES[1:]))
        demo = render_benchmark(summarize([compare(*pair) for pair in tasks()], "synthetic"))
        for page in (session, render(audit([])), demo):
            self.assertIn(feedback.DIALOG, page)
            self.assertIn(feedback.SCRIPT, page)
            self.assertIn('form-action \'none\'', page)
            self.assertNotRegex(page, r"<form|fetch\(|sendBeacon|localStorage|sessionStorage|clipboard\.")
        self.assertNotRegex(feedback.DIALOG + feedback.SCRIPT, r"0\.0304128|settings\.py|9,216|191 characters")
        self.assertIn('id="draft" readonly', feedback.DIALOG)

    def test_dashboard_offline_and_sorted(self):
        self.assertEqual(self.run_cli("--html", self.destination, *RATES), "")
        page = self.destination.read_text(encoding="utf-8")
        self.assertIn("default-src 'none'", page)
        self.assertNotRegex(page, r"https?://|\bsrc=|\bhref=|fetch\(|localStorage")
        self.assertIn("$0.0304128", page)
        self.assertIn('aria-sort="descending"', page)
        self.assertIn('data-filter="read"', page)
        self.assertIn('aria-label="Source or later record number"', page)
        self.assertIn("191 characters shown", page)
        self.assertLess(page.index('data-value="102"'), page.index('data-value="89"'))

    def test_chart_uses_priced_categories_only_for_positive_totals(self):
        data = (ROOT / "example.jsonl").read_text(encoding="utf-8").splitlines()
        for report in (audit(data), audit(data, rates=["0"] * 4), audit([], rates=RATES[1:])):
            self.assertNotIn('data-chart="cost"', render(report))
        page = render(audit(data, rates=["0", "1", "0", "0"]))
        ring = page.split('id="cost" hidden>', 1)[1].split('</svg>', 1)[0]
        self.assertIn('class="color1"', ring)
        self.assertIn('stroke-dasharray="100.000000 100"', ring)
        self.assertEqual(ring.count("stroke-dasharray"), 1)

    def test_partial_chart_preserves_known_cost_and_coverage(self):
        row = json.dumps({"type": "assistant", "message": {"usage": {"input_tokens": 2}}})
        page = render(audit([row], rates=RATES[1:]))
        self.assertIn("Partial usage · known counts only", page)
        self.assertIn('data-chart="cost"', page)
        self.assertIn("$0.000006", page)

    def test_private_values_absent_in_all_formats(self):
        secret = "PRIVATE</script><img src=x onerror=alert(1)>"
        rows = []
        for i in range(2):
            uid = secret + str(i)
            rows.extend([
                {"type": "assistant", "requestId": uid, "message": {
                    "id": uid, "model": secret, "usage": {"input_tokens": 9, "extra": secret},
                    "content": [{"type": "tool_use", "name": "Read", "id": uid,
                                 "input": {"file_path": "/PRIVATE/source.py"}}]}},
                {"type": "user", "message": {"content": [
                    {"type": "tool_result", "tool_use_id": uid, "content": secret * 3}]}},
            ])
        self.source.write_text("\n".join(map(json.dumps, rows)), encoding="utf-8")
        original = self.source.read_bytes()
        self.assertIn("unchanged read", self.run_cli(*RATES))
        self.assertEqual(json.loads(self.run_cli("--json"))["usage"]["input_tokens"], 18)
        self.run_cli("--html", self.destination, *RATES)
        page = self.destination.read_text(encoding="utf-8")
        self.assertNotIn("PRIVATE", page)
        self.assertNotIn("<img", page)
        self.assertIn("Partial usage", page)
        self.assertEqual(self.source.read_bytes(), original)

    def test_never_overwrite_transcript_or_existing_report(self):
        original = self.source.read_bytes()
        self.run_cli("--html", self.source, expected=2)
        self.destination.symlink_to(self.source)
        self.run_cli("--html", self.destination, expected=2)
        self.assertEqual(self.source.read_bytes(), original)

    def test_errors_leave_no_report(self):
        self.run_cli("--html", self.destination, "--json", expected=2)
        self.run_cli("--html", self.destination, "--rates", "1", "nan", "2", "3", expected=2)
        for data in (b'{"PRIVATE":', b'PRIVATE\xff', b'["PRIVATE"]'):
            self.source.write_bytes(data)
            self.run_cli("--html", self.destination, expected=2)
        self.assertFalse(self.destination.exists())

    def test_error_only_is_unavailable_in_every_output(self):
        row = {"type": "assistant", "isApiErrorMessage": True, "message": {
            "id": "PRIVATE", "model": "<synthetic>", "content": "PRIVATE",
            "usage": {"input_tokens": 0, "output_tokens": 0,
                      "cache_read_input_tokens": 0, "cache_creation_input_tokens": 0}}}
        self.source.write_text(json.dumps(row), encoding="utf-8")
        text = self.run_cli(*RATES)
        self.assertIn("Excluded 1 synthetic API error record", text)
        self.assertIn("Reported tokens (unavailable)", text)
        self.assertNotIn("$0", text)
        report = json.loads(self.run_cli("--json", *RATES))
        self.assertIsNone(report["cost"]["total_usd"])
        self.run_cli("--html", self.destination, *RATES)
        page = self.destination.read_text(encoding="utf-8")
        self.assertIn("Excluded 1 synthetic API error record", page)
        self.assertIn("No usage reported", page)
        self.assertIn("No reported tokens are available for pricing", page)
        self.assertNotIn("PRIVATE", page)

    def test_empty_and_unpriced_reports(self):
        page = render(audit([]))
        self.assertIn("No usage reported", page)
        self.assertIn("No repeated ranges", page)
        self.assertIn("--rates", page)
        self.assertNotIn("None", page)
