"""RAG 知识库构建器：将 TXT/PDF 文本切片并向量化存入 SQLite。"""
from __future__ import annotations

import hashlib
import json
import re
import sqlite3
import struct
from pathlib import Path
from typing import Iterator


# ---------------------------------------------------------------------------
# 文本切片
# ---------------------------------------------------------------------------

def _split_text(text: str, chunk_size: int = 600, overlap: int = 100) -> list[str]:
    """按段落优先、字数兜底的方式切片。"""
    # 先按双换行分段
    paragraphs = [p.strip() for p in re.split(r"\n{2,}", text) if p.strip()]
    chunks: list[str] = []
    buf = ""
    for para in paragraphs:
        if len(buf) + len(para) + 1 <= chunk_size:
            buf = (buf + "\n" + para).strip() if buf else para
        else:
            if buf:
                chunks.append(buf)
            # 段落本身超长则强制切
            if len(para) > chunk_size:
                for i in range(0, len(para), chunk_size - overlap):
                    piece = para[i : i + chunk_size]
                    if piece.strip():
                        chunks.append(piece.strip())
                buf = ""
            else:
                buf = para
    if buf:
        chunks.append(buf)
    return [c for c in chunks if len(c) >= 20]


# ---------------------------------------------------------------------------
# 向量序列化（float32 little-endian blob）
# ---------------------------------------------------------------------------

def _vec_to_blob(vec: list[float]) -> bytes:
    return struct.pack(f"{len(vec)}f", *vec)


def _blob_to_vec(blob: bytes) -> list[float]:
    n = len(blob) // 4
    return list(struct.unpack(f"{n}f", blob))


def _cosine_similarity(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    na = sum(x * x for x in a) ** 0.5
    nb = sum(x * x for x in b) ** 0.5
    if na == 0 or nb == 0:
        return 0.0
    return dot / (na * nb)


def _tokenize_for_lexical(text: str) -> set[str]:
    s = (text or "").strip().lower()
    if not s:
        return set()
    tokens: set[str] = set()
    for word in re.findall(r"[a-z0-9_]+", s):
        if len(word) >= 2:
            tokens.add(word)
    for seg in re.findall(r"[\u4e00-\u9fff]+", s):
        n = len(seg)
        if n == 1:
            tokens.add(seg)
            continue
        if n <= 6:
            tokens.add(seg)
        for i in range(n - 1):
            tokens.add(seg[i : i + 2])
    return tokens


def _lexical_similarity(query: str, doc: str) -> float:
    q = (query or "").strip().lower()
    d = (doc or "").strip().lower()
    if not q or not d:
        return 0.0
    q_tokens = _tokenize_for_lexical(q)
    d_tokens = _tokenize_for_lexical(d)
    if not q_tokens or not d_tokens:
        return 1.0 if q in d else 0.0
    overlap = len(q_tokens & d_tokens)
    if overlap <= 0 and q not in d:
        return 0.0
    coverage = overlap / max(1, len(q_tokens))
    phrase_bonus = 0.15 if q in d else 0.0
    score = min(1.0, (coverage * 0.85) + phrase_bonus)
    return score


# ---------------------------------------------------------------------------
# SQLite 向量库
# ---------------------------------------------------------------------------

_SCHEMA = """
CREATE TABLE IF NOT EXISTS rag_chunks (
    id       INTEGER PRIMARY KEY AUTOINCREMENT,
    source   TEXT    NOT NULL,
    chunk_id TEXT    NOT NULL UNIQUE,
    text     TEXT    NOT NULL,
    vector   BLOB    NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_rag_source ON rag_chunks(source);
"""


class KnowledgeIndex:
    """基于 SQLite 的轻量向量知识库。"""

    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        db_path.parent.mkdir(parents=True, exist_ok=True)
        with self._conn() as conn:
            conn.executescript(_SCHEMA)

    def _conn(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    # ------------------------------------------------------------------
    # 写入
    # ------------------------------------------------------------------

    def index_file(
        self,
        file_path: Path,
        source_name: str | None = None,
        *,
        embedder: "EmbedderProtocol",
        chunk_size: int = 600,
        overlap: int = 100,
        force: bool = False,
    ) -> int:
        """对单个文件切片并写入向量库，返回新增 chunk 数。"""
        text = file_path.read_text(encoding="utf-8", errors="ignore")
        source = source_name or file_path.stem
        chunks = _split_text(text, chunk_size=chunk_size, overlap=overlap)
        added = 0
        for i, chunk in enumerate(chunks):
            chunk_id = hashlib.md5(f"{source}::{i}::{chunk[:80]}".encode()).hexdigest()
            if not force:
                with self._conn() as conn:
                    row = conn.execute(
                        "SELECT 1 FROM rag_chunks WHERE chunk_id=? LIMIT 1", (chunk_id,)
                    ).fetchone()
                    if row:
                        continue
            vec = embedder.embed(chunk)
            with self._conn() as conn:
                conn.execute(
                    """
                    INSERT OR REPLACE INTO rag_chunks(source, chunk_id, text, vector)
                    VALUES (?, ?, ?, ?)
                    """,
                    (source, chunk_id, chunk, _vec_to_blob(vec)),
                )
                conn.commit()
            added += 1
        return added

    def index_directory(
        self,
        directory: Path,
        *,
        embedder: "EmbedderProtocol",
        extensions: tuple[str, ...] = (".txt",),
        chunk_size: int = 600,
        overlap: int = 100,
        force: bool = False,
    ) -> dict[str, int]:
        """批量索引目录下所有文件，返回 {filename: added_count}。"""
        results: dict[str, int] = {}
        for ext in extensions:
            for fp in sorted(directory.glob(f"*{ext}")):
                n = self.index_file(
                    fp,
                    source_name=fp.stem,
                    embedder=embedder,
                    chunk_size=chunk_size,
                    overlap=overlap,
                    force=force,
                )
                results[fp.name] = n
        return results

    # ------------------------------------------------------------------
    # 检索
    # ------------------------------------------------------------------

    def search(
        self,
        query_vec: list[float],
        *,
        top_k: int = 5,
        sources: list[str] | None = None,
    ) -> list[dict[str, object]]:
        """余弦相似度检索，返回 top_k 个最相关 chunk。"""
        with self._conn() as conn:
            if sources:
                placeholders = ",".join("?" * len(sources))
                rows = conn.execute(
                    f"SELECT source, chunk_id, text, vector FROM rag_chunks WHERE source IN ({placeholders})",
                    sources,
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT source, chunk_id, text, vector FROM rag_chunks"
                ).fetchall()

        scored: list[tuple[float, dict[str, object]]] = []
        for row in rows:
            vec = _blob_to_vec(bytes(row["vector"]))
            score = _cosine_similarity(query_vec, vec)
            scored.append((score, {"source": row["source"], "text": row["text"], "score": round(score, 4)}))

        scored.sort(key=lambda x: x[0], reverse=True)
        return [item for _, item in scored[:top_k]]

    def search_by_text(
        self,
        query_text: str,
        *,
        top_k: int = 5,
        sources: list[str] | None = None,
    ) -> list[dict[str, object]]:
        """词法检索兜底：无需 embedding，适用于向量服务不可用场景。"""
        text = (query_text or "").strip()
        if not text:
            return []
        with self._conn() as conn:
            if sources:
                placeholders = ",".join("?" * len(sources))
                rows = conn.execute(
                    f"SELECT source, chunk_id, text FROM rag_chunks WHERE source IN ({placeholders})",
                    sources,
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT source, chunk_id, text FROM rag_chunks"
                ).fetchall()
        scored: list[tuple[float, dict[str, object]]] = []
        for row in rows:
            doc = str(row["text"] or "")
            score = _lexical_similarity(text, doc)
            if score <= 0:
                continue
            scored.append(
                (
                    score,
                    {
                        "source": row["source"],
                        "text": doc,
                        "score": round(score, 4),
                        "mode": "lexical",
                    },
                )
            )
        scored.sort(key=lambda x: x[0], reverse=True)
        return [item for _, item in scored[:top_k]]

    def stats(self) -> dict[str, object]:
        with self._conn() as conn:
            total = conn.execute("SELECT COUNT(*) AS n FROM rag_chunks").fetchone()["n"]
            sources = conn.execute(
                "SELECT source, COUNT(*) AS n FROM rag_chunks GROUP BY source ORDER BY n DESC"
            ).fetchall()
        return {
            "total_chunks": total,
            "sources": [{"source": r["source"], "chunks": r["n"]} for r in sources],
        }

    def list_sources(self) -> list[str]:
        with self._conn() as conn:
            rows = conn.execute("SELECT DISTINCT source FROM rag_chunks ORDER BY source").fetchall()
        return [r["source"] for r in rows]


# ---------------------------------------------------------------------------
# Embedder 协议（便于 mock 和替换）
# ---------------------------------------------------------------------------

class EmbedderProtocol:
    def embed(self, text: str) -> list[float]: ...
    def embed_batch(self, texts: list[str]) -> list[list[float]]: ...


class OpenAIEmbedder:
    """使用 OpenAI text-embedding-3-small 的 Embedder。"""

    MODEL = "text-embedding-3-small"
    DIM = 1536

    def __init__(self, api_key: str, base_url: str | None = None) -> None:
        try:
            import openai  # type: ignore
        except ImportError as exc:
            raise RuntimeError("openai package not installed; run: pip install openai") from exc
        self._client = openai.OpenAI(
            api_key=api_key,
            base_url=base_url or "https://api.openai.com/v1",
        )

    def embed(self, text: str) -> list[float]:
        text = text.replace("\n", " ").strip()
        resp = self._client.embeddings.create(model=self.MODEL, input=[text])
        return resp.data[0].embedding

    def embed_batch(self, texts: list[str]) -> list[list[float]]:
        cleaned = [t.replace("\n", " ").strip() for t in texts]
        resp = self._client.embeddings.create(model=self.MODEL, input=cleaned)
        return [item.embedding for item in sorted(resp.data, key=lambda x: x.index)]
