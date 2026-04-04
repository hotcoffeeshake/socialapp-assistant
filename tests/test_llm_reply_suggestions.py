from __future__ import annotations

import unittest
from unittest import mock

from social_assistant.core.llm import LLMClient, LLMConfig


class LLMReplySuggestionsTest(unittest.TestCase):
    def test_generate_reply_suggestions_uses_english_when_latest_message_is_english(self) -> None:
        cfg = LLMConfig(
            enabled=True,
            model="fake-model",
            base_url="https://example.com/v1",
            api_key="fake-key",
        )
        client = LLMClient(cfg)
        captured: dict[str, object] = {}

        def _fake_post(payload: dict[str, object]) -> dict[str, object]:
            captured.update(payload)
            return {
                "choices": [
                    {
                        "message": {
                            "content": (
                                '{"suggestion_items":['
                                '{"reply":"Sounds fun, what part did you enjoy most?","reason":"keeps momentum"},'
                                '{"reply":"Nice, I am curious how you started with it.","reason":"detail follow-up"},'
                                '{"reply":"If we had to pick one shared activity, what would it be?","reason":"light invite"}'
                                "]}"
                            )
                        }
                    }
                ]
            }

        with mock.patch.object(LLMClient, "_post_chat_completions", side_effect=_fake_post):
            items = client.generate_reply_suggestions(
                strategy_name="reflective_probe",
                profile_id="p1",
                visible_messages=["[other] I like hiking on weekends"],
                latest_message="I like hiking on weekends",
                latest_speaker="other",
                profile_guide_text=None,
                profile_context_text=None,
                rag_context=None,
                conv_state=None,
            )
        self.assertEqual(len(items), 3)
        self.assertIn("Use English", str(captured))

    def test_generate_reply_suggestions_uses_chinese_when_latest_message_is_chinese(self) -> None:
        cfg = LLMConfig(
            enabled=True,
            model="fake-model",
            base_url="https://example.com/v1",
            api_key="fake-key",
        )
        client = LLMClient(cfg)
        captured: dict[str, object] = {}

        def _fake_post(payload: dict[str, object]) -> dict[str, object]:
            captured.update(payload)
            return {
                "choices": [
                    {
                        "message": {
                            "content": (
                                '{"suggestion_items":['
                                '{"reply":"听起来很有意思，你是怎么开始的？","reason":"顺着话题继续聊"},'
                                '{"reply":"你这点我挺好奇的，最喜欢哪一部分？","reason":"细节追问"},'
                                '{"reply":"要不我们各自分享一个最近的小确幸？","reason":"轻松推进"}'
                                "]}"
                            )
                        }
                    }
                ]
            }

        with mock.patch.object(LLMClient, "_post_chat_completions", side_effect=_fake_post):
            items = client.generate_reply_suggestions(
                strategy_name="reflective_probe",
                profile_id="p1",
                visible_messages=["[对方] 我周末喜欢爬山"],
                latest_message="我周末喜欢爬山",
                latest_speaker="other",
                profile_guide_text=None,
                profile_context_text=None,
                rag_context=None,
                conv_state=None,
            )
        self.assertEqual(len(items), 3)
        self.assertIn("Use Simplified Chinese", str(captured))


if __name__ == "__main__":
    unittest.main()
