"""RAG 检索器：对外提供 retrieve(query) → 拼装好的知识片段文本。"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from social_assistant.rag.indexer import KnowledgeIndex, OpenAIEmbedder


@dataclass
class RAGRetriever:
    """
    封装向量检索 + 结果格式化，供 server.py 替换 _load_knowledge_text 使用。

    用法::

        retriever = RAGRetriever.build(
            db_path=Path("data/rag.db"),
            api_key="sk-...",
        )
        context = retriever.retrieve("她说最近压力很大，不想聊")
    """

    index: KnowledgeIndex
    embedder: OpenAIEmbedder
    top_k: int = 5
    max_chars: int = 3000

    @classmethod
    def build(
        cls,
        db_path: Path,
        api_key: str,
        base_url: str | None = None,
        top_k: int = 5,
        max_chars: int = 3000,
    ) -> "RAGRetriever":
        index = KnowledgeIndex(db_path)
        embedder = OpenAIEmbedder(api_key=api_key, base_url=base_url)
        return cls(index=index, embedder=embedder, top_k=top_k, max_chars=max_chars)

    def retrieve(self, query: str, *, sources: list[str] | None = None) -> str:
        """
        根据 query 检索最相关的知识片段，返回可直接注入 System Prompt 的文本。
        若知识库为空或检索失败则返回空字符串。
        """
        if not query or not query.strip():
            return ""
        try:
            query_vec = self.embedder.embed(query.strip())
            results = self.index.search(query_vec, top_k=self.top_k, sources=sources)
        except Exception:
            return ""

        if not results:
            return ""

        lines: list[str] = ["[相关知识参考]"]
        total = 0
        for item in results:
            source = str(item.get("source", ""))
            text = str(item.get("text", ""))
            score = float(item.get("score", 0))
            if score < 0.30:          # 相关性过低则丢弃
                continue
            snippet = f"《{source}》: {text}"
            if total + len(snippet) > self.max_chars:
                snippet = snippet[: self.max_chars - total]
                lines.append(snippet)
                break
            lines.append(snippet)
            total += len(snippet)

        if len(lines) <= 1:
            return ""
        return "\n\n".join(lines)

    def is_ready(self) -> bool:
        """知识库中是否已有数据。"""
        try:
            stats = self.index.stats()
            return int(stats.get("total_chunks", 0)) > 0
        except Exception:
            return False
