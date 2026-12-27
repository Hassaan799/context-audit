"""Only synthetic sessions are used in these comparisons."""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from context_audit_benchmark import benchmark


SCRIPT = Path(__file__).with_name("context_audit_benchmark.py")
SECRET = "PRIVATE"


def session(tokens, text, partial=False):
    usage = {"input_tokens": tokens, "output_tokens": 2, "cache_read_input_tokens": 3}
    if not partial:
        usage["cache_creation_input_tokens"] = 1
    assistant = {"type": "assistant", "message": {"id": SECRET, "usage": usage}}
    result = {"content": [{"type": "tool_result", "content": SECRET + text}]}
    # Replayed usage must count once even when measuring multiple transcripts.
    return "\n".join(map(json.dumps, [assistant, assistant, result]))


def cli(*args, expected=0):
    proc = subprocess.run([sys.executable, str(SCRIPT), *args], capture_output=True,
                          text=True, encoding="utf-8")
    if proc.returncode != expected or SECRET in proc.stdout + proc.stderr:
        raise AssertionError(f"Unexpected exit or private data in benchmark output ({proc.returncode})")
    return proc


class DemoTests(unittest.TestCase):
    def test_deterministic_tasks(self):
        output = cli("--demo", "--json").stdout
        self.assertEqual(output, cli("--demo", "--json", "--fail-on-regression", expected=1).stdout)
        data = json.loads(output)
        self.assertEqual(data["source"], "synthetic")
        self.assertEqual(data["token_source"], "simulated")
        first, retry, lost = data["pairs"]
        self.assertEqual(first["regressions"], 0)
        self.assertLess(first["tool_character_delta"], 0)
        self.assertEqual(retry["retry_delta"], 1)
        self.assertEqual(retry["regressions"], 0)
        self.assertEqual(retry["tool_character_delta"], 0)
        self.assertGreater(retry["token_delta"], 0)
        self.assertEqual(lost["regressions"], 1)
        self.assertEqual(data["summary"]["full"]["tests_passed"], 6)
        self.assertEqual(data["summary"]["shortened"]["tests_passed"], 5)
        self.assertEqual(data["summary"]["pairs_with_regressions"], 1)
        self.assertEqual(data["summary"]["pairs_with_extra_retries"], 1)
        self.assertIn("Simulated token counts", cli("--demo").stdout)

    def test_explicit_source_required(self):
        cli(expected=2)
        cli("--demo", "--manifest", "unused.json", expected=2)


class LocalBenchmarkTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name, "PRIVATE-suite")
        self.root.mkdir()
        self.manifest = self.root / "trial.benchmark.json"
        self.full = self.root / "PRIVATE-full.jsonl"
        self.short = self.root / "PRIVATE-short.jsonl"
        self.full.write_text(session(100, "longer"), encoding="utf-8")
        self.short.write_text(session(70, "tiny"), encoding="utf-8")
        self.pair = {
            "full": {"transcript": self.full.name, "retries": 0, "tests": {SECRET: True, "b": False}},
            "shortened": {"transcript": self.short.name, "retries": 1, "tests": {SECRET: False, "b": True}},
        }
        self.save(self.pair)

    def save(self, *pairs):
        self.manifest.write_text(json.dumps({"version": 1, "pairs": pairs}), encoding="utf-8")

    def test_swapped_outcomes_detected_even_with_equal_pass_counts(self):
        files = {path: path.read_bytes() for path in self.root.iterdir()}
        proc = cli("--manifest", self.manifest, "--json", "--fail-on-regression", expected=1)
        data = json.loads(proc.stdout)
        self.assertEqual(data["source"], "local")
        self.assertEqual(data["token_source"], "reported")
        totals = data["summary"]
        self.assertEqual(totals["full"]["tests_passed"], totals["shortened"]["tests_passed"])
        self.assertEqual(totals["regressions"], 1)
        self.assertEqual(totals["recoveries"], 1)
        self.assertEqual(totals["retry_delta"], 1)
        self.assertEqual(totals["tool_character_delta"], -2)
        self.assertEqual(totals["full"]["total_tokens"], 106)
        self.assertEqual(totals["token_delta"], -30)
        self.assertIn("token change -30", cli("--manifest", self.manifest).stdout)
        self.assertEqual(files, {path: path.read_bytes() for path in self.root.iterdir()})

    def test_extra_retries_and_more_tokens_are_separate_from_correctness(self):
        self.pair["shortened"]["tests"][SECRET] = True
        self.save(self.pair)
        self.short.write_text(session(120, "retry"), encoding="utf-8")
        proc = cli("--manifest", self.manifest, "--json", "--fail-on-regression")
        totals = json.loads(proc.stdout)["summary"]
        self.assertEqual(totals["regressions"], 0)
        self.assertEqual(totals["pairs_with_extra_retries"], 1)
        self.assertEqual(totals["token_delta"], 20)

    def test_partial_usage_does_not_create_apparent_savings(self):
        second = json.loads(json.dumps(self.pair))
        for key in second:
            second[key]["transcript"] = key + ".jsonl"
        (self.root / "full.jsonl").write_text(session(100, "log"), encoding="utf-8")
        (self.root / "shortened.jsonl").write_text(session(0, "log", True), encoding="utf-8")
        self.save(self.pair, second)
        data = benchmark(self.manifest)
        self.assertEqual(data["pairs"][1]["shortened"]["usage"]["status"], "partial")
        self.assertIsNone(data["pairs"][1]["token_delta"])
        self.assertEqual(data["summary"]["pairs_with_complete_usage"], 1)
        self.assertEqual(data["summary"]["full"]["total_tokens"], 212)
        self.assertIsNone(data["summary"]["shortened"]["total_tokens"])
        self.assertIsNone(data["summary"]["token_delta"])
        self.assertEqual(data["summary"]["regressions"], 2)
        self.assertIn("partial", cli("--manifest", self.manifest).stdout)

    def test_private_dashboard_and_safe_destination(self):
        target = self.root / "PRIVATE-benchmark.html"
        cli("--manifest", self.manifest, "--html", target, "--fail-on-regression", expected=1)
        page = target.read_text(encoding="utf-8")
        self.assertIn("Test regression", page)
        self.assertIn('data-failed="1" data-retry="1"', page)
        summary = page.split('<summary>', 1)[1].split('</summary>', 1)[0]
        self.assertIn("Test regression", summary)
        self.assertIn("Extra retries", summary)
        self.assertIn('data-pair="failed"', page)
        self.assertIn('data-pair="retry"', page)
        self.assertIn("Token change -30", page)
        self.assertNotIn(SECRET, page)
        self.assertIn("default-src 'none'", page)
        self.assertNotRegex(page, r"https?://|\bsrc=|\bhref=|fetch\(|localStorage")
        for path in (self.manifest, self.short, target):
            original = path.read_bytes()
            cli("--manifest", self.manifest, "--html", path, expected=2)
            self.assertEqual(original, path.read_bytes())

    def test_absent_usage_is_not_zero(self):
        self.short.write_text(json.dumps({"content": [{"type": "tool_result", "content": SECRET}]}))
        data = benchmark(self.manifest)
        self.assertIsNone(data["pairs"][0]["shortened"]["usage"]["total_tokens"])
        self.assertIsNone(data["summary"]["token_delta"])

    def test_reject_incomparable_or_invalid_runs(self):
        for bad in ({"tests": {}}, {"tests": {"a": True}}, {"tests": {SECRET: 1, "b": False}},
                    {"retries": -1}, {"retries": True}, {"retries": 0.5}, {"command": SECRET},
                    {"transcript": self.full.name}, {"transcript": self.short.as_posix()}):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                self.save(dict(self.pair, shortened=dict(self.pair["shortened"], **bad)))
                benchmark(self.manifest)
        self.save(self.pair, self.pair)
        with self.assertRaisesRegex(ValueError, "distinct"):
            benchmark(self.manifest)

    def test_reject_escape_and_symlink(self):
        outside = self.root.parent / "PRIVATE-outside.jsonl"
        outside.write_text(session(20, "outside"), encoding="utf-8")
        (self.root / "link.jsonl").symlink_to(outside)
        for name in ("../PRIVATE-outside.jsonl", "link.jsonl", "PRIVATE-missing.jsonl"):
            self.pair["shortened"]["transcript"] = name
            self.save(self.pair)
            proc = cli("--manifest", self.manifest, expected=2)
            self.assertIn("Pair 1 (shortened)", proc.stderr)
            self.assertFalse(proc.stdout)

    def test_reject_invalid_transcript_without_echoing_content(self):
        for content in (b"PRIVATE", b"\xff", b"{}", b""):
            self.short.write_bytes(content)
            cli("--manifest", self.manifest, "--json", expected=2)

    def test_reject_invalid_and_ambiguous_manifests(self):
        for content in ("PRIVATE", "[]", '{"version":1,"pairs":[]}', '{"version":2,"pairs":[{}]}',
                        '{"version":1,"pairs":[{"full":{},"full":{},"shortened":{}}]}'):
            self.manifest.write_text(content, encoding="utf-8")
            cli("--manifest", self.manifest, expected=2)
