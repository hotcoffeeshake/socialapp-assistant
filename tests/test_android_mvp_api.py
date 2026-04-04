from __future__ import annotations

import sys
from pathlib import Path
import tempfile
import unittest
import base64
from unittest import mock

from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from social_assistant.api.server import create_app
import social_assistant.api.server as server_module


class AndroidMvpApiTest(unittest.TestCase):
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
            hint = (user_hint or "").strip()
            base = hint or profile_id
            items = [
                {"draft": f"{base}，你周末一般怎么放松？", "reason": "轻松开场"},
                {"draft": f"看你提到{profile_id}，这点我挺好奇的", "reason": "细节好奇"},
                {"draft": f"如果你选一个城市短住，会选哪里？", "reason": "共鸣延展"},
            ]
            return items, {"generation_source": "test_stub", "llm_used": True}

        def _stub_generate_single_icebreaker(
            *,
            profile_id: str,
            source_text: str,
            analysis_text: str,
            llm_settings: dict[str, object],
            avoid_drafts: list[str],
            user_hint: str | None = None,
            require_llm: bool = False,
        ) -> tuple[dict[str, str], dict[str, object]]:
            hint = (user_hint or "").strip() or profile_id
            return (
                {"draft": f"{hint}，要不要聊聊你最近最上头的事？", "reason": "重生成功"},
                {"generation_source": "test_stub", "llm_used": True},
            )

        self._patchers = [
            mock.patch.object(server_module, "_analyze_profile_source", side_effect=_stub_analyze_profile_source),
            mock.patch.object(server_module, "_generate_profile_icebreakers", side_effect=_stub_generate_profile_icebreakers),
            mock.patch.object(server_module, "_generate_single_icebreaker", side_effect=_stub_generate_single_icebreaker),
            mock.patch.object(server_module, "_runtime_llm_config_path", return_value=self._tmpbase / "llm_runtime.json"),
            mock.patch.object(server_module, "_runtime_vision_config_path", return_value=self._tmpbase / "vision_runtime.json"),
        ]
        for p in self._patchers:
            p.start()

        self.db_path = self._tmpbase / "android_mvp_test.db"
        self.app = create_app(
            db_path=self.db_path,
            storage_backend="sqlite",
            android_settings_path=self._tmpbase / "android_watch.json",
            roi_config_path=self._tmpbase / "roi_profiles.json",
        )
        self.client = TestClient(self.app)

    def tearDown(self) -> None:
        for p in reversed(getattr(self, "_patchers", [])):
            p.stop()
        self._tmpdir.cleanup()

    def test_settings_get_put_roundtrip(self) -> None:
        r = self.client.get("/settings")
        self.assertEqual(r.status_code, 200)
        body = r.json()
        self.assertIn("watch_packages", body)
        self.assertIn("approval_mode", body)
        self.assertIn("mode_b_auto_send_enabled", body)

        payload = {
            "watch_packages": ["com.tinder", "com.bumble.app"],
            "approval_mode": "A",
            "mode_b_auto_send_enabled": False,
            "poll_interval_seconds": 4,
            "auto_fill_on_trigger": True,
            "dry_run": True,
        }
        r2 = self.client.put("/settings", json=payload)
        self.assertEqual(r2.status_code, 200)

        r3 = self.client.get("/settings")
        self.assertEqual(r3.status_code, 200)
        got = r3.json()
        self.assertEqual(got["watch_packages"], payload["watch_packages"])
        self.assertEqual(got["approval_mode"], "A")
        self.assertEqual(bool(got["mode_b_auto_send_enabled"]), False)
        self.assertEqual(got["poll_interval_seconds"], 4)

    def test_watch_trigger_to_draft_fill_history_feedback_flow(self) -> None:
        trigger_payload = {
            "package_name": "com.bumble.app",
            "profile_id": "jane_android",
            "notification_title": "Jane",
            "notification_text": "你周末有空吗",
            "debug_visible_messages": ["[对方] 你周末有空吗"],
            "debug_raw_text": "[对方] 你周末有空吗",
            "debug_latest_message": "你周末有空吗",
            "debug_latest_speaker": "other",
        }
        r = self.client.post("/watch/trigger", json=trigger_payload)
        self.assertEqual(r.status_code, 200)
        body = r.json()
        self.assertTrue(body.get("ok"))
        turn_id = int(body["turn_id"])
        self.assertTrue(isinstance(body.get("drafts"), list))
        self.assertEqual(len(body.get("drafts") or []), 3)
        self.assertEqual(len(body.get("suggestion_items") or []), 3)

        r2 = self.client.get("/drafts/current")
        self.assertEqual(r2.status_code, 200)
        current = r2.json()
        self.assertEqual(int(current["turn_id"]), turn_id)
        self.assertTrue(str(current["suggested_reply"]).strip())
        self.assertEqual(len(current.get("drafts") or []), 3)
        self.assertEqual(len(current.get("suggestion_items") or []), 3)
        self.assertTrue(all(str(x.get("reason") or "").strip() for x in current.get("suggestion_items") or []))
        self.assertIn("rag_used", current)
        self.assertIn("rag_hit_count", current)
        self.assertIn("rag_top_score", current)
        self.assertIn("rag_sources", current)

        r3 = self.client.post("/drafts/fill", json={"turn_id": turn_id})
        self.assertEqual(r3.status_code, 200)
        fill = r3.json()
        self.assertTrue(fill.get("filled"))

        r4 = self.client.get("/history?limit=20")
        self.assertEqual(r4.status_code, 200)
        items = r4.json().get("items", [])
        self.assertGreaterEqual(len(items), 1)

        r5 = self.client.post(f"/feedback/{turn_id}", json={"user_score": 2, "auto_score": 1, "note": "不错"})
        self.assertEqual(r5.status_code, 200)
        fb = r5.json()
        self.assertAlmostEqual(float(fb["effect_score"]), 1.6, places=2)

        r6 = self.client.get(f"/history/{turn_id}")
        self.assertEqual(r6.status_code, 200)
        detail = r6.json()
        self.assertEqual(int(detail["turn_id"]), turn_id)
        self.assertIn("feedback", detail)

    def test_draft_regenerate_creates_new_pending_turn(self) -> None:
        trigger_payload = {
            "package_name": "com.bumble.app",
            "profile_id": "regen_case",
            "debug_visible_messages": ["[对方] 你在吗"],
            "debug_raw_text": "[对方] 你在吗",
            "debug_latest_message": "你在吗",
            "debug_latest_speaker": "other",
        }
        r = self.client.post("/watch/trigger", json=trigger_payload)
        self.assertEqual(r.status_code, 200)
        first_turn_id = int(r.json()["turn_id"])

        r2 = self.client.post("/drafts/regenerate", json={"turn_id": first_turn_id, "profile_id": "regen_case"})
        self.assertEqual(r2.status_code, 200)
        second_turn_id = int(r2.json()["turn_id"])
        self.assertNotEqual(first_turn_id, second_turn_id)
        self.assertEqual(len(r2.json().get("drafts") or []), 3)
        self.assertEqual(len(r2.json().get("suggestion_items") or []), 3)

        r3 = self.client.get("/drafts/current")
        self.assertEqual(r3.status_code, 200)
        current = r3.json()
        self.assertEqual(int(current["turn_id"]), second_turn_id)

    def test_settings_reject_invalid_approval_mode(self) -> None:
        r = self.client.put("/settings", json={"approval_mode": "C"})
        self.assertEqual(r.status_code, 400)

    def test_llm_settings_support_resilience_and_fallback(self) -> None:
        payload = {
            "llm_enabled": True,
            "llm_provider": "xenodia",
            "llm_base_url": "https://www.xenodia.xyz/v1",
            "llm_model": "gpt-5.4",
            "llm_timeout": 25.0,
            "llm_insecure_skip_verify": False,
            "llm_system_prompt": None,
            "llm_global_prompt": "global",
            "llm_module_profile_prompt": "profile",
            "llm_module_reply_prompt": "reply",
            "llm_module_review_prompt": "review",
            "llm_max_retries": 2,
            "llm_retry_backoff_ms": 800,
            "llm_fallback_enabled": True,
            "llm_fallback_provider": "xenodia",
            "llm_fallback_base_url": "https://www.xenodia.xyz/v1",
            "llm_fallback_model": "gpt-5.3",
            "llm_fallback_timeout": 18.0,
            "llm_thinking_enabled": True,
        }
        r1 = self.client.put("/settings/llm", json=payload)
        self.assertEqual(r1.status_code, 200)

        r2 = self.client.get("/settings/llm")
        self.assertEqual(r2.status_code, 200)
        got = r2.json()
        self.assertEqual(int(got["llm_max_retries"]), 2)
        self.assertEqual(int(got["llm_retry_backoff_ms"]), 800)
        self.assertTrue(bool(got["llm_fallback_enabled"]))
        self.assertEqual(str(got["llm_fallback_model"]), "gpt-5.3")
        self.assertAlmostEqual(float(got["llm_fallback_timeout"]), 18.0, places=2)
        self.assertTrue(bool(got["llm_thinking_enabled"]))
        self.assertIn("llm_fallback_api_key_present", got)

    def test_watch_trigger_reports_fill_send_execution_status(self) -> None:
        # Force non-dry-run + invalid adb path to verify structured execution status.
        r0 = self.client.put(
            "/settings",
            json={
                "watch_packages": ["com.bumble.app"],
                "approval_mode": "B",
                "mode_b_auto_send_enabled": False,
                "auto_fill_on_trigger": True,
                "dry_run": False,
                "adb_path": "missing_adb_binary_for_test",
            },
        )
        self.assertEqual(r0.status_code, 200)

        r = self.client.post(
            "/watch/trigger",
            json={
                "package_name": "com.bumble.app",
                "profile_id": "status_case",
                "debug_visible_messages": ["[对方] 你好吗"],
                "debug_raw_text": "[对方] 你好吗",
                "debug_latest_message": "你好吗",
                "debug_latest_speaker": "other",
            },
        )
        self.assertEqual(r.status_code, 200)
        body = r.json()
        self.assertTrue(body.get("ok"))
        self.assertEqual(body.get("approval_mode"), "B")
        self.assertFalse(body.get("mode_b_auto_send_enabled"))
        # Foreground guard: if target app is not foreground, no fill attempt is performed.
        self.assertFalse(body.get("fill_attempted"))
        self.assertFalse(body.get("fill_success"))
        fill_error = str(body.get("fill_error") or "")
        self.assertTrue(
            fill_error in {"", "target_app_not_foreground"} or "No such file or directory" in fill_error
        )
        self.assertFalse(body.get("send_attempted"))
        self.assertFalse(body.get("send_success"))

    def test_mode_a_watch_trigger_keeps_pending_for_manual_approval(self) -> None:
        r0 = self.client.put(
            "/settings",
            json={
                "watch_packages": ["com.bumble.app"],
                "approval_mode": "A",
                "auto_fill_on_trigger": False,
                "dry_run": True,
            },
        )
        self.assertEqual(r0.status_code, 200)

        r1 = self.client.post(
            "/watch/trigger",
            json={
                "package_name": "com.bumble.app",
                "profile_id": "mode_a_pending_case",
                "debug_visible_messages": ["[对方] 你周末怎么安排"],
                "debug_raw_text": "[对方] 你周末怎么安排",
                "debug_latest_message": "你周末怎么安排",
                "debug_latest_speaker": "other",
            },
        )
        self.assertEqual(r1.status_code, 200)
        body = r1.json()
        self.assertTrue(body.get("ok"))
        self.assertTrue(int(body.get("turn_id") or 0) > 0)

        r2 = self.client.get("/approvals?profile_id=mode_a_pending_case&limit=20")
        self.assertEqual(r2.status_code, 200)
        pending_items = r2.json().get("items", [])
        self.assertTrue(len(pending_items) >= 1)
        self.assertEqual(str(pending_items[0].get("profile_id")), "mode_a_pending_case")

    def test_history_detail_feedback_fields_consistent(self) -> None:
        r1 = self.client.post(
            "/watch/trigger",
            json={
                "package_name": "com.bumble.app",
                "profile_id": "feedback_case",
                "debug_visible_messages": ["[对方] 最近忙吗"],
                "debug_raw_text": "[对方] 最近忙吗",
                "debug_latest_message": "最近忙吗",
                "debug_latest_speaker": "other",
            },
        )
        self.assertEqual(r1.status_code, 200)
        turn_id = int(r1.json()["turn_id"])

        r2 = self.client.post(
            f"/feedback/{turn_id}",
            json={"user_score": 2, "auto_score": 1, "note": "manual review"},
        )
        self.assertEqual(r2.status_code, 200)
        self.assertAlmostEqual(float(r2.json()["effect_score"]), 1.6, places=2)

        r3 = self.client.get(f"/history/{turn_id}")
        self.assertEqual(r3.status_code, 200)
        detail = r3.json()
        fb = detail.get("feedback", [])
        self.assertTrue(len(fb) >= 1)
        latest = fb[0]
        self.assertEqual(int(latest.get("user_score")), 2)
        self.assertEqual(int(latest.get("auto_score")), 1)
        self.assertAlmostEqual(float(latest.get("effect_score")), 1.6, places=2)

    def test_profile_list_and_detail_include_dossier_and_turns(self) -> None:
        r0 = self.client.post("/profiles/save", json={"profile_id": "alice_case", "display_name": "Alice"})
        self.assertEqual(r0.status_code, 200)

        r1 = self.client.post(
            "/watch/trigger",
            json={
                "package_name": "com.bumble.app",
                "profile_id": "alice_case",
                "debug_visible_messages": ["[对方] 你好呀"],
                "debug_raw_text": "[对方] 你好呀",
                "debug_latest_message": "你好呀",
                "debug_latest_speaker": "other",
            },
        )
        self.assertEqual(r1.status_code, 200)

        r2 = self.client.get("/profiles?limit=200&ready_only=false")
        self.assertEqual(r2.status_code, 200)
        profiles = r2.json().get("items", [])
        self.assertTrue(any(str(p.get("profile_id")) == "alice_case" for p in profiles))

        r3 = self.client.get("/profiles/alice_case/detail?limit=20")
        self.assertEqual(r3.status_code, 200)
        detail = r3.json()
        self.assertEqual(str(detail.get("profile_id")), "alice_case")
        dossier = detail.get("dossier")
        self.assertIsInstance(dossier, dict)
        self.assertTrue(str(dossier.get("analysis_text") or "").strip())
        icebreakers = dossier.get("icebreakers") or []
        self.assertGreaterEqual(len(icebreakers), 3)
        analysis_audit = dossier.get("analysis_audit") or {}
        icebreaker_audit = dossier.get("icebreaker_audit") or {}
        self.assertIn("generation_source", analysis_audit)
        self.assertIn("llm_used", analysis_audit)
        self.assertIn("thinking_used", analysis_audit)
        self.assertIn("rag_used", analysis_audit)
        self.assertIn("rag_hit_count", analysis_audit)
        self.assertIn("rag_top_score", analysis_audit)
        self.assertIn("rag_sources", analysis_audit)
        self.assertIn("generation_source", icebreaker_audit)
        self.assertIn("llm_used", icebreaker_audit)
        self.assertIn("thinking_used", icebreaker_audit)
        self.assertIn("rag_used", icebreaker_audit)
        self.assertIn("rag_hit_count", icebreaker_audit)
        self.assertIn("rag_top_score", icebreaker_audit)
        self.assertIn("rag_sources", icebreaker_audit)
        turns = detail.get("recent_turns", [])
        self.assertTrue(isinstance(turns, list) and len(turns) >= 1)

    def test_profile_upload_update_and_delete_flow(self) -> None:
        tiny_png = base64.b64decode(
            "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO6N8X8AAAAASUVORK5CYII="
        )
        r1 = self.client.post(
            "/profiles/dossier/upload",
            data={"profile_id": "mode_a_case", "display_name": "ModeA", "source_text": "喜欢旅行与摄影"},
            files={"images": ("p1.png", tiny_png, "image/png")},
        )
        if r1.status_code == 404:
            self.skipTest("python-multipart not installed; upload endpoint disabled")
        self.assertEqual(r1.status_code, 200)
        body1 = r1.json()
        self.assertTrue(bool(body1.get("saved")))
        self.assertEqual(str(body1.get("profile_id")), "mode_a_case")

        r2 = self.client.post(
            "/profiles/dossier/upload",
            data={"profile_id": "mode_a_case", "display_name": "ModeA2", "source_text": "补充：偏好轻松幽默"},
            files={"images": ("p2.png", tiny_png, "image/png")},
        )
        self.assertEqual(r2.status_code, 200)

        r3 = self.client.get("/profiles/mode_a_case/detail?limit=20")
        self.assertEqual(r3.status_code, 200)
        detail = r3.json()
        dossier = detail.get("dossier") or {}
        self.assertEqual(str(dossier.get("display_name")), "ModeA2")
        self.assertEqual(str(dossier.get("status")), "ready")
        self.assertTrue(str(dossier.get("analysis_text") or "").strip())
        self.assertTrue(len(dossier.get("icebreakers") or []) >= 1)

        r4 = self.client.delete("/profiles/mode_a_case")
        self.assertEqual(r4.status_code, 200)
        deleted = r4.json()
        self.assertTrue(bool(deleted.get("deleted")))

        r5 = self.client.get("/profiles/mode_a_case/detail?limit=20")
        self.assertEqual(r5.status_code, 200)
        detail_after = r5.json()
        self.assertIsNone(detail_after.get("dossier"))

    def test_mode_b_auto_send_keeps_pending_when_target_not_foreground(self) -> None:
        r0 = self.client.put(
            "/settings",
            json={
                "watch_packages": ["com.bumble.app"],
                "approval_mode": "B",
                "mode_b_auto_send_enabled": True,
                "auto_fill_on_trigger": True,
                "dry_run": False,
                # Use `true` in unit tests: foreground check will fail and block fill/send.
                "adb_path": "true",
                "use_adb_keyboard": True,
            },
        )
        self.assertEqual(r0.status_code, 200)

        # Create one pending turn first.
        r1 = self.client.post(
            "/watch/trigger",
            json={
                "package_name": "com.bumble.app",
                "profile_id": "modeb_case",
                "debug_visible_messages": ["[对方] 第一条"],
                "debug_raw_text": "[对方] 第一条",
                "debug_latest_message": "第一条",
                "debug_latest_speaker": "other",
            },
        )
        self.assertEqual(r1.status_code, 200)
        first = r1.json()
        self.assertTrue(first.get("ok"))
        first_turn_id = int(first["turn_id"])

        # Second trigger should not be blocked by previous pending queue.
        r2 = self.client.post(
            "/watch/trigger",
            json={
                "package_name": "com.bumble.app",
                "profile_id": "modeb_case",
                "debug_visible_messages": ["[对方] 第二条"],
                "debug_raw_text": "[对方] 第二条",
                "debug_latest_message": "第二条",
                "debug_latest_speaker": "other",
            },
        )
        self.assertEqual(r2.status_code, 200)
        second = r2.json()
        self.assertTrue(second.get("ok"))
        self.assertFalse(second.get("skipped", False))
        self.assertFalse(bool(second.get("fill_success")))
        self.assertFalse(bool(second.get("send_success")))
        self.assertEqual(str(second.get("fill_error") or ""), "target_app_not_foreground")
        second_turn_id = int(second["turn_id"])
        self.assertNotEqual(first_turn_id, second_turn_id)

        # Latest turn remains pending because auto-send was blocked by foreground guard.
        r3 = self.client.get(f"/history/{second_turn_id}")
        self.assertEqual(r3.status_code, 200)
        detail = r3.json()["turn"]
        self.assertEqual(str(detail.get("approval_status")), "pending")

    def test_notification_text_overrides_unknown_speaker_to_generate(self) -> None:
        r0 = self.client.put(
            "/settings",
            json={
                "watch_packages": ["com.bumble.app"],
                "approval_mode": "A",
                "mode_b_auto_send_enabled": False,
                "auto_fill_on_trigger": False,
                "dry_run": True,
            },
        )
        self.assertEqual(r0.status_code, 200)

        r = self.client.post(
            "/watch/trigger",
            json={
                "package_name": "com.bumble.app",
                "profile_id": "notif_case",
                "notification_text": "在吗",
                "debug_visible_messages": ["[系统] 提醒消息"],
                "debug_raw_text": "[系统] 提醒消息",
                "debug_latest_message": "提醒消息",
                "debug_latest_speaker": "system",
            },
        )
        self.assertEqual(r.status_code, 200)
        body = r.json()
        self.assertTrue(body.get("ok"))
        self.assertFalse(body.get("skipped", False))
        self.assertEqual(str(body.get("latest_speaker")), "other")
        self.assertEqual(str(body.get("latest_message")), "在吗")

    def test_switch_trigger_skips_when_latest_not_from_other(self) -> None:
        r0 = self.client.put(
            "/settings",
            json={
                "watch_packages": ["com.bumble.app"],
                "approval_mode": "B",
                "mode_b_auto_send_enabled": True,
                "auto_fill_on_trigger": True,
                "dry_run": False,
            },
        )
        self.assertEqual(r0.status_code, 200)

        r = self.client.post(
            "/watch/trigger",
            json={
                "package_name": "com.bumble.app",
                "profile_id": "switch_case",
                "switch_trigger": True,
                "debug_visible_messages": ["[我] 好的，晚点聊"],
                "debug_raw_text": "[我] 好的，晚点聊",
                "debug_latest_message": "好的，晚点聊",
                "debug_latest_speaker": "self",
            },
        )
        self.assertEqual(r.status_code, 200)
        body = r.json()
        self.assertTrue(body.get("ok"))
        self.assertTrue(body.get("skipped"))
        self.assertEqual(str(body.get("skip_reason")), "profile_switch_no_unread")


if __name__ == "__main__":
    unittest.main()
