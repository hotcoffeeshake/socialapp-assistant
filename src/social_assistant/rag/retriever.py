"""RAG 检索器：对外提供 retrieve(query) → 拼装好的知识片段文本。"""
from __future__ import annotations

from dataclasses import dataclass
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

    def retrieve_with_meta(self, query: str, *, sources: list[str] | None = None) -> dict[str, object]:
        """
        根据 query 检索最相关的知识片段，返回可直接注入 System Prompt 的文本。
        若知识库为空或检索失败则返回空字符串。
        """
        if not query or not query.strip():
            return {"context": "", "hit_count": 0, "top_score": 0.0, "sources": []}
        query_text = query.strip()
        results: list[dict[str, object]] = []
        used_lexical_fallback = False
        try:
            query_vec = self.embedder.embed(query_text)
            results = self.index.search(query_vec, top_k=self.top_k, sources=sources)
        except Exception:
            used_lexical_fallback = True
            results = self.index.search_by_text(query_text, top_k=self.top_k, sources=sources)

        if not results:
            used_lexical_fallback = True
            results = self.index.search_by_text(query_text, top_k=self.top_k, sources=sources)
        if not results:
            return {"context": "", "hit_count": 0, "top_score": 0.0, "sources": []}

        lines: list[str] = ["[相关知识参考]"]
        total = 0
        hit_count = 0
        top_score = 0.0
        hit_sources: list[str] = []
        for item in results:
            source = str(item.get("source", ""))
            text = str(item.get("text", ""))
            score = float(item.get("score", 0))
            mode = str(item.get("mode") or ("lexical" if used_lexical_fallback else "vector"))
            score_floor = 0.30 if mode == "vector" else 0.08
            if score < score_floor:          # 相关性过低则丢弃
                continue
            hit_count += 1
            if score > top_score:
                top_score = score
            if source and source not in hit_sources:
                hit_sources.append(source)
            snippet = f"《{source}》: {text}"
            if total + len(snippet) > self.max_chars:
                snippet = snippet[: self.max_chars - total]
                lines.append(snippet)
                break
            lines.append(snippet)
            total += len(snippet)

        # 向量结果存在但全被阈值过滤时，再走一次词法兜底。
        if hit_count <= 0 and not used_lexical_fallback:
            fallback_results = self.index.search_by_text(query_text, top_k=self.top_k, sources=sources)
            if fallback_results:
                lines = ["[相关知识参考]"]
                total = 0
                hit_count = 0
                top_score = 0.0
                hit_sources = []
                for item in fallback_results:
                    source = str(item.get("source", ""))
                    text = str(item.get("text", ""))
                    score = float(item.get("score", 0))
                    if score < 0.08:
                        continue
                    hit_count += 1
                    if score > top_score:
                        top_score = score
                    if source and source not in hit_sources:
                        hit_sources.append(source)
                    snippet = f"《{source}》: {text}"
                    if total + len(snippet) > self.max_chars:
                        snippet = snippet[: self.max_chars - total]
                        lines.append(snippet)
                        break
                    lines.append(snippet)
                    total += len(snippet)

        if len(lines) <= 1:
            return {"context": "", "hit_count": 0, "top_score": 0.0, "sources": []}
        return {
            "context": "\n\n".join(lines),
            "hit_count": int(hit_count),
            "top_score": float(round(top_score, 4)),
            "sources": hit_sources,
        }

    def retrieve(self, query: str, *, sources: list[str] | None = None) -> str:
        result = self.retrieve_with_meta(query, sources=sources)
        return str(result.get("context") or "")

    def is_ready(self) -> bool:
        """知识库中是否已有数据。"""
        try:
            stats = self.index.stats()
            return int(stats.get("total_chunks", 0)) > 0
        except Exception:
            return False
