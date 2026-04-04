from __future__ import annotations

from dataclasses import dataclass

from social_assistant.adapters.base import UIState
from social_assistant.core.llm import LLMClient


@dataclass(slots=True)
class AutoGLMController:
    """Vision wrapper for Android chat understanding.

    MVP keeps this intentionally small:
    - OCR chat text from screenshot
    - infer latest message + speaker
    """

    client: LLMClient

    def parse_screenshot(
        self,
        *,
        image_bytes: bytes,
        language_hint: str = "zh",
        contact_id: str | None = None,
        contact_name: str | None = None,
    ) -> UIState:
        if not self.client.is_ready():
            raise RuntimeError("vision client is not configured")

        raw_text = self.client.extract_text_from_image(
            image_bytes=image_bytes,
            language_hint=language_hint,
        )
        lines = [line.strip() for line in raw_text.splitlines() if line.strip()]

        latest = self.client.analyze_latest_chat_message(
            image_bytes=image_bytes,
            language_hint=language_hint,
        )
        latest_text = str(latest.get("latest_text") or "").strip() or None
        latest_speaker = str(latest.get("speaker") or "unknown").strip().lower() or None

        return UIState(
            platform="android_autoglm",
            contact_id=contact_id,
            contact_name=contact_name,
            visible_messages=lines,
            raw_text=raw_text,
            latest_message=latest_text,
            latest_speaker=latest_speaker,
        )
