from __future__ import annotations

import sys
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from social_assistant.core.llm import LLMClient, LLMConfig


class LLMParserTest(unittest.TestCase):
    def test_parse_chat_meta_json(self) -> None:
        client = LLMClient(config=LLMConfig(enabled=False))
        payload = '{"contact_name":"小美","latest_text":"在吗","speaker":"other","confidence":0.8}'
        meta = client._parse_chat_meta_json(payload)  # noqa: SLF001
        self.assertEqual(meta["contact_name"], "小美")
        self.assertEqual(meta["latest_text"], "在吗")
        self.assertEqual(meta["speaker"], "other")
        self.assertEqual(meta["confidence"], 0.8)


if __name__ == "__main__":
    unittest.main()

