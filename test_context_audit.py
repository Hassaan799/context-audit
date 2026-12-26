import json
import unittest
from pathlib import Path
from context_audit import audit


def record(text, uid=None):
    return json.dumps({"content": [{"type": "tool_result", "content": text, "tool_use_id": uid}]})


class Tests(unittest.TestCase):
    def test_example(self):
        with Path(__file__).with_name("example.jsonl").open() as f:
            report = audit(f)
        self.assertEqual(report["matches"][0]["kind"], "unchanged read")
        self.assertEqual(report["matches"][1]["last"], 1)
        self.assertEqual(report["repeated_characters"], 191)

    def test_changed_error(self):
        rows = [record("trace\nerror A\nend"), record("trace\nerror B\nend")]
        matches = audit(rows, 1)["matches"]
        self.assertEqual([(m["first"], m["last"]) for m in matches], [(1, 1), (3, 3)])

    def test_skip_replayed_id(self):
        self.assertEqual(audit([record("x", "a")] * 2, 1)["results"], 1)

    def test_no_self_match(self):
        self.assertFalse(audit([record("abc\n" * 100)])["matches"])

    def test_threshold(self):
        self.assertFalse(audit([record("tiny")] * 2)["matches"])

    def test_no_content_in_report(self):
        msg = [{"type": "text", "text": "PRIVATE"}]
        report = audit([record(msg)] * 2, 1)
        self.assertEqual(report["repeated_characters"], 7)
        self.assertNotIn("PRIVATE", json.dumps(report))

    def test_bad_line(self):
        with self.assertRaisesRegex(ValueError, "line 2"):
            audit(["{}", "{"])

    def test_empty(self):
        self.assertEqual(audit([])["results"], 0)
