from __future__ import annotations

import sys
import tempfile
from pathlib import Path
import unittest
from unittest import mock

from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from social_assistant.api.server import create_app
import social_assistant.api.server as server_module


class ApiContractSupersetTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmpdir = tempfile.TemporaryDirectory()
        self._tmpbase = Path(self._tmpdir.name)

        def _stub_analyze_profile_source(
            *,
            profile_id: str,
            source_text: str,
            llm_settings: dict[str, object],
            require_llm: bool = False,
        ) -> tuple[str, dict[str, object]]:
            return (
                f"[stub] profile={profile_id} source_len={len(source_text or '')}",
                {"generation_source": "test_stub", "llm_used": True},
            )

        def _stub_generate_profile_icebreakers(
            *,
            profile_id: str,
            source_text: str,
            analysis_text: str,
            llm_settings: dict[str, object],
            user_hint: str | None = None,
            require_llm: bool = False,
        ) -> tuple[list[dict[str, str]], dict[str, object]]:
            return (
                [
                    {"draft": f"{profile_id}，你最近最想做的一件事是什么？", "reason": "轻松开场"},
                    {"draft": "我有点好奇你平时怎么安排休息时间", "reason": "细节好奇"},
                    {"draft": "如果明天放假，你会怎么过？", "reason": "共鸣延展"},
                ],
                {"generation_source": "test_stub", "llm_used": True},
            )

        self._patchers = [
            mock.patch.object(server_module, "_analyze_profile_source", side_effect=_stub_analyze_profile_source),
            mock.patch.object(server_module, "_generate_profile_icebreakers", side_effect=_stub_generate_profile_icebreakers),
            mock.patch.object(server_module, "_runtime_llm_config_path", return_value=self._tmpbase / "llm_runtime.json"),
            mock.patch.object(server_module, "_runtime_vision_config_path", return_value=self._tmpbase / "vision_runtime.json"),
        ]
        for p in self._patchers:
            p.start()

        self.app = create_app(
            db_path=self._tmpbase / "contract.db",
            storage_backend="sqlite",
            android_settings_path=self._tmpbase / "android_watch.json",
            roi_config_path=self._tmpbase / "roi_profiles.json",
        )
        self.client = TestClient(self.app)

    def tearDown(self) -> None:
        for p in reversed(getattr(self, "_patchers", [])):
            p.stop()
        self._tmpdir.cleanup()

    def test_openapi_contains_android_superset_paths(self) -> None:
        r = self.client.get("/openapi.json")
        self.assertEqual(r.status_code, 200)
        paths = r.json().get("paths", {})

        required = [
            "/settings",
            "/watch/start",
            "/watch/stop",
            "/watch/status",
            "/watch/trigger",
            "/drafts/current",
            "/drafts/fill",
            "/drafts/regenerate",
            "/history",
            "/history/{turn_id}",
        ]
        for p in required:
            self.assertIn(p, paths, msg=f"missing path: {p}")

    def test_watch_draft_history_settings_contract(self) -> None:
        r0 = self.client.get("/settings")
        self.assertEqual(r0.status_code, 200)
        self.assertIn("approval_mode", r0.json())

        r1 = self.client.put(
            "/settings",
            json={
                "watch_packages": ["com.bumble.app"],
                "approval_mode": "A",
                "poll_interval_seconds": 10,
                "auto_fill_on_trigger": False,
                "dry_run": True,
            },
        )
        self.assertEqual(r1.status_code, 200)

        r2 = self.client.post(
            "/watch/trigger",
            json={
                "package_name": "com.bumble.app",
                "profile_id": "contract_case",
                "debug_visible_messages": ["[对方] 周末去哪玩"],
                "debug_raw_text": "[对方] 周末去哪玩",
                "debug_latest_message": "周末去哪玩",
                "debug_latest_speaker": "other",
            },
        )
        self.assertEqual(r2.status_code, 200)
        self.assertTrue(bool(r2.json().get("ok")))
        turn_id = int(r2.json()["turn_id"])

        r3 = self.client.get("/drafts/current")
        self.assertEqual(r3.status_code, 200)
        self.assertEqual(int(r3.json()["turn_id"]), turn_id)

        r4 = self.client.get("/history?limit=20")
        self.assertEqual(r4.status_code, 200)
        self.assertTrue(isinstance(r4.json().get("items"), list))

        r5 = self.client.get(f"/history/{turn_id}")
        self.assertEqual(r5.status_code, 200)
        self.assertEqual(int(r5.json()["turn_id"]), turn_id)

        r6 = self.client.post("/watch/start", json={"package_name": "com.bumble.app"})
        self.assertEqual(r6.status_code, 200)
        self.assertTrue(bool(r6.json().get("running")))

        r7 = self.client.get("/watch/status")
        self.assertEqual(r7.status_code, 200)
        self.assertIn("running", r7.json())

        r8 = self.client.post("/watch/stop")
        self.assertEqual(r8.status_code, 200)
        self.assertFalse(bool(r8.json().get("running")))


if __name__ == "__main__":
    unittest.main()
