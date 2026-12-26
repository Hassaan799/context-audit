"""Synthetic cases for the local transcript checker."""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from tools.validate_sessions import validate


class ValidationTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)

    def test_explicit_only_aggregate(self):
        file = self.root / "PRIVATE.jsonl"
        file.write_bytes(Path(__file__).with_name("example.jsonl").read_bytes())
        (self.root / "unused.jsonl").write_text("PRIVATE", encoding="utf-8")
        original = file.read_bytes()
        result = validate([file])
        self.assertEqual(result["checked"], 1)
        self.assertEqual(result["usage_verified"], 1)
        self.assertEqual(result["ranges"], 2)
        self.assertEqual(result["dashboards"], 1)
        self.assertEqual(result["range_disagreements"], 0)
        self.assertEqual(result["tool_results"], 3)
        self.assertNotIn("PRIVATE", json.dumps(result))
        self.assertEqual(file.read_bytes(), original)
        self.assertEqual(len(list(self.root.iterdir())), 2)

    def test_failures_exclude_private_data(self):
        path = self.root / "PRIVATE.jsonl"
        path.write_text('{"PRIVATE":', encoding="utf-8")
        proc = subprocess.run([sys.executable, "-m", "tools.validate_sessions", str(path)],
                              capture_output=True, text=True, cwd=Path(__file__).resolve().parent)
        self.assertEqual(proc.returncode, 1)
        self.assertEqual(json.loads(proc.stdout)["invalid"], 1)
        self.assertNotIn("PRIVATE", proc.stdout + proc.stderr)

    def test_partial_unsupported_and_duplicate(self):
        partial = self.root / "partial.jsonl"
        partial.write_text('{"type":"assistant","message":{"id":"a","usage":{"input_tokens":3}}}')
        unknown = self.root / "unknown.jsonl"
        unknown.write_text('{}')
        result = validate([partial, unknown, partial])
        self.assertEqual(result["usage_unchecked"], 1)
        self.assertEqual(result["unsupported"], 1)
        self.assertEqual(result["duplicate"], 1)
        self.assertEqual(result["usage_verified"], 0)

    def test_range_must_match_an_earlier_result(self):
        from context_audit_local.audit import audit
        from tools.validate_sessions import check_ranges

        def row(*texts):
            return json.dumps({"content": [{"type": "tool_result", "content": t} for t in texts]})

        inputs = [row("a" * 80), row("b" * 80, "a" * 80)]
        report = audit(inputs)
        self.assertTrue(check_ranges(inputs, report))
        report["matches"][0]["source"] = 2
        self.assertFalse(check_ranges(inputs, report))
        inputs = [row("a" * 80, "a" * 80)]
        self.assertTrue(check_ranges(inputs, audit(inputs)))

    def test_role_only_metadata_and_placeholder_are_not_billed_calls(self):
        error = {"type": "assistant", "isApiErrorMessage": True,
                 "message": {"model": "<synthetic>", "role": "assistant", "id": "p",
                             "usage": {"input_tokens": 0, "output_tokens": 0,
                                       "cache_read_input_tokens": 0, "cache_creation_input_tokens": 0}}}
        metadata = {"type": "metadata", "message": {"role": "assistant", "content": []}}
        only = self.root / "only.jsonl"
        only.write_text(json.dumps(error))
        mixed = self.root / "mixed.jsonl"
        mixed.write_text(json.dumps(metadata) + "\n" + json.dumps(error) + "\n" +
                         Path(__file__).with_name("example.jsonl").read_text())
        result = validate([mixed, only])
        self.assertEqual(result["checked"], 2)
        self.assertEqual(result["usage_verified"], 1)
        self.assertEqual(result["error_only"], 1)
        self.assertEqual(result["dashboards"], 2)
        self.assertEqual(result["usage_disagreements"], 0)

    def test_disagreeing_snapshots_flagged_for_review(self):
        path = self.root / "snapshots.jsonl"
        rows = [json.dumps({"type": "assistant", "message": {"id": "m", "usage": {
            "input_tokens": 1, "output_tokens": n, "cache_read_input_tokens": 0,
            "cache_creation_input_tokens": 0}}}) for n in (10, 4)]
        path.write_text("\n".join(rows))
        self.assertEqual(validate([path])["usage_disagreements"], 1)
