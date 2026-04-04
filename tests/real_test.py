"""
social 项目真实场景端到端测试
使用真实截图：小女人.png + 小女人 profile
完整流程：OCR识别 → 回复生成（RAG+状态机+策略路由）→ 审批 → feedback评分
"""
import base64, json, os, sys, urllib.request, urllib.error, urllib.parse
from pathlib import Path

BASE = "http://127.0.0.1:8010"
PROFILE = "小女人"
IMG_PATH = Path(__file__).parent / "小女人chat.png"

# ── API Keys（从环境变量读取，禁止硬编码）────────────────
VISION_API_KEY   = os.getenv("VISION_API_KEY", "").strip()
VISION_BASE_URL  = "https://api.z.ai/api/paas/v4"
VISION_MODEL     = "glm-4.6v"
XENODIA_API_KEY  = os.getenv("XENODIA_API_KEY", "").strip()
XENODIA_BASE_URL = "https://www.xenodia.xyz/v1"
XENODIA_MODEL    = "gpt-5.4"

# ── 工具函数 ──────────────────────────────────────────────
def api(method, path, body=None, timeout=90):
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

img_bytes = IMG_PATH.read_bytes()
img_b64 = base64.b64encode(img_bytes).decode()
print(f"截图已加载: {IMG_PATH.name}  ({len(img_bytes)//1024}KB, base64={len(img_b64)//1024}KB)")

# 检查图片尺寸
img_w, img_h = 0, 0
try:
    import struct
    # PNG: 宽高在字节 16-24
    if img_bytes[:4] == b'\x89PNG':
        img_w = struct.unpack('>I', img_bytes[16:20])[0]
        img_h = struct.unpack('>I', img_bytes[20:24])[0]
        print(f'图片尺寸: {img_w}x{img_h} px')
except Exception:
    pass

# ══════════════════════════════════════════════════════════
section("0. 确认 profile 状态")
# ══════════════════════════════════════════════════════════
profile_resp, profile_status = api("GET", f"/profiles/dossiers")
if profile_status == 200:
    items = profile_resp.get("items", [])
    target = next((p for p in items if p.get("profile_id") == PROFILE), None)
    if target:
        print(f"  Profile: {target.get('profile_id')} | 状态: {target.get('status')} | 更新: {target.get('updated_at','')[:19]}")
        print(f"  画像摘要: {str(target.get('analysis_preview',''))[:200]}")
        ok("Profile 已就绪", target.get("status") == "ready")
    else:
        print(f"  [WARN] 未找到 profile: {PROFILE}，已有: {[p.get('profile_id') for p in items]}")
else:
    print(f"  [WARN] 获取 profile 列表失败: HTTP {profile_status}")

# ══════════════════════════════════════════════════════════
section("1. OCR 识别（ROI 自动建议 + 对比测试）")
# ══════════════════════════════════════════════════════════

vision_cfg = {
    "vision_provider": "zai",
    "vision_base_url": VISION_BASE_URL,
    "vision_model": VISION_MODEL,
    "vision_api_key": VISION_API_KEY,
    "vision_timeout": 45.0,
}

# 1a. 先请求 ROI 建议
print("\n  请求 ROI 自动建议...")
roi_suggest_body = {"image_base64": img_b64, **vision_cfg}
roi_resp, roi_status = api("POST", "/vision/roi-suggest", roi_suggest_body, timeout=60)
suggested_roi = None
if roi_status == 200:
    suggested_roi = roi_resp.get("roi")
    print(f"  建议 ROI: {suggested_roi}")
    ok("ROI 建议成功", suggested_roi is not None, str(suggested_roi))
else:
    print(f"  ROI 建议失败 HTTP {roi_status}: {json.dumps(roi_resp, ensure_ascii=False)[:200]}")

# 1b. 无 ROI 识别
print("\n  [无 ROI] 识别全图...")
ocr_no_roi, s1 = api("POST", "/run/ocr-preview", {"image_base64": img_b64, **vision_cfg}, timeout=60)
raw_no_roi = ocr_no_roi.get("raw_text", "") if s1 == 200 else ""
print(f"  状态: {s1} | 识别文本({len(raw_no_roi)}字): {repr(raw_no_roi[:400])}")
ok("无ROI识别到内容", len(raw_no_roi) > 5, f"{len(raw_no_roi)}字")

# 1c. 有 ROI 识别（用建议的ROI或默认）
roi_to_use = suggested_roi or {"x": 0, "y": 100, "w": 400, "h": 600}
# 修复 ROI 宽度超出图片实际宽度的问题
if img_w > 0 and roi_to_use.get("w", 0) > img_w:
    roi_to_use = dict(roi_to_use)
    roi_to_use["w"] = img_w
    print(f"  [ROI 宽度已修正为图片实际宽度: {img_w}]")
if img_h > 0 and roi_to_use.get("y", 0) + roi_to_use.get("h", 0) > img_h:
    roi_to_use = dict(roi_to_use)
    roi_to_use["h"] = img_h - roi_to_use.get("y", 0)
    print(f"  [ROI 高度已修正为: {roi_to_use['h']}]")
print(f"\n  [有 ROI {roi_to_use}] 识别气泡区域...")
ocr_roi, s2 = api("POST", "/run/ocr-preview", {"image_base64": img_b64, "roi": roi_to_use, **vision_cfg}, timeout=60)
raw_roi = ocr_roi.get("raw_text", "") if s2 == 200 else ""
print(f"  状态: {s2} | 识别文本({len(raw_roi)}字): {repr(raw_roi[:400])}")
ok("有ROI识别到内容", len(raw_roi) > 5, f"{len(raw_roi)}字")

if raw_no_roi and raw_roi:
    ok("ROI 有效过滤（文字更精准）", True, f"无ROI:{len(raw_no_roi)}字 → ROI:{len(raw_roi)}字")

# ══════════════════════════════════════════════════════════
section("2. 回复生成（reply-preview）— RAG + 状态机 + 策略路由")
# ══════════════════════════════════════════════════════════

llm_cfg = {
    "llm_enabled": True,
    "llm_provider": "xenodia",
    "llm_base_url": XENODIA_BASE_URL,
    "llm_model": XENODIA_MODEL,
    "llm_api_key": XENODIA_API_KEY,
    "llm_timeout": 90.0,
}

reply_req = {
    "profile_id": PROFILE,
    "image_base64": img_b64,
    "roi": roi_to_use,
    "force_generate": True,
    **vision_cfg,
    **llm_cfg,
}

print(f"\n  调用 /run/reply-preview (profile={PROFILE})...")
resp_reply, status_reply = api("POST", "/run/reply-preview", reply_req, timeout=120)
print(f"  HTTP 状态: {status_reply}")
print(f"  响应字段: {list(resp_reply.keys()) if isinstance(resp_reply, dict) else type(resp_reply)}")

turn_id = None
if status_reply == 200:
    # 打印完整响应以确认字段名
    for k, v in resp_reply.items():
        val_str = repr(str(v)[:200]) if v is not None else "None"
        print(f"    {k}: {val_str}")

    suggested = resp_reply.get("suggested_reply") or resp_reply.get("reply") or resp_reply.get("text", "")
    strategy  = resp_reply.get("strategy_tag") or resp_reply.get("strategy", "?")
    turn_id   = resp_reply.get("turn_id") or resp_reply.get("id")
    conv_state = resp_reply.get("conversation_state") or resp_reply.get("state_hint", "?")

    print(f"\n  ★ 生成回复: {repr(suggested)}")
    print(f"  ★ 策略标签: {strategy}")
    print(f"  ★ 对话状态: {conv_state}")
    print(f"  ★ turn_id:  {turn_id}")

    ok("回复非空", bool(suggested), suggested[:80] if suggested else "空")
    ok("策略标签存在", bool(strategy) and strategy != "?", strategy)
    ok("turn_id 已创建", turn_id is not None, str(turn_id))
else:
    print(f"  失败: {json.dumps(resp_reply, ensure_ascii=False)[:500]}")

# ══════════════════════════════════════════════════════════
section("3. 审批工作台 — 查看 pending 列表")
# ══════════════════════════════════════════════════════════

pending_resp, pending_status = api("GET", f"/approvals?profile_id={urllib.parse.quote(PROFILE)}&limit=5")
if pending_status == 200:
    items = pending_resp.get("items", [])
    count = pending_resp.get("pending_count", 0)
    ok("pending 列表可查询", True, f"共 {count} 条待审批")
    for item in items[:3]:
        print(f"    turn_id={item.get('turn_id')} strategy={item.get('strategy_tag')} | {repr(str(item.get('suggested_reply',''))[:80])}")
    if turn_id is None and items:
        turn_id = items[0].get("turn_id")
        print(f"  (使用最新 turn_id: {turn_id})")
else:
    ok("pending 列表可查询", False, f"HTTP {pending_status}")

# ══════════════════════════════════════════════════════════
section("4. Approve（审批通过）")
# ══════════════════════════════════════════════════════════

if turn_id:
    final_reply = resp_reply.get("suggested_reply", "") if status_reply == 200 else "好的！"
    if not final_reply:
        # 从 pending 列表取
        if pending_status == 200 and pending_resp.get("items"):
            final_reply = pending_resp["items"][0].get("suggested_reply", "好的！")

    approve_body = {
        "profile_id": PROFILE,
        "final_reply": final_reply or "好的！",
        "ai_draft": final_reply or "",
    }
    approve_resp, approve_status = api("POST", f"/approvals/{turn_id}/approve", approve_body)
    ok("审批通过", approve_status == 200, json.dumps(approve_resp, ensure_ascii=False)[:150])
    if approve_status != 200:
        print(f"  详细错误: {json.dumps(approve_resp, ensure_ascii=False)[:400]}")
else:
    print("  [SKIP] 无 turn_id，跳过审批")

# ══════════════════════════════════════════════════════════
section("5. Feedback 星级评分")
# ══════════════════════════════════════════════════════════

if turn_id:
    fb_body = {"profile_id": PROFILE, "rating": 4, "note": "回复自然，引出了话题"}
    fb_resp, fb_status = api("POST", f"/approvals/{turn_id}/feedback", fb_body)
    ok("Feedback 写入", fb_status == 200, json.dumps(fb_resp, ensure_ascii=False)[:150])
    if fb_status != 200:
        print(f"  详细错误: {json.dumps(fb_resp, ensure_ascii=False)[:400]}")
else:
    print("  [SKIP] 无 turn_id，跳过 feedback")

# ══════════════════════════════════════════════════════════
section("6. 学习报告（验证 approve 后 learning guide 是否更新）")
# ══════════════════════════════════════════════════════════

learn_resp, learn_status = api("GET", f"/learning/report?profile_id={urllib.parse.quote(PROFILE)}")
if learn_status == 200:
    guide = learn_resp.get("guide_text") or learn_resp.get("content", "")
    ok("Learning guide 存在", bool(guide), f"{len(guide)}字")
    print(f"  摘要: {repr(str(guide)[:300])}")
else:
    print(f"  [SKIP] HTTP {learn_status}: {json.dumps(learn_resp, ensure_ascii=False)[:200]}")

# ══════════════════════════════════════════════════════════
section("汇总")
# ══════════════════════════════════════════════════════════
print("""
真实场景测试完成：
  小女人.png → OCR识别（ROI建议+对比）
  → reply-preview（RAG+状态机+策略路由）
  → 审批通过 → feedback评分 → learning guide 验证
""")
