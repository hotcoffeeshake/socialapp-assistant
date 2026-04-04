#!/usr/bin/env python3
"""
一次性构建 RAG 知识库索引脚本。

用法（在 social 项目根目录执行）：
    python3 build_rag_index.py

环境变量：
    LLM_API_KEY   — OpenAI API Key（必须）
    LLM_BASE_URL  — 可选，自定义 base_url（默认 https://api.openai.com/v1）
    RAG_BOOKS_DIR — 书籍 TXT 目录（默认 data/rag_books）
    RAG_DB_PATH   — 向量库输出路径（默认 data/rag.db）
"""
import os
import sys
import time
from pathlib import Path

# 确保 src 在 Python 路径中
sys.path.insert(0, str(Path(__file__).parent / "src"))

from social_assistant.rag.indexer import KnowledgeIndex, OpenAIEmbedder

API_KEY = os.environ.get("LLM_API_KEY", "")
BASE_URL = os.environ.get("LLM_BASE_URL", "https://api.openai.com/v1") or None
BOOKS_DIR = Path(os.environ.get("RAG_BOOKS_DIR", "data/rag_books"))
DB_PATH = Path(os.environ.get("RAG_DB_PATH", "data/rag.db"))


def main() -> None:
    if not API_KEY:
        print("❌ 请设置环境变量 LLM_API_KEY")
        sys.exit(1)

    if not BOOKS_DIR.exists() or not any(BOOKS_DIR.glob("*.txt")):
        print(f"❌ 书籍目录不存在或没有 .txt 文件: {BOOKS_DIR}")
        print("   请先将书籍 TXT 文件放入该目录，再运行此脚本。")
        sys.exit(1)

    txt_files = sorted(BOOKS_DIR.glob("*.txt"))
    print(f"📚 发现 {len(txt_files)} 本书籍，开始构建向量索引...")
    print(f"   数据库: {DB_PATH}")
    print(f"   Embedding 模型: text-embedding-3-small")
    print()

    embedder = OpenAIEmbedder(api_key=API_KEY, base_url=BASE_URL)
    index = KnowledgeIndex(DB_PATH)

    total_added = 0
    for i, fp in enumerate(txt_files, 1):
        t0 = time.time()
        try:
            added = index.index_file(fp, source_name=fp.stem, embedder=embedder)
            elapsed = time.time() - t0
            total_added += added
            print(f"  [{i:3d}/{len(txt_files)}] {fp.stem[:40]:<40} +{added} chunks  ({elapsed:.1f}s)")
        except Exception as exc:
            print(f"  [{i:3d}/{len(txt_files)}] ⚠️  {fp.stem[:40]:<40} 失败: {exc}")

    stats = index.stats()
    print()
    print(f"✅ 索引构建完成！")
    print(f"   总 chunks: {stats['total_chunks']}")
    print(f"   本次新增: {total_added}")
    print(f"   数据库大小: {DB_PATH.stat().st_size / 1024 / 1024:.1f} MB")


if __name__ == "__main__":
    main()
