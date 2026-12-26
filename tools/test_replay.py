"""Offline unit tests for the checkout-only replay and volunteer trial tools."""

import json
from pathlib import Path
import tempfile
import unittest

from tools.compare_test_logs import POLICIES, evaluate, experiment, visible_lines
from tools.developer_trial import CASES, VERSIONS, exercises, treatment, write_trials
from tools.replay_report import render
from tools.summarize_trials import summarize


def fixtures():
    def state(failures):
        names = [f"PRIVATE_{i}_" + "x" * 80 for i in range(6)]
        lines = [name + (" ... FAIL" if i < failures else " ... ok") for i, name in enumerate(names)]
        return lines, set(names[:failures])

    return {"before": state(4), "partial": state(2), "fixed": state(0)}


class ReplayTests(unittest.TestCase):
    def test_partial_change_preserves_repeated_failure_only_for_pass_filter(self):
        fail = "PRIVATE_" + "x" * 90
        previous = [fail + " ... FAIL\n", "another ... ok\n"]
        current = [previous[0], "another ... ERROR\n"]
        expected = {fail, "another"}
        dropped = evaluate(previous, current, expected, "omit_repeats")
        self.assertEqual(dropped["missed"], 1)
        self.assertEqual(dropped["rereads"], 0)
        self.assertEqual(evaluate(previous, current, expected, "omit_passes")["correct"], 1)

    def test_full_reread_charged_once(self):
        log = ["x" * 90 + " ... ok\n"]
        for key in ("omit_passes", "omit_repeats"):
            result = evaluate(log, log, set(), key)
            self.assertEqual(result["characters"], 2 * len(log[0]))
            self.assertEqual(result["rereads"], 1)
            self.assertEqual(result["correct"], 1)

    def test_aggregate_contains_no_source_or_fabricated_tokens(self):
        report = experiment(fixtures())
        self.assertEqual(len(report["trials"]), 9)
        self.assertEqual(report["totals"]["omit_passes"]["correct"], 9)
        self.assertIsNone(report["tokens"])
        self.assertNotIn("PRIVATE", json.dumps(report) + render(report))

    def test_allocation_and_controls(self):
        for index in range(len(CASES)):
            self.assertEqual({treatment(v, index) for v in VERSIONS}, set(POLICIES))
        for version in VERSIONS:
            tasks = exercises(fixtures(), visible_lines, version)
            self.assertEqual({treatment(version, i) for i in range(len(tasks))}, set(POLICIES))
            for i, task in enumerate(tasks):
                self.assertEqual(len(task["full"]), 6)
                if treatment(version, i) == "omit_passes":
                    self.assertIn(-1, task["shown"])
                    self.assertTrue(all(b == 0 or a == b for a, b in zip(task["shown"], task["full"])))

    def test_offline_anonymous_trials_no_overwrite(self):
        with tempfile.TemporaryDirectory() as work:
            folder = Path(work) / "trial"
            write_trials(folder, fixtures(), visible_lines)
            self.assertEqual(len(list(folder.iterdir())), 3)
            for path in folder.iterdir():
                page = path.read_text(encoding="utf-8")
                self.assertNotIn("PRIVATE", page)
                self.assertIn("default-src 'none'", page)
                self.assertNotRegex(page, r"https?://|fetch\(|sendBeacon|localStorage|clipboard\.")
            with self.assertRaises(FileExistsError):
                write_trials(folder, fixtures(), visible_lines)

    def test_response_scoring_and_privacy(self):
        with tempfile.TemporaryDirectory() as work:
            path = Path(work) / "PRIVATE.txt"
            draft = ("Context Audit triage v1 · A\nTask 1 · correct · initial\n"
                     "Task 2 · skipped · initial\nTask 3 · incorrect · revealed")
            path.write_text(draft, encoding="utf-8")
            report = summarize([path])
            self.assertEqual(report["response_files"], 1)
            self.assertEqual(report["by_treatment"]["full"]["correct_without_reveal"], 1)
            self.assertEqual(report["by_treatment"]["omit_repeats"]["skipped"], 1)
            self.assertEqual(report["by_treatment"]["omit_passes"]["revealed"], 1)
            self.assertNotIn("PRIVATE", json.dumps(report))
            with self.assertRaisesRegex(ValueError, "file 2"):
                summarize([path, path])
            for bad in (draft + "\nPRIVATE", draft.replace("Task 2", "Task 1"), draft[:-2]):
                path.write_text(bad, encoding="utf-8")
                with self.assertRaisesRegex(ValueError, "file 1"):
                    summarize([path])
