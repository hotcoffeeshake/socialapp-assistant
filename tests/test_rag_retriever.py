from __future__ import annotations

import sys
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from social_assistant.rag.retriever import RAGRetriever


class _FailEmbedder:
    def embed(self, text: str) -> list[float]:
        raise RuntimeError("embed forbidden")


class _OkEmbedder:
    def __init__(self, vec: list[float]) -> None:
        self.vec = vec

    def embed(self, text: str) -> list[float]:
        _ = text
        return self.vec


class _FakeIndex:
    def __init__(
        self,
        *,
        vector_results: list[dict[str, object]] | None = None,
        lexical_results: list[dict[str, object]] | None = None,
    ) -> None:
        self.vector_results = vector_results or []
        self.lexical_results = lexical_results or []

    def search(
        self,
        query_vec: list[float],
        *,
        top_k: int = 5,
        sources: list[str] | None = None,
    ) -> list[dict[str, object]]:
        _ = (query_vec, top_k, sources)
        return list(self.vector_results)

    def search_by_text(
        self,
        query_text: str,
        *,
        top_k: int = 5,
        sources: list[str] | None = None,
    ) -> list[dict[str, object]]:
        _ = (query_text, top_k, sources)
        return list(self.lexical_results)


class RAGRetrieverFallbackTest(unittest.TestCase):
    def test_embedding_failure_falls_back_to_lexical(self) -> None:
        idx = _FakeIndex(
            lexical_results=[
                {"source": "A", "text": "压力大先共情，再给空间。", "score": 0.42, "mode": "lexical"}
            ]
        )
        retriever = RAGRetriever(index=idx, embedder=_FailEmbedder(), top_k=3, max_chars=500)
        meta = retriever.retrieve_with_meta("最近压力很大，不太想说话")
        self.assertEqual(int(meta["hit_count"]), 1)
        self.assertGreater(float(meta["top_score"]), 0.1)
        self.assertIn("A", list(meta["sources"]))
        self.assertIn("相关知识参考", str(meta["context"]))

    def test_vector_low_score_then_lexical_fallback(self) -> None:
        idx = _FakeIndex(
            vector_results=[
                {"source": "V", "text": "向量命中但分数低", "score": 0.11}
            ],
            lexical_results=[
                {"source": "L", "text": "共情+停顿是更稳的回应", "score": 0.3, "mode": "lexical"}
            ],
        )
        retriever = RAGRetriever(index=idx, embedder=_OkEmbedder([0.1, 0.2]), top_k=3, max_chars=500)
        meta = retriever.retrieve_with_meta("压力很大怎么回")
        self.assertEqual(int(meta["hit_count"]), 1)
        self.assertIn("L", list(meta["sources"]))
        self.assertNotIn("V", list(meta["sources"]))


if __name__ == "__main__":
    unittest.main()

