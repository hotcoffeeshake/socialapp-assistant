#!/usr/bin/env python3
"""social 项目新功能测试脚本 v2"""
import sys, json, os
sys.path.insert(0, "src")

PASS = "[PASS]"
FAIL = "[FAIL]"
SKIP = "[SKIP]"

results = []

def check(name, ok, detail=""):
    mark = PASS if ok else (SKIP if ok is None else FAIL)
    results.append((name, ok, detail))
    print(f"  {mark} {name}" + (f": {detail}" if detail else ""))

print("=" * 60)
print("social 项目功能测试 v2")
print("=" * 60)

# ─────────────────────────────────────────────
# 1. RAG 知识库
# ─────────────────────────────────────────────
print("\n[1] RAG 知识库检索")
try:
    from pathlib import Path
    from social_assistant.rag.indexer import KnowledgeIndex

    db_path = Path("data/rag.db")
    exists = db_path.exists()
    size_kb = db_path.stat().st_size // 1024 if exists else 0
    check("rag.db 文件存在", exists, f"{size_kb}KB")

    if exists:
        try:
            idx = KnowledgeIndex(db_path)
            stats = idx.stats()
            total = int(stats.get("total_chunks", 0))
            sources = stats.get("sources", [])
            check("知识库 chunk 数量", total > 0, f"{total} chunks, {len(sources)} 本书")
        except Exception as e:
            check("知识库 chunk 数量", False, str(e))
    else:
        check("知识库 chunk 数量", None, "rag.db 不存在，跳过")

except Exception as e:
    check("RAG 模块加载", False, str(e))

# ─────────────────────────────────────────────
# 2. 对话状态机
# ─────────────────────────────────────────────
print("\n[2] 对话状态机")
try:
    from social_assistant.core.conversation_state import ConversationStateMachine, ConvState

    sm = ConversationStateMachine()
    check("状态机初始化", True)

    # 测试 infer：少量轮次 → OPEN
    state = sm.infer(
        turns=[],
        visible_messages=["你好", "最近怎么样"],
        approval_rate=0.5,
        consecutive_rejects=0,
    )
    check("少量轮次 → OPEN 状态", state == ConvState.OPEN, f"state={state.value}")

    # 测试 infer：连续拒绝 → STALL
    state2 = sm.infer(
        turns=[{"id": i, "ai_draft": "x", "role": "assistant"} for i in range(10)],
        visible_messages=["嗯", "哦"],
        approval_rate=0.2,
        consecutive_rejects=4,
    )
    check("连续拒绝 → STALL 状态", state2 == ConvState.STALL, f"state={state2.value}")

    # 测试 state_to_hint
    hint = sm.state_to_hint(ConvState.ADVANCE)
    check("state_to_hint 返回提示文字", bool(hint), hint[:30] + "...")

except Exception as e:
    check("对话状态机", False, str(e))

# ─────────────────────────────────────────────
# 3. 动态策略路由
# ─────────────────────────────────────────────
print("\n[3] 动态策略路由")
try:
    from social_assistant.core.strategy import StrategyRouter, StrategyEngine

    router = StrategyRouter()
    check("StrategyRouter 初始化", True)

    # 测试开场策略
    strategy = router.choose(
        profile_id="test_profile",
        conv_state="open",
        approval_rate=None,
        consecutive_rejects=0,
    )
    check("开场策略选择", bool(strategy), f"策略={strategy}")

    # 测试停滞+低通过率降级
    strategy_stall = router.choose(
        profile_id="test_profile",
        conv_state="stall",
        approval_rate=0.2,
        consecutive_rejects=4,
    )
    check("停滞+低通过率策略", bool(strategy_stall), f"策略={strategy_stall}")

    # 测试 StrategyEngine 新参数
    engine = StrategyEngine(
        router=router,
        dossier_lookup=lambda pid: {"personality_tags": ["活泼"], "interest_tags": ["旅行"]},
        approval_stats_lookup=lambda pid: {"approved": 5, "rejected": 2, "consecutive_rejects": 0},
        rag_api_key="test_key",
    )
    check("StrategyEngine 新参数注入", True)

except Exception as e:
    check("策略路由", False, str(e))

# ─────────────────────────────────────────────
# 4. 结构化 Profile 画像存储
# ─────────────────────────────────────────────
print("\n[4] 结构化 Profile 画像存储")
try:
    from social_assistant.storage.sqlite_store import SQLiteSessionStore
    from pathlib import Path

    test_db = Path("data/test_features_v2.db")
    store = SQLiteSessionStore(db_path=test_db)

    store.upsert_profile_dossier(
        contact_key="test_user",
        display_name="测试用户",
        source_text="活泼开朗，喜欢旅行",
        analysis_text="外向型人格",
        personality_tags=["活泼", "外向"],
        interest_tags=["旅行", "美食"],
        suggested_strategy="playful_light",
    )
    check("结构化画像写入", True)

    dossier = store.get_profile_dossier(contact_key="test_user")
    has_fields = (
        dossier is not None and
        dossier.get("personality_tags") == ["活泼", "外向"] and
        dossier.get("suggested_strategy") == "playful_light"
    )
    check("结构化画像读取", has_fields,
          f"personality_tags={dossier.get('personality_tags') if dossier else None}")

    test_db.unlink(missing_ok=True)

except Exception as e:
    check("结构化画像存储", False, str(e))

# ─────────────────────────────────────────────
# 5. Feedback API 端点
# ─────────────────────────────────────────────
print("\n[5] Feedback API 端点")
try:
    import urllib.request, urllib.error

    # 获取 pending approvals
    req = urllib.request.Request("http://127.0.0.1:8010/approvals?limit=5")
    with urllib.request.urlopen(req, timeout=5) as resp:
        data = json.loads(resp.read())
    items = data.get("items", [])
    check("获取 pending approvals", True, f"共 {len(items)} 条")

    if items:
        turn_id = items[0]["turn_id"]
        profile_id = items[0]["profile_id"]
        payload = json.dumps({"profile_id": profile_id, "rating": 4}).encode()
        req2 = urllib.request.Request(
            f"http://127.0.0.1:8010/approvals/{turn_id}/feedback",
            data=payload,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req2, timeout=5) as resp2:
                result = json.loads(resp2.read())
            check("Feedback API 写入", result.get("ok") is True,
                  f"turn_id={turn_id}, rating=4, profile={profile_id}")
        except urllib.error.HTTPError as e:
            body = e.read().decode()
            check("Feedback API 写入", False, f"HTTP {e.code}: {body[:300]}")
    else:
        check("Feedback API 写入", None, "无 pending approval，跳过")

except Exception as e:
    check("Feedback API", False, str(e))

# ─────────────────────────────────────────────
# 6. server.py 模块导入检查
# ─────────────────────────────────────────────
print("\n[6] server.py 模块导入检查")
try:
    import importlib
    mod = importlib.import_module("social_assistant.api.server")
    check("server.py 导入成功", True)
except Exception as e:
    check("server.py 导入", False, str(e))

# ─────────────────────────────────────────────
# 7. DuckDB mark_feedback 方法检查
# ─────────────────────────────────────────────
print("\n[7] DuckDB mark_feedback 方法")
try:
    from social_assistant.storage.duckdb_store import DuckDBSessionStore
    import inspect
    has_method = hasattr(DuckDBSessionStore, "mark_feedback")
    check("DuckDBSessionStore.mark_feedback 存在", has_method)
    if has_method:
        sig = inspect.signature(DuckDBSessionStore.mark_feedback)
        has_rating = "rating" in sig.parameters
        check("mark_feedback 支持 rating 参数", has_rating, str(sig))
except Exception as e:
    check("DuckDB mark_feedback", False, str(e))

# ─────────────────────────────────────────────
# 汇总
# ─────────────────────────────────────────────
print("\n" + "=" * 60)
print("测试汇总")
print("=" * 60)
passed = sum(1 for _, ok, _ in results if ok is True)
failed = sum(1 for _, ok, _ in results if ok is False)
skipped = sum(1 for _, ok, _ in results if ok is None)
print(f"通过: {passed}  失败: {failed}  跳过: {skipped}  共: {len(results)}")
if failed:
    print("\n失败项目:")
    for name, ok, detail in results:
        if ok is False:
            print(f"  {FAIL} {name}: {detail}")
print()
