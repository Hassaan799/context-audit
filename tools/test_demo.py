"""Public demo integrity checks using only the tracked synthetic example."""

from pathlib import Path
import re
import tempfile
import unittest
from unittest.mock import patch

from tools import build_demo


class PublicDemoTests(unittest.TestCase):
    def test_public_page_is_current_and_offline(self):
        page = build_demo.build()
        self.assertEqual(page, build_demo.DEMO.read_text(encoding="utf-8"),
                         "Run python3 -m tools.build_demo to refresh the synthetic demo")
        ids = re.findall(r' id="([^"]+)"', page)
        self.assertEqual(len(ids), len(set(ids)))
        self.assertTrue({"session", "comparison", "feedback", "tokens", "cost"} <= set(ids))
        self.assertIn("default-src 'none'", page)
        self.assertIn("form-action 'none'", page)
        self.assertNotRegex(page, r"https?://|\b(src|href)=|fetch\(|sendBeacon|WebSocket|XMLHttpRequest")
        self.assertNotRegex(page, r"localStorage|sessionStorage|clipboard\.|settings\.py|msg_0|TIMEOUT")
        self.assertIn("Token counts are simulated", page)
        self.assertIn("9,216", page)
        self.assertIn("$0.0304128", page)

    def test_replaced_fixture_rejected_before_audit(self):
        with tempfile.TemporaryDirectory() as work, patch.object(build_demo, "ROOT", Path(work)):
            Path(work, "example.jsonl").write_text("PRIVATE", encoding="utf-8")
            with patch.object(build_demo, "audit") as audit:
                with self.assertRaisesRegex(ValueError, "example has changed"):
                    build_demo.build()
                audit.assert_not_called()
