"""创建测试用的 ready 状态 profile"""
import sys, os
sys.path.insert(0, "src")
os.chdir(os.path.dirname(os.path.abspath(__file__)))

from social_assistant.storage.duckdb_store import DuckDBSessionStore

from pathlib import Path
# 修复：统一使用 social_assistant.duckdb（正式数据库）
store = DuckDBSessionStore(Path("data/social_assistant.duckdb"))
store.upsert_profile_dossier(
    contact_key="小雨_测试",
    display_name="小雨",
    source_text="25岁，喜欢爬山、旅行，性格活泼开朗",
    analysis_text="活泼外向，对户外运动感兴趣，喜欢分享生活，沟通风格轻松幽默",
    opener_text="你好！看到你喜欢爬山，我也超喜欢的，最近去了哪里？",
    opener_reason="共同话题切入，自然引发互动",
    status="ready",
    personality_tags=["活泼", "外向", "爱分享"],
    interest_tags=["爬山", "旅行", "户外"],
    comm_style="轻松幽默",
    suggested_strategy="playful_light",
)
print("profile 创建成功")
ready = store.is_profile_ready(contact_key="小雨_测试")
print(f"is_ready: {ready}")
dossier = store.get_profile_dossier(contact_key="小雨_测试")
print(f"dossier status: {dossier.get('status')}")
print(f"personality_tags: {dossier.get('personality_tags')}")
