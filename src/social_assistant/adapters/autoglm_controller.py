from __future__ import annotations

from dataclasses import dataclass
import re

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

    @staticmethod
    def _normalize_contact_id(contact_name: str | None) -> str | None:
        value = str(contact_name or "").strip()
        if not value:
            return None
        normalized = re.sub(r"\s+", "_", value)
        normalized = normalized[:120].strip("_")
        return normalized or None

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

        # Filter out Soul app "灵感回复" AI suggestion UI chrome.
        # These appear as [系统] messages but are not real chat messages.
        _soul_ui_phrases = ("为您推荐灵感回复", "灵感回复", "为您推荐")

        def _is_soul_ui_line(line: str) -> bool:
            # Drop lines from the [系统] speaker entirely.
            if re.match(r"^\[系统\]\s*[::：]", line):
                return True
            # Also drop lines containing Soul AI suggestion keywords even without prefix.
            if any(phrase in line for phrase in _soul_ui_phrases):
                return True
            return False

        lines = [line.strip() for line in raw_text.splitlines() if line.strip() and not _is_soul_ui_line(line.strip())]
        raw_text = "\n".join(lines)

        contact_name_detected: str | None = None
        latest_text: str | None = None
        latest_speaker: str | None = None
        try:
            meta = self.client.analyze_chat_meta(
                image_bytes=image_bytes,
                language_hint=language_hint,
            )
            contact_name_detected = str(meta.get("contact_name") or "").strip() or None
            latest_text = str(meta.get("latest_text") or "").strip() or None
            latest_speaker = str(meta.get("speaker") or "unknown").strip().lower() or None
        except Exception:
            latest = self.client.analyze_latest_chat_message(
                image_bytes=image_bytes,
                language_hint=language_hint,
            )
            latest_text = str(latest.get("latest_text") or "").strip() or None
            latest_speaker = str(latest.get("speaker") or "unknown").strip().lower() or None

        effective_name = contact_name
        if contact_name_detected and (not contact_name or str(contact_name).strip().lower() in {"android_unknown", "unknown"}):
            effective_name = contact_name_detected
        effective_id = contact_id
        if (not effective_id or str(effective_id).strip().lower() in {"android_unknown", "unknown"}) and contact_name_detected:
            effective_id = self._normalize_contact_id(contact_name_detected) or contact_name_detected

        return UIState(
            platform="android_autoglm",
            contact_id=effective_id,
            contact_name=effective_name,
            visible_messages=lines,
            raw_text=raw_text,
            latest_message=latest_text,
            latest_speaker=latest_speaker,
        )
