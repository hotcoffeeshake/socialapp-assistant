from __future__ import annotations

import sys
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from social_assistant.adapters.autoglm_controller import AutoGLMController


class _FakeClient:
    def is_ready(self) -> bool:
        return True

    def extract_text_from_image(self, *, image_bytes: bytes, language_hint: str = "zh") -> str:
        _ = image_bytes, language_hint
        return "[对方]: 你好\n[我]: 在的"

    def analyze_chat_meta(self, *, image_bytes: bytes, language_hint: str = "zh") -> dict[str, object]:
        _ = image_bytes, language_hint
        return {
            "contact_name": "Jane Doe",
            "latest_text": "你好",
            "speaker": "other",
            "confidence": 0.92,
        }


class AutoGLMControllerTest(unittest.TestCase):
    def test_parse_screenshot_overrides_unknown_profile_with_detected_contact(self) -> None:
        controller = AutoGLMController(client=_FakeClient())  # type: ignore[arg-type]
        state = controller.parse_screenshot(
            image_bytes=b"fake",
            language_hint="zh",
            contact_id="android_unknown",
            contact_name="android_unknown",
        )
        self.assertEqual(state.contact_name, "Jane Doe")
        self.assertEqual(state.contact_id, "Jane_Doe")
        self.assertEqual(state.latest_message, "你好")
        self.assertEqual(state.latest_speaker, "other")


if __name__ == "__main__":
    unittest.main()

