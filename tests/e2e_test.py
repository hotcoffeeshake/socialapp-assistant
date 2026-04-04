"""
social 项目端到端功能测试 v3
使用模拟聊天截图，走完完整流程：
  OCR识别（无ROI vs 有ROI） → 回复生成（RAG+状态机+策略路由） → 审批 → feedback评分
"""
import base64, json, os, sys, urllib.request, urllib.error, urllib.parse
from pathlib import Path

BASE = "http://127.0.0.1:8010"
PROFILE = "jane"   # 使用已有的 ready 状态 profile
IMG_PATH = Path(__file__).parent / "mock_chat.png"

# ── API Keys（从环境变量读取，禁止硬编码）──────────────────
VISION_API_KEY   = os.getenv("VISION_API_KEY", "").strip()
VISION_BASE_URL  = "https://api.z.ai/api/paas/v4"
VISION_MODEL     = "glm-4.6v"
XENODIA_API_KEY  = os.getenv("XENODIA_API_KEY", "").strip()
XENODIA_BASE_URL = "https://www.xenodia.xyz/v1"
XENODIA_MODEL    = "gpt-5.4"

# ── 工具函数 ──────────────────────────────────────────────
def api(method, path, body=None, timeout=60):
    url = BASE + path
    data = json.dumps(body, ensure_ascii=False).encode("utf-8") if body else None
    headers = {"Content-Type": "application/json; charset=utf-8"} if data else {}
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode()), r.status
    except urllib.error.HTTPError as e:
        try:
            return json.loads(e.read().decode()), e.code
        except Exception:
            return {"error": str(e)}, e.code

def ok(label, cond, detail=""):
    mark = "\033[92m[PASS]\033[0m" if cond else "\033[91m[FAIL]\033[0m"
    print(f"  {mark} {label}" + (f": {detail}" if detail else ""))
    return cond

def section(title):
    print(f"\n{'='*60}")
    print(f"  {title}")
    print(f"{'='*60}")

# ── 读取截图 ──────────────────────────────────────────────
if not IMG_PATH.exists():
    print(f"截图不存在: {IMG_PATH}")
    sys.exit(1)

img_b64 = base64.b64encode(IMG_PATH.read_bytes()).decode()
print(f"截图已加载: {IMG_PATH.name}  ({len(img_b64)//1024}KB base64)")

# ══════════════════════════════════════════════════════════
section("1. OCR 识别对比（无ROI vs 有ROI）")
# ══════════════════════════════════════════════════════════

vision_cfg = {
    "vision_provider": "zai",
    "vision_base_url": VISION_BASE_URL,
    "vision_model": VISION_MODEL,
    "vision_api_key": VISION_API_KEY,
    "vision_timeout": 30.0,
}

# 1a. 无 ROI
ocr_req_no_roi = {"image_base64": img_b64, **vision_cfg}
resp_no_roi, status_no_roi = api("POST", "/run/ocr-preview", ocr_req_no_roi, timeout=60)
print("\n[无 ROI] 状态:", status_no_roi)
if status_no_roi == 200:
    raw_no_roi = resp_no_roi.get("raw_text", "")
    print(f"  识别文本({len(raw_no_roi)}字): {repr(raw_no_roi[:300])}")
    has_nav = any(kw in raw_no_roi for kw in ["在线", "发消息", "···", "小雨", "⌨"])
    has_content = len(raw_no_roi) > 10
    ok("识别到内容", has_content, f"{len(raw_no_roi)}字")
    ok("无ROI包含导航栏/UI文字（预期会包含）", has_nav, "包含" if has_nav else "未包含")
else:
    print(f"  失败: {json.dumps(resp_no_roi, ensure_ascii=False)[:300]}")
    raw_no_roi = ""

# 1b. 有 ROI（只框气泡区域，排除顶部导航和底部输入框）
ocr_req_roi = {"image_base64": img_b64, "roi": {"x": 0, "y": 90, "w": 390, "h": 634}, **vision_cfg}
resp_roi, status_roi = api("POST", "/run/ocr-preview", ocr_req_roi, timeout=60)
print("\n[有 ROI y=90,h=634] 状态:", status_roi)
if status_roi == 200:
    raw_roi = resp_roi.get("raw_text", "")
    print(f"  识别文本({len(raw_roi)}字): {repr(raw_roi[:300])}")
    has_input_bar = "发消息" in raw_roi
    has_content = len(raw_roi) > 10
    ok("ROI 识别到内容", has_content, f"{len(raw_roi)}字")
    ok("ROI 过滤底部输入框", not has_input_bar, "已过滤" if not has_input_bar else "仍包含底部文字")
    if raw_no_roi and raw_roi and len(raw_no_roi) > 0:
        ok("ROI 比无ROI文字更少（过滤了UI元素）", len(raw_roi) <= len(raw_no_roi),
           f"ROI:{len(raw_roi)}字 vs 无ROI:{len(raw_no_roi)}字")
else:
    print(f"  失败: {json.dumps(resp_roi, ensure_ascii=False)[:300]}")
    raw_roi = ""

# ══════════════════════════════════════════════════════════
section("2. 回复生成（reply-preview）— RAG + 状态机 + 策略路由")
# ══════════════════════════════════════════════════════════

llm_cfg = {
    "llm_enabled": True,
    "llm_provider": "xenodia",
    "llm_base_url": XENODIA_BASE_URL,
    "llm_model": XENODIA_MODEL,
    "llm_api_key": XENODIA_API_KEY,
    "llm_timeout": 60.0,
}

reply_req = {
    "profile_id": PROFILE,
    "image_base64": img_b64,
    "roi": {"x": 0, "y": 90, "w": 390, "h": 634},
    "force_generate": True,
    **vision_cfg,
    **llm_cfg,
}
print(f"\n调用 /run/reply-preview (profile={PROFILE}, force_generate=True)...")
resp_reply, status_reply = api("POST", "/run/reply-preview", reply_req, timeout=90)

turn_id = None
if status_reply == 200:
    suggested  = resp_reply.get("suggested_reply", "")
    strategy   = resp_reply.get("strategy_tag", "?")
    gen_src    = resp_reply.get("generation_source", "?")
    turn_id    = resp_reply.get("turn_id")
    conv_state = resp_reply.get("conversation_state", resp_reply.get("state_hint", "?"))
    rag_ctx    = resp_reply.get("rag_context_used", resp_reply.get("rag_snippets_count", "N/A"))
    print(f"\n  生成回复: {repr(suggested)}")
    print(f"  策略标签: {strategy}")
    print(f"  生成来源: {gen_src}")
    print(f"  对话状态: {conv_state}")
    print(f"  RAG 片段: {rag_ctx}")
    print(f"  turn_id:  {turn_id}")
    ok("回复非空", bool(suggested), suggested[:60] if suggested else "空")
    ok("策略标签存在", bool(strategy) and strategy != "?", strategy)
    ok("turn_id 已创建", turn_id is not None, str(turn_id))
else:
    print(f"  失败 HTTP {status_reply}: {json.dumps(resp_reply, ensure_ascii=False)[:400]}")

# ══════════════════════════════════════════════════════════
section("3. 审批工作台 — 查看 pending 列表")
# ══════════════════════════════════════════════════════════

pending_resp, pending_status = api("GET", f"/approvals?profile_id={urllib.parse.quote(PROFILE)}&limit=5")
if pending_status == 200:
    items = pending_resp.get("items", [])
    count = pending_resp.get("pending_count", 0)
    ok("pending 列表可查询", True, f"共 {count} 条待审批")
    if items:
        latest = items[0]
        print(f"  最新: turn_id={latest.get('turn_id')} strategy={latest.get('strategy_tag')} reply={repr(str(latest.get('suggested_reply',''))[:60])}")
        if turn_id is None:
            turn_id = latest.get("turn_id")
else:
    ok("pending 列表可查询", False, f"HTTP {pending_status}")

# ══════════════════════════════════════════════════════════
section("4. Approve（审批通过）")
# ══════════════════════════════════════════════════════════

if turn_id:
    approve_body = {
        "profile_id": PROFILE,
        "final_reply": "哇，爬山！我最近刚去了香山，风景超棒的，你有去过吗？",
        "ai_draft": resp_reply.get("suggested_reply", "") if status_reply == 200 else "",
    }
    approve_resp, approve_status = api("POST", f"/approvals/{turn_id}/approve", approve_body)
    ok("审批通过", approve_status == 200, json.dumps(approve_resp, ensure_ascii=False)[:100])
    if approve_status != 200:
        print(f"  详细错误: {json.dumps(approve_resp, ensure_ascii=False)[:300]}")
else:
    print("  [SKIP] 无 turn_id，跳过审批")

# ══════════════════════════════════════════════════════════
section("5. Feedback 星级评分")
# ══════════════════════════════════════════════════════════

if turn_id:
    fb_body = {"profile_id": PROFILE, "rating": 5, "note": "回复很自然，引出了共同话题"}
    fb_resp, fb_status = api("POST", f"/approvals/{turn_id}/feedback", fb_body)
    ok("Feedback 写入", fb_status == 200, json.dumps(fb_resp, ensure_ascii=False)[:100])
    if fb_status != 200:
        print(f"  详细错误: {json.dumps(fb_resp, ensure_ascii=False)[:300]}")
else:
    print("  [SKIP] 无 turn_id，跳过 feedback")

# ══════════════════════════════════════════════════════════
section("6. Reject + Regenerate 测试")
# ══════════════════════════════════════════════════════════

print(f"\n调用第二次 /run/reply-preview 用于 reject-regenerate 测试...")
resp2, status2 = api("POST", "/run/reply-preview", {**reply_req, "force_generate": True}, timeout=90)
turn_id2 = resp2.get("turn_id") if status2 == 200 else None
if turn_id2:
    regen_body = {"profile_id": PROFILE}
    regen_resp, regen_status = api("POST", f"/approvals/{turn_id2}/reject-regenerate", regen_body, timeout=90)
    ok("Reject+Regenerate", regen_status == 200, json.dumps(regen_resp, ensure_ascii=False)[:100])
    if regen_status != 200:
        print(f"  详细错误: {json.dumps(regen_resp, ensure_ascii=False)[:300]}")
else:
    print(f"  [SKIP] 第二条回复生成失败 HTTP {status2}，跳过 reject-regenerate")
    if status2 != 200:
        print(f"  错误: {json.dumps(resp2, ensure_ascii=False)[:300]}")

# ══════════════════════════════════════════════════════════
section("汇总")
# ══════════════════════════════════════════════════════════
print("""
完整流程：
  截图生成 → OCR识别（无ROI/有ROI对比）
  → reply-preview（RAG+状态机+策略路由）
  → 审批通过 → feedback评分
  → reject-regenerate
""")
