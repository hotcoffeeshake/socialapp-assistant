from __future__ import annotations

import sys
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
BACKEND_SRC = ROOT / "distributions" / "android" / "backend" / "src"
if str(BACKEND_SRC) not in sys.path:
    sys.path.insert(0, str(BACKEND_SRC))

from social_assistant.api import server as backend_server


class AndroidWatchModeLogicTest(unittest.TestCase):
    def test_parse_approval_mode_accepts_aliases(self) -> None:
        self.assertEqual(backend_server._parse_approval_mode("A"), "A")
        self.assertEqual(backend_server._parse_approval_mode("mode_a"), "A")
        self.assertEqual(backend_server._parse_approval_mode("B"), "B")
        self.assertEqual(backend_server._parse_approval_mode("mode_b"), "B")

    def test_parse_approval_mode_rejects_invalid_in_strict_mode(self) -> None:
        with self.assertRaises(ValueError):
            backend_server._parse_approval_mode("C", strict=True)

    def test_watch_autofill_guard_mode_b_review_only(self) -> None:
        should_fill = backend_server._should_autofill_on_watch(
            approval_mode="B",
            mode_b_auto_send_enabled=False,
            auto_fill_requested=True,
            dry_run=False,
        )
        self.assertFalse(should_fill)

    def test_watch_autofill_guard_mode_a_still_fills(self) -> None:
        should_fill = backend_server._should_autofill_on_watch(
            approval_mode="A",
            mode_b_auto_send_enabled=False,
            auto_fill_requested=True,
            dry_run=False,
        )
        self.assertTrue(should_fill)


if __name__ == "__main__":
    unittest.main()
