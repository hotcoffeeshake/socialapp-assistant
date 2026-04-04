from __future__ import annotations
# Mainline backend entrypoint (Web + Android shared).
# Keep this file as the single source of truth for API routes.

import base64
from datetime import UTC, datetime
from io import BytesIO
import json
import logging
import os
from pathlib import Path
import re
import subprocess
import threading
import time
import uuid
from typing import Annotated, Any, Protocol
from urllib.parse import quote
from fastapi import Body, FastAPI, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse, HTMLResponse
from pydantic import BaseModel, Field

from social_assistant.adapters.screen_android import AndroidScreenAdapter, PaddleOCRService
from social_assistant.adapters.android_watcher import AndroidWatcher
from social_assistant.adapters.base import UIState
from social_assistant.core.effect_tracker import compute_effect_score
from social_assistant.core.approval import ApprovalGate
from social_assistant.core.learning import LearningGuideService
from social_assistant.core.llm import LLMClient, LLMConfig
from social_assistant.core.models import ConversationTurn
from social_assistant.core.orchestrator import ReplyOrchestrator
from social_assistant.core.strategy import StrategyEngine, StrategyRouter
from social_assistant.storage.store_factory import create_session_store


class ApproveRequest(BaseModel):
    profile_id: str = Field(min_length=1)
    final_reply: str = Field(min_length=1)
    ai_draft: str | None = None


class RejectRequest(BaseModel):
    profile_id: str = Field(min_length=1)


class ROIUpdateRequest(BaseModel):
    profile_id: str = Field(min_length=1)
    x: int = Field(ge=0)
    y: int = Field(ge=0)
    w: int = Field(ge=1)
    h: int = Field(ge=1)


class ROIBox(BaseModel):
    x: int = Field(ge=0)
    y: int = Field(ge=0)
    w: int = Field(ge=1)
    h: int = Field(ge=1)


class ReplyPreviewRequest(BaseModel):
    profile_id: str = Field(min_length=1)
    image_base64: str = Field(min_length=1)
    roi: ROIBox | None = None
    ocr_lang: str = Field(default="ch")
    ocr_provider: str | None = Field(default=None)
    vision_provider: str | None = Field(default=None)
    vision_base_url: str | None = Field(default=None)
    vision_model: str | None = Field(default=None)
    vision_api_key: str | None = Field(default=None)
    vision_timeout: float | None = Field(default=None, ge=1.0, le=180.0)
    vision_insecure_skip_verify: bool | None = Field(default=None)
    llm_enabled: bool | None = Field(default=None)
    llm_provider: str | None = Field(default=None)
    llm_base_url: str | None = Field(default=None)
    llm_model: str | None = Field(default=None)
    llm_api_key: str | None = Field(default=None)
    llm_timeout: float | None = Field(default=None, ge=1.0, le=180.0)
    llm_insecure_skip_verify: bool | None = Field(default=None)
    llm_system_prompt: str | None = Field(default=None)
    force_generate: bool = Field(default=False)


class OCRPreviewRequest(BaseModel):
    image_base64: str = Field(min_length=1)
    roi: ROIBox | None = None
    ocr_lang: str = Field(default="ch")
    ocr_provider: str | None = Field(default=None)
    vision_provider: str | None = Field(default=None)
    vision_base_url: str | None = Field(default=None)
    vision_model: str | None = Field(default=None)
    vision_api_key: str | None = Field(default=None)
    vision_timeout: float | None = Field(default=None, ge=1.0, le=180.0)
    vision_insecure_skip_verify: bool | None = Field(default=None)


class LLMTestRequest(BaseModel):
    llm_enabled: bool | None = Field(default=None)
    llm_provider: str | None = Field(default=None)
    llm_base_url: str | None = Field(default=None)
    llm_model: str | None = Field(default=None)
    llm_api_key: str | None = Field(default=None)
    llm_timeout: float | None = Field(default=None, ge=1.0, le=180.0)
    llm_insecure_skip_verify: bool | None = Field(default=None)
    llm_system_prompt: str | None = Field(default=None)
    llm_global_prompt: str | None = Field(default=None)
    llm_module_profile_prompt: str | None = Field(default=None)
    llm_module_reply_prompt: str | None = Field(default=None)
    llm_module_review_prompt: str | None = Field(default=None)
    llm_max_retries: int | None = Field(default=None, ge=0, le=6)
    llm_retry_backoff_ms: int | None = Field(default=None, ge=0, le=10000)
    llm_fallback_enabled: bool | None = Field(default=None)
    llm_fallback_provider: str | None = Field(default=None)
    llm_fallback_base_url: str | None = Field(default=None)
    llm_fallback_model: str | None = Field(default=None)
    llm_fallback_api_key: str | None = Field(default=None)
    llm_fallback_timeout: float | None = Field(default=None, ge=1.0, le=180.0)
    llm_thinking_enabled: bool | None = Field(default=None)


class LLMRuntimeConfigRequest(BaseModel):
    llm_enabled: bool
    llm_provider: str
    llm_base_url: str | None = None
    llm_model: str | None = None
    llm_api_key: str | None = None
    llm_timeout: float = Field(default=30.0, ge=1.0, le=180.0)
    llm_insecure_skip_verify: bool = False
    llm_system_prompt: str | None = None
    llm_global_prompt: str | None = None
    llm_module_profile_prompt: str | None = None
    llm_module_reply_prompt: str | None = None
    llm_module_review_prompt: str | None = None
    llm_max_retries: int = Field(default=1, ge=0, le=6)
    llm_retry_backoff_ms: int = Field(default=600, ge=0, le=10000)
    llm_fallback_enabled: bool = False
    llm_fallback_provider: str | None = None
    llm_fallback_base_url: str | None = None
    llm_fallback_model: str | None = None
    llm_fallback_api_key: str | None = None
    llm_fallback_timeout: float | None = Field(default=None, ge=1.0, le=180.0)
    llm_thinking_enabled: bool = False


class ROISuggestRequest(BaseModel):
    image_base64: str = Field(min_length=1)
    vision_provider: str | None = Field(default=None)
    vision_base_url: str | None = Field(default=None)
    vision_model: str | None = Field(default=None)
    vision_api_key: str | None = Field(default=None)
    vision_timeout: float | None = Field(default=None, ge=1.0, le=180.0)
    vision_insecure_skip_verify: bool | None = Field(default=None)


class VisionRuntimeConfigRequest(BaseModel):
    ocr_provider: str = "glm_ocr"
    vision_provider: str = "zai"
    vision_base_url: str | None = None
    vision_model: str | None = None
    vision_api_key: str | None = None
    vision_timeout: float = Field(default=30.0, ge=1.0, le=180.0)
    vision_insecure_skip_verify: bool = False


class AndroidSettingsRequest(BaseModel):
    watch_packages: list[str] | None = None
    approval_mode: str | None = Field(default=None, description="A=自动填入, B=审阅发送")
    mode_b_auto_send_enabled: bool | None = None
    poll_interval_seconds: int | None = Field(default=None, ge=1, le=120)
    auto_fill_on_trigger: bool | None = None
    dry_run: bool | None = None
    use_adb_keyboard: bool | None = None
    adb_path: str | None = None
    adbk_ime_id: str | None = None


class WatchTriggerRequest(BaseModel):
    package_name: str = Field(min_length=1)
    profile_id: str | None = None
    notification_title: str | None = None
    notification_text: str | None = None
    # 切换到新档案/新会话时触发；若当前最新消息不是对方（左侧），则跳过生成与发送。
    switch_trigger: bool = False
    force_generate: bool = False
    auto_fill: bool | None = None
    # 调试字段：用于测试/回放时绕过真机截图
    debug_visible_messages: list[str] | None = None
    debug_raw_text: str | None = None
    debug_latest_message: str | None = None
    debug_latest_speaker: str | None = None
    debug_contact_name: str | None = None
    debug_contact_id: str | None = None


class WatchStartRequest(BaseModel):
    package_name: str | None = None
    profile_id: str | None = None


class DraftFillRequest(BaseModel):
    turn_id: int = Field(ge=1)
    final_reply: str | None = None
    profile_id: str | None = None


class DraftRegenerateRequest(BaseModel):
    turn_id: int = Field(ge=1)
    profile_id: str | None = None
    user_topic: str | None = None
    force_generate: bool = False


class AndroidFeedbackRequest(BaseModel):
    user_score: int | None = Field(default=None, ge=-2, le=2)
    auto_score: int | None = Field(default=None, ge=-1, le=1)
    note: str | None = None


class ProfileRenameRequest(BaseModel):
    old_profile_id: str = Field(min_length=1)
    new_profile_id: str = Field(min_length=1)


class ProfileSaveRequest(BaseModel):
    profile_id: str = Field(min_length=1)
    display_name: str | None = None


class FeedbackRequest(BaseModel):
    profile_id: str = Field(min_length=1)
    rating: int = Field(ge=1, le=5, description="1=很差 2=差 3=一般 4=好 5=很好")
    note: str | None = Field(default=None)


class ProfileDossierTextRequest(BaseModel):
    profile_id: str = Field(min_length=1)
    display_name: str | None = None
    source_text: str | None = None
    user_hint: str | None = Field(default=None, description="用户输入的破冰思路和方向提示")


class IcebreakerItem(BaseModel):
    draft: str = Field(min_length=1)
    reason: str | None = None


class ProfileIcebreakerSaveRequest(BaseModel):
    profile_id: str = Field(min_length=1)
    items: list[IcebreakerItem] = Field(default_factory=list)
    selected_index: int | None = Field(default=None, ge=0, le=11)


class ProfileIcebreakerRegenerateRequest(BaseModel):
    profile_id: str = Field(min_length=1)
    index: int = Field(ge=0, le=11)
    items: list[IcebreakerItem] = Field(default_factory=list)
    user_hint: str | None = Field(default=None, description="用户输入的破冰思路和方向提示")


class SelfProfileAnalyzeRequest(BaseModel):
    display_name: str | None = Field(default=None)
    source_text: str | None = Field(default=None)
    image_base64: str | None = Field(default=None)
    vision_provider: str | None = Field(default=None)
    vision_base_url: str | None = Field(default=None)
    vision_model: str | None = Field(default=None)
    vision_api_key: str | None = Field(default=None)
    vision_timeout: float | None = Field(default=None, ge=1.0, le=180.0)
    vision_insecure_skip_verify: bool | None = Field(default=None)


class SelfProfileSaveRequest(BaseModel):
    display_name: str | None = Field(default=None)
    analysis_text: str = Field(min_length=1)
    source_text: str | None = Field(default=None)


class CoachReviewRequest(BaseModel):
    profile_id: str = Field(min_length=1)
    turn_id: int | None = Field(default=None, ge=1)
    user_topic: str | None = Field(default=None, description="用户输入的进一步话题思路")


class _BytesScreenSource:
    def __init__(self, payload: bytes) -> None:
        self.payload = payload

    def capture_png_bytes(self) -> bytes:
        return self.payload


class _NullAdapter:
    def platform_name(self) -> str:
        return "server_preview"

    def read_state(self) -> UIState:
        raise RuntimeError("read_state is not used in server preview mode")

    def fill_input(self, text: str) -> bool:
        return False

    def send(self) -> None:
        return


logger = logging.getLogger("social_assistant.api")
try:
    import multipart  # type: ignore  # noqa: F401

    HAS_MULTIPART = True
except Exception:
    HAS_MULTIPART = False


def _normalize_text_for_compare(text: str) -> str:
    collapsed = re.sub(r"\s+", "", text or "")
    return collapsed.strip().lower()


def _should_skip_duplicate(last_text: str | None, current_text: str) -> bool:
    prev = _normalize_text_for_compare(last_text or "")
    curr = _normalize_text_for_compare(current_text or "")
    # Avoid false skip on empty / near-empty OCR.
    if len(prev) < 6 or len(curr) < 6:
        return False
    return prev == curr


def _extract_last_visible_line(raw_text: str) -> str:
    lines = [line.strip() for line in (raw_text or "").splitlines() if line.strip()]
    return lines[-1] if lines else ""


def _normalize_speaker(value: str | None) -> str:
    speaker = str(value or "").strip().lower()
    if speaker in {"other", "self", "system"}:
        return speaker
    return "unknown"


def _parse_approval_mode(value: str | None, *, strict: bool = False) -> str:
    raw = str(value or "").strip()
    token = raw.lower()
    if token in {"a", "mode_a"}:
        return "A"
    if token in {"b", "mode_b"}:
        return "B"
    if strict:
        raise ValueError("approval_mode must be A/B or mode_a/mode_b")
    return "A"


def _should_autofill_on_watch(
    *,
    approval_mode: str,
    mode_b_auto_send_enabled: bool,
    auto_fill_requested: bool,
    dry_run: bool,
) -> bool:
    if not auto_fill_requested or dry_run:
        return False
    if approval_mode == "A":
        return True
    # Mode-B is review-first by default; only fill when explicit auto-send is enabled.
    return bool(mode_b_auto_send_enabled)


def _infer_latest_message_heuristic(raw_text: str) -> tuple[str, str]:
    latest = _extract_last_visible_line(raw_text)
    if not latest:
        return "", "unknown"
    # 支持新格式: [对方]: / [other]: 和 [我]: / [self]: 前缀
    if re.match(r"^\[(?:对方|other)\]\s*[::：]", latest, re.IGNORECASE):
        content = re.sub(r"^\[(?:对方|other)\]\s*[::：]\s*", "", latest, flags=re.IGNORECASE)
        return content, "other"
    if re.match(r"^\[(?:我|self)\]\s*[::：]", latest, re.IGNORECASE):
        content = re.sub(r"^\[(?:我|self)\]\s*[::：]\s*", "", latest, flags=re.IGNORECASE)
        return content, "self"
    if re.match(r"^\[(?:系统|system)\]\s*[::：]", latest, re.IGNORECASE):
        content = re.sub(r"^\[(?:系统|system)\]\s*[::：]\s*", "", latest, flags=re.IGNORECASE)
        return content, "system"
    text = latest.lower()
    system_tokens = ("撤回", "加入群聊", "通过了", "以上是", "系统消息", "邀请", "拍一拍")
    if any(token in latest for token in system_tokens):
        return latest, "system"
    if re.match(r"^(me|i|我)\s*[::：]", text):
        return latest, "self"
    if re.match(r"^(you|对方|ta|他|她)\s*[::：]", text):
        return latest, "other"
    return latest, "unknown"


def _strip_chat_speaker_prefix(text: str) -> str:
    return re.sub(
        r"^\[(?:对方|other|我|self|系统|system)\]\s*[::：]\s*",
        "",
        str(text or "").strip(),
        flags=re.IGNORECASE,
    ).strip()


def _infer_latest_message_with_vision(
    *,
    image_bytes: bytes,
    roi: tuple[int, int, int, int] | None,
    ocr_lang: str,
    vision_provider: str,
    vision_base_url: str | None,
    vision_model: str | None,
    vision_api_key: str | None,
    vision_timeout: float,
    vision_insecure_skip_verify: bool,
) -> tuple[str, str, float]:
    model = (vision_model or "").strip()
    if not model:
        return "", "unknown", 0.0
    client = _build_llm_client(
        enabled=True,
        provider=vision_provider,
        base_url=vision_base_url,
        model=model,
        api_key=vision_api_key,
        timeout=vision_timeout,
        insecure_skip_verify=vision_insecure_skip_verify,
    )
    if not client.is_ready():
        return "", "unknown", 0.0
    cropped = _crop_image_bytes(image_bytes, roi)
    data = client.analyze_latest_chat_message(image_bytes=cropped, language_hint=ocr_lang)
    latest = str(data.get("latest_text") or "").strip()
    speaker = _normalize_speaker(str(data.get("speaker") or "unknown"))
    confidence_raw = data.get("confidence")
    try:
        confidence = float(confidence_raw)
    except Exception:
        confidence = 0.0
    confidence = max(0.0, min(1.0, confidence))
    return latest, speaker, confidence


def _extract_header_name(raw_text: str) -> str | None:
    lines = [line.strip() for line in (raw_text or "").splitlines() if line.strip()]
    if not lines:
        return None
    blocked = {
        "消息",
        "聊天",
        "返回",
        "在线",
        "更多",
        "发送",
        "输入",
    }
    for line in lines[:8]:
        if len(line) < 2 or len(line) > 24:
            continue
        if any(ch.isdigit() for ch in line):
            continue
        if any(token in line for token in blocked):
            continue
        if line.startswith(("http://", "https://")):
            continue
        return line
    return None


def _parse_roi_form(
    roi_x: int | None,
    roi_y: int | None,
    roi_w: int | None,
    roi_h: int | None,
) -> tuple[int, int, int, int] | None:
    values = (roi_x, roi_y, roi_w, roi_h)
    if all(v is None for v in values):
        return None
    if any(v is None for v in values):
        raise HTTPException(status_code=400, detail="roi_x/roi_y/roi_w/roi_h must be all provided")
    x = int(roi_x)
    y = int(roi_y)
    w = int(roi_w)
    h = int(roi_h)
    if x < 0 or y < 0 or w <= 0 or h <= 0:
        raise HTTPException(status_code=400, detail="invalid roi bounds")
    return (x, y, w, h)


def _row_to_dict(row: object) -> dict[str, object]:
    if isinstance(row, dict):
        return {str(k): v for k, v in row.items()}
    if hasattr(row, "keys"):
        try:
            keys = list(row.keys())  # type: ignore[attr-defined]
            return {str(k): row[k] for k in keys}  # type: ignore[index]
        except Exception:
            return {}
    return {}


def _coerce_str_list(value: object) -> list[str]:
    if isinstance(value, list):
        return [str(x) for x in value if str(x).strip()]
    if isinstance(value, str):
        text = value.strip()
        if not text:
            return []
        try:
            payload = json.loads(text)
        except Exception:
            return [text]
        if isinstance(payload, list):
            return [str(x) for x in payload if str(x).strip()]
    return []


def _build_llm_client(
    *,
    enabled: bool,
    provider: str,
    base_url: str | None,
    model: str | None,
    api_key: str | None,
    timeout: float,
    insecure_skip_verify: bool = False,
    system_prompt: str | None = None,
    max_retries: int = 1,
    retry_backoff_ms: int = 600,
    fallback_enabled: bool = False,
    fallback_provider: str | None = None,
    fallback_base_url: str | None = None,
    fallback_model: str | None = None,
    fallback_api_key: str | None = None,
    fallback_timeout: float | None = None,
    thinking_enabled: bool = False,
) -> LLMClient:
    provider_name = (provider or "openai_compatible").strip() or "openai_compatible"
    secret = _load_provider_secret(provider_name)
    resolved_model = model or secret.get("model") or os.getenv("LLM_MODEL")
    resolved_base_url = base_url or secret.get("base_url") or os.getenv("LLM_BASE_URL", "https://api.openai.com/v1")
    resolved_api_key = api_key or secret.get("api_key") or os.getenv("LLM_API_KEY")
    fallback_provider_name = (fallback_provider or provider_name or "openai_compatible").strip() or "openai_compatible"
    fallback_secret = _load_provider_secret(fallback_provider_name)
    resolved_fallback_model = fallback_model or fallback_secret.get("model") or os.getenv("LLM_FALLBACK_MODEL")
    resolved_fallback_base_url = fallback_base_url or fallback_secret.get("base_url") or os.getenv("LLM_FALLBACK_BASE_URL")
    resolved_fallback_api_key = fallback_api_key or fallback_secret.get("api_key") or os.getenv("LLM_FALLBACK_API_KEY")
    config = LLMConfig(
        enabled=enabled,
        provider=provider_name,
        model=resolved_model,
        base_url=resolved_base_url,
        api_key=resolved_api_key,
        timeout_seconds=float(timeout),
        insecure_skip_verify=bool(insecure_skip_verify),
        system_prompt=(system_prompt or "").strip() or None,
        max_retries=max(0, int(max_retries)),
        retry_backoff_seconds=max(0.0, float(retry_backoff_ms) / 1000.0),
        fallback_enabled=bool(fallback_enabled),
        fallback_provider=fallback_provider_name,
        fallback_model=(resolved_fallback_model or "").strip() or None,
        fallback_base_url=(resolved_fallback_base_url or "").strip() or None,
        fallback_api_key=(resolved_fallback_api_key or "").strip() or None,
        fallback_timeout_seconds=float(fallback_timeout) if fallback_timeout is not None else None,
        thinking_enabled=bool(thinking_enabled),
    )
    return LLMClient(config=config)


def _load_provider_secret(provider: str) -> dict[str, str]:
    mapping = {
        "xenodia": Path("config/secret.local.json"),
        "zai": Path("config/secret.zai.json"),
        "openai": Path("config/secret.openai.json"),
    }
    secret_path = mapping.get((provider or "").strip().lower())
    if secret_path is None or not secret_path.exists():
        return {}
    try:
        payload = json.loads(secret_path.read_text(encoding="utf-8"))
    except Exception:
        return {}
    if not isinstance(payload, dict):
        return {}
    result: dict[str, str] = {}
    for key in ("base_url", "model", "api_key"):
        value = payload.get(key)
        if isinstance(value, str) and value.strip():
            result[key] = value.strip()
    return result


def _runtime_llm_config_path() -> Path:
    return Path("config/llm_runtime.json")


def _default_runtime_llm_config() -> dict[str, object]:
    return {
        "llm_enabled": True,
        "llm_provider": "xenodia",
        "llm_base_url": "https://www.xenodia.xyz/v1",
        "llm_model": "gpt-5.4",
        "llm_api_key": None,
        "llm_timeout": 30.0,
        "llm_insecure_skip_verify": False,
        # legacy monolithic prompt (保留兼容)
        "llm_system_prompt": None,
        # 全局约束（角色 + 核心约束 + Humanizer）
        "llm_global_prompt": None,
        # 模块化操作提示词
        "llm_module_profile_prompt": (
            "模块一：主页侧写与破冰。\n"
            "你需要输出：视觉冷读、人格推写、A/B/C三条破冰开场。"
        ),
        "llm_module_reply_prompt": (
            "模块二：回复生成。\n"
            "你需要先判断情绪温度，再给3种策略回复（推拉/真诚延展/模糊邀约）。"
        ),
        "llm_module_review_prompt": (
            "模块三：深度复盘。\n"
            "你需要分析权力动态、失误诊断、修正方案；强调可执行性。"
        ),
        # 稳定性/容灾
        "llm_max_retries": 1,
        "llm_retry_backoff_ms": 600,
        "llm_fallback_enabled": False,
        "llm_fallback_provider": "xenodia",
        "llm_fallback_base_url": None,
        "llm_fallback_model": None,
        "llm_fallback_api_key": None,
        "llm_fallback_timeout": None,
        "llm_thinking_enabled": False,
    }


def _load_runtime_llm_config() -> dict[str, object]:
    defaults = _default_runtime_llm_config()
    path = _runtime_llm_config_path()
    if not path.exists():
        return defaults
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return defaults
    if not isinstance(payload, dict):
        return defaults
    merged = dict(defaults)
    for key in defaults:
        if key in payload:
            merged[key] = payload[key]
    return merged


def _save_runtime_llm_config(payload: dict[str, object]) -> None:
    path = _runtime_llm_config_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def _resolve_llm_settings(
    *,
    llm_enabled: bool | None,
    llm_provider: str | None,
    llm_base_url: str | None,
    llm_model: str | None,
    llm_api_key: str | None,
    llm_timeout: float | None,
    llm_insecure_skip_verify: bool | None,
    llm_system_prompt: str | None,
    llm_global_prompt: str | None = None,
    llm_module_profile_prompt: str | None = None,
    llm_module_reply_prompt: str | None = None,
    llm_module_review_prompt: str | None = None,
    llm_max_retries: int | None = None,
    llm_retry_backoff_ms: int | None = None,
    llm_fallback_enabled: bool | None = None,
    llm_fallback_provider: str | None = None,
    llm_fallback_base_url: str | None = None,
    llm_fallback_model: str | None = None,
    llm_fallback_api_key: str | None = None,
    llm_fallback_timeout: float | None = None,
    llm_thinking_enabled: bool | None = None,
) -> dict[str, object]:
    runtime = _load_runtime_llm_config()
    return {
        "llm_enabled": runtime["llm_enabled"] if llm_enabled is None else bool(llm_enabled),
        "llm_provider": runtime["llm_provider"] if llm_provider is None else llm_provider,
        "llm_base_url": runtime["llm_base_url"] if llm_base_url is None else llm_base_url,
        "llm_model": runtime["llm_model"] if llm_model is None else llm_model,
        "llm_api_key": runtime["llm_api_key"] if llm_api_key is None else llm_api_key,
        "llm_timeout": runtime["llm_timeout"] if llm_timeout is None else float(llm_timeout),
        "llm_insecure_skip_verify": runtime["llm_insecure_skip_verify"] if llm_insecure_skip_verify is None else bool(llm_insecure_skip_verify),
        "llm_system_prompt": runtime["llm_system_prompt"] if llm_system_prompt is None else llm_system_prompt,
        "llm_global_prompt": runtime["llm_global_prompt"] if llm_global_prompt is None else llm_global_prompt,
        "llm_module_profile_prompt": runtime["llm_module_profile_prompt"] if llm_module_profile_prompt is None else llm_module_profile_prompt,
        "llm_module_reply_prompt": runtime["llm_module_reply_prompt"] if llm_module_reply_prompt is None else llm_module_reply_prompt,
        "llm_module_review_prompt": runtime["llm_module_review_prompt"] if llm_module_review_prompt is None else llm_module_review_prompt,
        "llm_max_retries": runtime["llm_max_retries"] if llm_max_retries is None else int(llm_max_retries),
        "llm_retry_backoff_ms": runtime["llm_retry_backoff_ms"] if llm_retry_backoff_ms is None else int(llm_retry_backoff_ms),
        "llm_fallback_enabled": runtime["llm_fallback_enabled"] if llm_fallback_enabled is None else bool(llm_fallback_enabled),
        "llm_fallback_provider": runtime["llm_fallback_provider"] if llm_fallback_provider is None else llm_fallback_provider,
        "llm_fallback_base_url": runtime["llm_fallback_base_url"] if llm_fallback_base_url is None else llm_fallback_base_url,
        "llm_fallback_model": runtime["llm_fallback_model"] if llm_fallback_model is None else llm_fallback_model,
        "llm_fallback_api_key": runtime["llm_fallback_api_key"] if llm_fallback_api_key is None else llm_fallback_api_key,
        "llm_fallback_timeout": runtime["llm_fallback_timeout"] if llm_fallback_timeout is None else float(llm_fallback_timeout),
        "llm_thinking_enabled": runtime["llm_thinking_enabled"] if llm_thinking_enabled is None else bool(llm_thinking_enabled),
    }


def _runtime_vision_config_path() -> Path:
    return Path("config/vision_runtime.json")


def _default_runtime_vision_config() -> dict[str, object]:
    return {
        "ocr_provider": "glm_ocr",
        "vision_provider": "zai",
        "vision_base_url": "https://api.z.ai/api/paas/v4",
        "vision_model": "glm-4.6v",
        "vision_api_key": None,
        "vision_timeout": 30.0,
        "vision_insecure_skip_verify": False,
    }


def _load_runtime_vision_config() -> dict[str, object]:
    defaults = _default_runtime_vision_config()
    path = _runtime_vision_config_path()
    if not path.exists():
        return defaults
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return defaults
    if not isinstance(payload, dict):
        return defaults
    merged = dict(defaults)
    for key in defaults:
        if key in payload:
            merged[key] = payload[key]
    return merged


def _save_runtime_vision_config(payload: dict[str, object]) -> None:
    path = _runtime_vision_config_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def _resolve_vision_settings(
    *,
    ocr_provider: str | None,
    vision_provider: str | None,
    vision_base_url: str | None,
    vision_model: str | None,
    vision_api_key: str | None,
    vision_timeout: float | None,
    vision_insecure_skip_verify: bool | None,
) -> dict[str, object]:
    runtime = _load_runtime_vision_config()
    return {
        "ocr_provider": runtime["ocr_provider"] if ocr_provider is None else ocr_provider,
        "vision_provider": runtime["vision_provider"] if vision_provider is None else vision_provider,
        "vision_base_url": runtime["vision_base_url"] if vision_base_url is None else vision_base_url,
        "vision_model": runtime["vision_model"] if vision_model is None else vision_model,
        "vision_api_key": runtime["vision_api_key"] if vision_api_key is None else vision_api_key,
        "vision_timeout": runtime["vision_timeout"] if vision_timeout is None else float(vision_timeout),
        "vision_insecure_skip_verify": runtime["vision_insecure_skip_verify"] if vision_insecure_skip_verify is None else bool(vision_insecure_skip_verify),
    }


def _llm_resilience_kwargs(llm_settings: dict[str, object]) -> dict[str, object]:
    return {
        "max_retries": int(llm_settings.get("llm_max_retries") or 0),
        "retry_backoff_ms": int(llm_settings.get("llm_retry_backoff_ms") or 0),
        "fallback_enabled": bool(llm_settings.get("llm_fallback_enabled")),
        "fallback_provider": (str(llm_settings.get("llm_fallback_provider") or "").strip() or None),
        "fallback_base_url": (str(llm_settings.get("llm_fallback_base_url") or "").strip() or None),
        "fallback_model": (str(llm_settings.get("llm_fallback_model") or "").strip() or None),
        "fallback_api_key": (str(llm_settings.get("llm_fallback_api_key") or "").strip() or None),
        "fallback_timeout": (
            float(llm_settings.get("llm_fallback_timeout"))
            if llm_settings.get("llm_fallback_timeout") is not None
            else None
        ),
    }


def _default_android_settings() -> dict[str, object]:
    return {
        "watch_packages": [
            "com.tinder",
            "com.bumble.app",
            "cn.soulapp.android",
            "io.tandem.app",
        ],
        "approval_mode": "A",
        "mode_b_auto_send_enabled": False,
        "poll_interval_seconds": 60,
        "auto_fill_on_trigger": True,
        "dry_run": False,
        "use_adb_keyboard": True,
        "adb_path": "adb",
        "adbk_ime_id": "com.android.adbkeyboard/.AdbIME",
    }


def _compose_system_prompt_with_knowledge(system_prompt: str | None) -> str | None:
    base = (system_prompt or "").strip()
    knowledge = _load_knowledge_text(limit_chars=12000).strip()
    if not knowledge:
        return base or None
    if base:
        return f"{base}\n\n[Knowledge Base]\n{knowledge}"
    return f"[Knowledge Base]\n{knowledge}"


def _llm_global_prompt(llm_settings: dict[str, object]) -> str:
    # 优先新字段，回退旧字段（兼容历史配置）
    return str(
        llm_settings.get("llm_global_prompt")
        or llm_settings.get("llm_system_prompt")
        or ""
    ).strip()


def _llm_module_prompt(llm_settings: dict[str, object], module_key: str) -> str:
    key = f"llm_module_{module_key}_prompt"
    return str(llm_settings.get(key) or "").strip()


def _compose_prompt_for_module(
    llm_settings: dict[str, object],
    module_key: str,
    *,
    with_knowledge: bool,
) -> str | None:
    global_prompt = _llm_global_prompt(llm_settings)
    module_prompt = _llm_module_prompt(llm_settings, module_key)
    sections: list[str] = []
    if global_prompt:
        sections.append(f"[全局约束]\n{global_prompt}")
    if module_prompt:
        sections.append(f"[模块指令:{module_key}]\n{module_prompt}")
    merged = "\n\n".join(sections).strip() or None
    if with_knowledge:
        return _compose_system_prompt_with_knowledge(merged)
    return merged


def _retrieve_rag_context_for_prompt(
    *,
    llm_settings: dict[str, object],
    query: str,
    top_k: int = 4,
    max_chars: int = 2200,
) -> dict[str, object]:
    empty = {
        "context": "",
        "rag_used": False,
        "rag_hit_count": 0,
        "rag_top_score": 0.0,
        "rag_sources": [],
    }
    text = query.strip()
    if not text:
        return empty
    try:
        from social_assistant.rag.retriever import RAGRetriever
    except Exception:
        return empty
    db_path = Path("data/rag.db")
    if not db_path.exists():
        return empty
    api_key = str(llm_settings.get("llm_api_key") or "").strip()
    provider = str(llm_settings.get("llm_provider") or "").strip().lower()
    if not api_key and provider:
        secret = _load_provider_secret(provider)
        api_key = str(secret.get("api_key") or "").strip()
    if not api_key:
        return empty
    base_url = str(llm_settings.get("llm_base_url") or "").strip() or None
    if not base_url and provider:
        secret = _load_provider_secret(provider)
        base_url = str(secret.get("base_url") or "").strip() or None
    try:
        retriever = RAGRetriever.build(
            db_path=db_path,
            api_key=api_key,
            base_url=base_url,
            top_k=top_k,
            max_chars=max_chars,
        )
        result = retriever.retrieve_with_meta(text)
        context = str(result.get("context") or "").strip()
        rag_hit_count = int(result.get("hit_count") or 0)
        rag_top_score = float(result.get("top_score") or 0.0)
        raw_sources = result.get("sources")
        rag_sources = [str(x) for x in (raw_sources if isinstance(raw_sources, list) else []) if str(x).strip()]
        return {
            "context": context,
            "rag_used": bool(context and rag_hit_count > 0),
            "rag_hit_count": rag_hit_count,
            "rag_top_score": rag_top_score,
            "rag_sources": rag_sources,
        }
    except Exception:
        return empty


def _build_task_system_prompt(
    *,
    llm_settings: dict[str, object],
    module_key: str,
    task_instruction: str,
    rag_query: str,
    knowledge_limit: int,
) -> tuple[str, dict[str, object]]:
    runtime_prompt = _compose_prompt_for_module(
        llm_settings,
        module_key,
        with_knowledge=False,
    )
    knowledge = _load_knowledge_text(limit_chars=knowledge_limit).strip()
    rag_result = _retrieve_rag_context_for_prompt(llm_settings=llm_settings, query=rag_query)
    rag_context = str(rag_result.get("context") or "").strip()
    rag_meta = {
        "rag_used": bool(rag_result.get("rag_used")),
        "rag_hit_count": int(rag_result.get("rag_hit_count") or 0),
        "rag_top_score": float(rag_result.get("rag_top_score") or 0.0),
        "rag_sources": [str(x) for x in (rag_result.get("rag_sources") if isinstance(rag_result.get("rag_sources"), list) else [])],
    }
    sections: list[str] = []
    if runtime_prompt:
        sections.append(f"[系统提示词]\n{runtime_prompt}")
    if knowledge:
        sections.append(f"[知识库原文]\n{knowledge}")
    if rag_context:
        sections.append(f"[RAG检索上下文]\n{rag_context}")
    if not sections:
        return task_instruction, rag_meta
    return f"{task_instruction}\n\n请严格参考以下系统约束与知识内容：\n\n" + "\n\n".join(sections), rag_meta


def _generation_meta(
    *,
    generation_source: str,
    llm_used: bool,
    thinking_used: bool,
    rag_meta: dict[str, object] | None = None,
) -> dict[str, object]:
    rag = rag_meta or {}
    raw_sources = rag.get("rag_sources")
    rag_sources = [str(x) for x in (raw_sources if isinstance(raw_sources, list) else []) if str(x).strip()]
    rag_used = bool(rag.get("rag_used"))
    rag_hit_count = int(rag.get("rag_hit_count") or 0)
    rag_top_score = float(rag.get("rag_top_score") or 0.0)
    if rag_hit_count <= 0:
        rag_used = False
    return {
        "generation_source": generation_source,
        "llm_used": bool(llm_used),
        "thinking_used": bool(thinking_used),
        "rag_used": bool(rag_used),
        "rag_hit_count": rag_hit_count,
        "rag_top_score": rag_top_score,
        "rag_sources": rag_sources,
    }


def _merge_generation_meta(items: list[dict[str, object]]) -> dict[str, object]:
    if not items:
        return _generation_meta(
            generation_source="unknown",
            llm_used=False,
            thinking_used=False,
            rag_meta=None,
        )
    sources: list[str] = []
    generation_sources = {str(x.get("generation_source") or "").strip() for x in items if str(x.get("generation_source") or "").strip()}
    top_score = 0.0
    hit_count = 0
    for row in items:
        hit_count += int(row.get("rag_hit_count") or 0)
        score = float(row.get("rag_top_score") or 0.0)
        if score > top_score:
            top_score = score
        for s in row.get("rag_sources") if isinstance(row.get("rag_sources"), list) else []:
            ss = str(s).strip()
            if ss and ss not in sources:
                sources.append(ss)
    if len(generation_sources) == 1:
        generation_source = next(iter(generation_sources))
    elif len(generation_sources) == 0:
        generation_source = "unknown"
    else:
        generation_source = "mixed"
    return {
        "generation_source": generation_source,
        "llm_used": any(bool(x.get("llm_used")) for x in items),
        "thinking_used": any(bool(x.get("thinking_used")) for x in items),
        "rag_used": hit_count > 0,
        "rag_hit_count": hit_count,
        "rag_top_score": top_score,
        "rag_sources": sources,
    }


def _analyze_profile_source(
    *,
    profile_id: str,
    source_text: str,
    llm_settings: dict[str, object],
    require_llm: bool = False,
) -> tuple[str, dict[str, object]]:
    text = source_text.strip()
    thinking_used = bool(llm_settings.get("llm_thinking_enabled"))
    if not text:
        if require_llm:
            raise RuntimeError("profile source text is empty")
        return (
            "资料为空，尚未生成画像。",
            _generation_meta(
                generation_source="fallback_empty_source",
                llm_used=False,
                thinking_used=thinking_used,
                rag_meta=None,
            ),
        )
    client = _build_llm_client(
        enabled=bool(llm_settings["llm_enabled"]),
        provider=str(llm_settings["llm_provider"] or ""),
        base_url=str(llm_settings["llm_base_url"] or "") or None,
        model=str(llm_settings["llm_model"] or "") or None,
        api_key=str(llm_settings["llm_api_key"] or "") or None,
        timeout=float(llm_settings["llm_timeout"]),
        insecure_skip_verify=bool(llm_settings["llm_insecure_skip_verify"]),
        thinking_enabled=bool(llm_settings.get("llm_thinking_enabled")),
        system_prompt=_compose_prompt_for_module(llm_settings, "profile", with_knowledge=True),
        **_llm_resilience_kwargs(llm_settings),
    )
    if not client.is_ready():
        if require_llm:
            raise RuntimeError("profile analysis requires LLM, but LLM is not ready")
        return (
            "LLM未就绪，先记录原始资料。\n"
            f"资料摘要：{text[:240]}",
            _generation_meta(
                generation_source="fallback_llm_not_ready",
                llm_used=False,
                thinking_used=thinking_used,
                rag_meta=None,
            ),
        )
    system_prompt, rag_meta = _build_task_system_prompt(
        llm_settings=llm_settings,
        module_key="profile",
        task_instruction=(
            "你正在执行【模块一：主页侧写与破冰】。\n"
            "请基于用户上传资料（文本+截图OCR）输出结构化分析，格式固定为：\n"
            "【视觉冷读】\n"
            "- 观察到的环境/穿搭/兴趣道具/Bio线索（信息不足时明确写“不足”）\n\n"
            "【人格推写】\n"
            "- 性格倾向（可结合MBTI/星座知识库，但必须说明是“推测”）\n"
            "- 沟通风格与风险点\n\n"
            "【定制开场（仅3条）】\n"
            "A. 细节好奇型：...\n"
            "B. 幽默调侃型：...\n"
            "C. 共鸣陈述型：...\n"
            "要求：中文、简洁、直接可用，避免油腻土味。"
        ),
        rag_query=f"{profile_id}\n{text[:3000]}",
        knowledge_limit=4000,
    )
    payload = {
        "model": client.config.model,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": f"profile_id: {profile_id}\n\n资料:\n{text[:12000]}"},
        ],
        "temperature": 0.3,
        "max_tokens": 700,
    }
    payload.update(client._thinking_payload())  # noqa: SLF001
    try:
        response = client._post_chat_completions(payload)  # noqa: SLF001
        return (
            client._extract_content(response),  # noqa: SLF001
            _generation_meta(
                generation_source="llm",
                llm_used=True,
                thinking_used=thinking_used,
                rag_meta=rag_meta,
            ),
        )
    except Exception as exc:
        if require_llm:
            raise RuntimeError(f"profile analysis llm failed: {str(exc)[:220]}") from exc
        return (
            f"画像分析失败，已保存原始资料。\n错误：{str(exc)[:200]}",
            _generation_meta(
                generation_source="fallback_llm_error",
                llm_used=False,
                thinking_used=thinking_used,
                rag_meta=rag_meta,
            ),
        )


def _parse_json_text(text: str) -> object:
    content = (text or "").strip()
    if "```" in content:
        content = content.replace("```json", "").replace("```", "").strip()
    start = content.find("{")
    end = content.rfind("}")
    if start >= 0 and end > start:
        content = content[start : end + 1]
    return json.loads(content)


def _normalize_icebreaker_items(items: list[dict[str, str]], *, max_items: int = 3) -> list[dict[str, str]]:
    result: list[dict[str, str]] = []
    for item in items:
        draft = str(item.get("draft") or "").strip()
        reason = str(item.get("reason") or "").strip()
        if not draft:
            continue
        result.append({"draft": draft[:120], "reason": reason[:240]})
        if len(result) >= max_items:
            break
    return result


def _normalize_reply_suggestion_items(items: list[dict[str, str]], *, max_items: int = 3) -> list[dict[str, str]]:
    result: list[dict[str, str]] = []
    for item in items:
        reply = str(item.get("reply") or item.get("draft") or "").strip()
        reason = str(item.get("reason") or "").strip()
        if not reply:
            continue
        if not reason:
            reason = "延续当前语境，保持自然互动。"
        result.append({"reply": reply[:160], "reason": reason[:280]})
        if len(result) >= max_items:
            break
    return result


def _parse_reply_suggestion_items_blob(value: object, *, max_items: int = 3) -> list[dict[str, str]]:
    if isinstance(value, list):
        raw_items = value
    else:
        text = str(value or "").strip()
        if not text:
            return []
        try:
            payload = json.loads(text)
        except Exception:
            return []
        if isinstance(payload, dict):
            raw_items = payload.get("suggestion_items") or payload.get("suggestions") or []
        elif isinstance(payload, list):
            raw_items = payload
        else:
            raw_items = []
    normalized_input: list[dict[str, str]] = []
    for row in raw_items:
        if isinstance(row, dict):
            normalized_input.append(
                {
                    "reply": str(row.get("reply") or row.get("text") or row.get("draft") or "").strip(),
                    "reason": str(row.get("reason") or "").strip(),
                }
            )
        elif isinstance(row, str):
            normalized_input.append({"reply": row.strip(), "reason": ""})
    return _normalize_reply_suggestion_items(normalized_input, max_items=max_items)


def _fallback_reply_suggestion_items(
    *,
    base_reply: str,
    coach_reason: str,
    user_topic: str | None = None,
) -> list[dict[str, str]]:
    seed = (base_reply or "").strip()
    topic_hint = (user_topic or "").strip()
    items: list[dict[str, str]] = []
    if seed:
        items.append(
            {
                "reply": seed,
                "reason": coach_reason.strip() or "先承接对方信息，维持原有对话方向。",
            }
        )
    if topic_hint:
        items.append(
            {
                "reply": f"这个方向我也想聊，{topic_hint[:60]} 你会更偏哪一种？",
                "reason": "按你的意图推进，同时用提问提升对方参与感。",
            }
        )
    items.extend(
        [
            {
                "reply": "你这句话我记住了，我更好奇你当时是怎么想的？",
                "reason": "从情绪切入，鼓励对方展开细节，避免尬聊。",
            },
            {
                "reply": "哈哈这点挺有画面感，那你一般会怎么做？",
                "reason": "语气轻松，减少压力，同时保留互动节奏。",
            },
        ]
    )
    normalized = _normalize_reply_suggestion_items(items, max_items=3)
    while len(normalized) < 3:
        normalized.append(
            {
                "reply": "这个话题我还挺想继续听你说说。",
                "reason": "兜底版本，保持礼貌和延续性。",
            }
        )
    return normalized[:3]


def _fallback_icebreakers(profile_id: str) -> list[dict[str, str]]:
    return [
        {"draft": f"嗨，我是{profile_id}，看你资料很有意思，最近你最投入的爱好是什么？", "reason": "开放式问题，便于对方多说，降低冷启动尴尬。"},
        {"draft": "你平时更偏向计划型还是随性型？我很好奇你的生活节奏。", "reason": "轻量人格探测，方便后续匹配聊天风格。"},
        {"draft": "如果这周只能选一个放松方式，你会选哪一个？", "reason": "场景化提问，容易产生具体细节和后续话题。"},
    ]


def _pick_fallback_icebreaker(profile_id: str, *, avoid_drafts: list[str]) -> dict[str, str]:
    avoid_norm = {x.strip() for x in avoid_drafts if x.strip()}
    for row in _fallback_icebreakers(profile_id):
        if row["draft"] not in avoid_norm:
            return row
    return _fallback_icebreakers(profile_id)[0]


def _generate_single_icebreaker(
    *,
    profile_id: str,
    source_text: str,
    analysis_text: str,
    llm_settings: dict[str, object],
    avoid_drafts: list[str],
    user_hint: str | None = None,
    require_llm: bool = False,
) -> tuple[dict[str, str], dict[str, object]]:
    thinking_used = bool(llm_settings.get("llm_thinking_enabled"))
    client = _build_llm_client(
        enabled=bool(llm_settings["llm_enabled"]),
        provider=str(llm_settings["llm_provider"] or ""),
        base_url=str(llm_settings["llm_base_url"] or "") or None,
        model=str(llm_settings["llm_model"] or "") or None,
        api_key=str(llm_settings["llm_api_key"] or "") or None,
        timeout=float(llm_settings["llm_timeout"]),
        insecure_skip_verify=bool(llm_settings["llm_insecure_skip_verify"]),
        thinking_enabled=bool(llm_settings.get("llm_thinking_enabled")),
        system_prompt=_compose_prompt_for_module(llm_settings, "profile", with_knowledge=True),
        **_llm_resilience_kwargs(llm_settings),
    )
    if not client.is_ready():
        if require_llm:
            raise RuntimeError("icebreaker generation requires LLM, but LLM is not ready")
        return (
            _pick_fallback_icebreaker(profile_id, avoid_drafts=avoid_drafts),
            _generation_meta(
                generation_source="fallback_llm_not_ready",
                llm_used=False,
                thinking_used=thinking_used,
                rag_meta=None,
            ),
        )
    avoid_text = "\n".join([f"- {x}" for x in avoid_drafts if x.strip()][:10]) or "- (无)"
    hint_section = f"\n\n[用户破冰思路]\n{user_hint.strip()}" if user_hint and user_hint.strip() else ""
    system_prompt, rag_meta = _build_task_system_prompt(
        llm_settings=llm_settings,
        module_key="profile",
        task_instruction=(
            "你是恋爱聊天助手。请基于资料与画像生成1条新的破冰话术，并给推荐理由。"
            "要求中文、自然、不过度油腻、话术不超过35字，且避免重复候选。"
            "只返回JSON，不要额外解释。格式："
            '{"draft":"...","reason":"..."}'
        ),
        rag_query=f"{profile_id}\n{analysis_text[:2400]}\n{source_text[:2400]}\n{user_hint or ''}",
        knowledge_limit=3000,
    )
    payload = {
        "model": client.config.model,
        "messages": [
            {"role": "system", "content": system_prompt},
            {
                "role": "user",
                "content": (
                    f"profile_id: {profile_id}\n\n"
                    f"资料:\n{source_text[:7000]}\n\n"
                    f"画像分析:\n{analysis_text[:5000]}\n\n"
                    f"避免重复:\n{avoid_text}"
                    f"{hint_section}"
                ),
            },
        ],
        "temperature": 0.7,
        "max_tokens": 320,
    }
    payload.update(client._thinking_payload())  # noqa: SLF001
    parse_error: str | None = None
    try:
        response = client._post_chat_completions(payload)  # noqa: SLF001
        content = client._extract_content(response)  # noqa: SLF001
        raw = _parse_json_text(content)
        if isinstance(raw, dict):
            normalized = _normalize_icebreaker_items(
                [
                    {
                        "draft": str(raw.get("draft") or "").strip(),
                        "reason": str(raw.get("reason") or "").strip(),
                    }
                ],
                max_items=1,
            )
            if normalized:
                picked = normalized[0]
                if picked["draft"] not in {x.strip() for x in avoid_drafts if x.strip()}:
                    return (
                        picked,
                        _generation_meta(
                            generation_source="llm",
                            llm_used=True,
                            thinking_used=thinking_used,
                            rag_meta=rag_meta,
                        ),
                    )
                parse_error = "llm output duplicated existing drafts"
            else:
                parse_error = "llm output json missing draft/reason"
        else:
            parse_error = "llm output is not json object"
    except Exception as exc:
        parse_error = str(exc)[:220]
    if require_llm:
        raise RuntimeError(f"icebreaker llm generation failed: {parse_error or 'unknown'}")
    return (
        _pick_fallback_icebreaker(profile_id, avoid_drafts=avoid_drafts),
        _generation_meta(
            generation_source="fallback_llm_error",
            llm_used=False,
            thinking_used=thinking_used,
            rag_meta=rag_meta,
        ),
    )


def _generate_profile_icebreakers(
    *,
    profile_id: str,
    source_text: str,
    analysis_text: str,
    llm_settings: dict[str, object],
    user_hint: str | None = None,
    require_llm: bool = False,
) -> tuple[list[dict[str, str]], dict[str, object]]:
    result: list[dict[str, str]] = []
    result_meta: list[dict[str, object]] = []
    for _ in range(3):
        one, one_meta = _generate_single_icebreaker(
            profile_id=profile_id,
            source_text=source_text,
            analysis_text=analysis_text,
            llm_settings=llm_settings,
            avoid_drafts=[x["draft"] for x in result],
            user_hint=user_hint,
            require_llm=require_llm,
        )
        result.append(one)
        result_meta.append(one_meta)
    normalized = _normalize_icebreaker_items(result, max_items=3)
    if len(normalized) >= 3:
        return normalized, _merge_generation_meta(result_meta)
    if require_llm:
        raise RuntimeError("icebreaker generation requires 3 llm outputs, but got fewer")
    return (
        _fallback_icebreakers(profile_id),
        _generation_meta(
            generation_source="fallback_insufficient_items",
            llm_used=False,
            thinking_used=bool(llm_settings.get("llm_thinking_enabled")),
            rag_meta=None,
        ),
    )


def _build_profile_context_text(sessions: _SessionStoreLike, profile_id: str, *, limit_turns: int = 20) -> str:
    dossier = sessions.get_profile_dossier(contact_key=profile_id) or {}
    turns = sessions.list_recent_turn_dicts(contact_key=profile_id, limit=limit_turns)
    lines: list[str] = []
    # 加入用户自身画像（若存在），让每次生成都考虑“我是谁/偏好什么”
    try:
        self_profile_path = Path("config/self_profile.json")
        if self_profile_path.exists():
            raw = json.loads(self_profile_path.read_text(encoding="utf-8"))
            self_analysis = str(raw.get("analysis_text") or "").strip()
            if self_analysis:
                lines.append(f"My Profile Analysis:\n{self_analysis[:1200]}")
    except Exception:
        pass
    if dossier:
        # 结构化画像字段（优先展示，精简 token）
        structured_parts: list[str] = []
        personality = str(dossier.get("personality_tags") or "").strip()
        interests = str(dossier.get("interest_tags") or "").strip()
        comm_style = str(dossier.get("comm_style") or "").strip()
        risk_notes = str(dossier.get("risk_notes") or "").strip()
        suggested_strategy = str(dossier.get("suggested_strategy") or "").strip()
        if personality:
            structured_parts.append(f"性格标签: {personality}")
        if interests:
            structured_parts.append(f"兴趣标签: {interests}")
        if comm_style:
            structured_parts.append(f"沟通风格: {comm_style}")
        if risk_notes:
            structured_parts.append(f"风险提示: {risk_notes}")
        if suggested_strategy:
            structured_parts.append(f"建议策略: {suggested_strategy}")
        if structured_parts:
            lines.append("[结构化画像]\n" + "\n".join(structured_parts))
        # 文字分析（截短以节省 token）
        analysis = str(dossier.get("analysis_text") or "").strip()
        if analysis:
            lines.append(f"Profile Analysis:\n{analysis[:2000]}")
    if turns:
        history_lines: list[str] = []
        for t in reversed(turns[-limit_turns:]):
            incoming = str(t.get("incoming_text") or "").strip()
            suggested = str(t.get("suggested_reply") or "").strip()
            status = str(t.get("approval_status") or "pending")
            if incoming:
                history_lines.append(f"[User] {incoming}")
            if suggested:
                history_lines.append(f"[AI/{status}] {suggested}")
        lines.append("Recent Conversation Memory:\n" + "\n".join(history_lines[-60:]))
    text = "\n\n".join([x for x in lines if x.strip()]).strip()
    return text[:8000]


def _require_profile_ready(sessions: _SessionStoreLike, profile_id: str) -> None:
    if not sessions.is_profile_ready(contact_key=profile_id):
        raise HTTPException(
            status_code=400,
            detail="profile dossier is not ready; please complete manual dossier build first",
        )


def _knowledge_dir() -> Path:
    return Path("config/knowledge")


def _safe_profile_segment(profile_id: str) -> str:
    safe = re.sub(r"[^A-Za-z0-9._-]+", "_", (profile_id or "").strip())
    safe = safe.strip("._")
    return safe or "unknown"


def _profile_upload_root() -> Path:
    return Path("data/profile_uploads")


def _profile_upload_dir(profile_id: str) -> Path:
    return _profile_upload_root() / _safe_profile_segment(profile_id)


def _profile_image_url(profile_id: str, filename: str) -> str:
    return (
        f"/profiles/{quote(str(profile_id).strip())}/images/"
        f"{quote(str(filename).strip())}"
    )


def _collect_profile_images(profile_id: str) -> list[dict[str, object]]:
    d = _profile_upload_dir(profile_id)
    if not d.exists() or not d.is_dir():
        return []
    items: list[dict[str, object]] = []
    for p in sorted(d.glob("*"), key=lambda x: x.stat().st_mtime, reverse=True):
        if not p.is_file():
            continue
        ext = p.suffix.lower()
        if ext not in {".jpg", ".jpeg", ".png", ".webp", ".bmp"}:
            continue
        st = p.stat()
        items.append(
            {
                "filename": p.name,
                "size": int(st.st_size),
                "updated_at": datetime.fromtimestamp(st.st_mtime, tz=UTC).isoformat(),
                "url": _profile_image_url(profile_id, p.name),
            }
        )
    return items


def _knowledge_manifest_path() -> Path:
    return _knowledge_dir() / "manifest.json"


def _list_knowledge_items() -> list[dict[str, object]]:
    path = _knowledge_manifest_path()
    if not path.exists():
        return []
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return []
    if not isinstance(payload, list):
        return []
    result: list[dict[str, object]] = []
    for row in payload:
        if isinstance(row, dict) and isinstance(row.get("id"), str):
            result.append(row)
    return result


def _save_knowledge_items(items: list[dict[str, object]]) -> None:
    path = _knowledge_manifest_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8")


def _load_knowledge_text(limit_chars: int = 12000) -> str:
    items = _list_knowledge_items()
    if not items:
        return ""
    chunks: list[str] = []
    for item in items[-20:]:
        filename = str(item.get("filename") or "")
        if not filename:
            continue
        path = _knowledge_dir() / filename
        if not path.exists():
            continue
        try:
            text = path.read_text(encoding="utf-8", errors="ignore").strip()
        except Exception:
            continue
        if not text:
            continue
        chunks.append(f"[{item.get('title') or filename}]\n{text}")
    joined = "\n\n".join(chunks).strip()
    if len(joined) > limit_chars:
        return joined[-limit_chars:]
    return joined


def _crop_image_bytes(image_bytes: bytes, roi: tuple[int, int, int, int] | None) -> bytes:
    if roi is None:
        return image_bytes
    try:
        from PIL import Image
    except Exception as exc:
        raise RuntimeError("Pillow is required for ROI cropping") from exc
    x, y, w, h = roi
    image = Image.open(BytesIO(image_bytes)).convert("RGB")
    left = max(0, x)
    top = max(0, y)
    right = min(image.width, x + w)
    bottom = min(image.height, y + h)
    if right <= left or bottom <= top:
        raise RuntimeError("roi is outside image bounds")
    cropped = image.crop((left, top, right, bottom))
    output = BytesIO()
    cropped.save(output, format="PNG")
    return output.getvalue()


def _build_ocr_state_with_provider(
    *,
    image_bytes: bytes,
    roi: tuple[int, int, int, int] | None,
    ocr_lang: str,
    ocr_provider: str,
    vision_provider: str,
    vision_base_url: str | None,
    vision_model: str | None,
    vision_api_key: str | None,
    vision_timeout: float,
    vision_insecure_skip_verify: bool,
) -> UIState:
    provider = (ocr_provider or "paddle").strip().lower()
    logger.info(
        "ocr-build provider=%s vision_model=%s vision_base=%s roi=%s",
        provider,
        vision_model or "(none)",
        (vision_base_url or "(none)")[:80],
        roi,
    )
    if provider == "paddle":
        adapter = AndroidScreenAdapter(
            ocr=PaddleOCRService(lang=ocr_lang),
            screen_source=_BytesScreenSource(image_bytes),
            roi=roi,
        )
        return adapter.read_state()
    if provider in {"glm_ocr", "vision"}:
        models_to_try = [vision_model] if vision_model else []
        if vision_model and vision_model.endswith("-flash"):
            models_to_try.append(vision_model.removesuffix("-flash"))
        if not models_to_try:
            models_to_try = ["glm-4.6v"]

        last_error: Exception | None = None
        cropped = _crop_image_bytes(image_bytes, roi)
        for candidate_model in models_to_try:
            try:
                client = _build_llm_client(
                    enabled=True,
                    provider=vision_provider,
                    base_url=vision_base_url,
                    model=candidate_model,
                    api_key=vision_api_key,
                    timeout=vision_timeout,
                    insecure_skip_verify=vision_insecure_skip_verify,
                )
                if not client.is_ready():
                    raise RuntimeError("vision ocr config incomplete: require model and api_key")
                raw_text = client.extract_text_from_image(
                    image_bytes=cropped,
                    language_hint=ocr_lang,
                )
                messages = [line.strip() for line in raw_text.splitlines() if line.strip()]
                return UIState(
                    platform="vision_ocr",
                    contact_id=None,
                    contact_name=None,
                    visible_messages=messages,
                    raw_text=raw_text,
                )
            except Exception as exc:
                last_error = exc
                if "unsupported_model" not in str(exc):
                    break
        raise RuntimeError(str(last_error)[:320] if last_error else "vision ocr failed")
    raise RuntimeError(f"unsupported ocr_provider: {ocr_provider}")


_poll_stop_event = threading.Event()
_poll_state: dict[str, object] = {
    "running": False,
    "package_name": None,
    "profile_id": None,
    "interval_seconds": 10,
    "last_trigger_at": None,
    "last_message": None,
    "total_triggers": 0,
}
_poll_thread: threading.Thread | None = None
_last_seen_message: str | None = None


def create_app(
    *,
    db_path: Path | None = None,
    storage_backend: str | None = None,
    guide_dir: Path = Path("config/learning_guides"),
    roi_config_path: Path = Path("config/roi_profiles.json"),
    android_settings_path: Path | None = None,
) -> FastAPI:
    app = FastAPI(title="Social Assistant Approval API", version="0.1.0")

    sessions = create_session_store(db_path=db_path, backend=storage_backend)
    guide_service = LearningGuideService(guide_dir=guide_dir)
    if android_settings_path is None:
        if db_path is not None:
            android_settings_path = db_path.parent / "android_watch.json"
        else:
            android_settings_path = Path("config/android_watch.json")

    @app.get("/healthz")
    def healthz() -> dict[str, str]:
        return {"status": "ok"}

    def load_roi_config() -> dict[str, dict[str, int]]:
        if not roi_config_path.exists():
            return {}
        try:
            payload = json.loads(roi_config_path.read_text(encoding="utf-8"))
        except Exception:
            return {}
        if not isinstance(payload, dict):
            return {}
        result: dict[str, dict[str, int]] = {}
        for key, value in payload.items():
            if not isinstance(key, str) or not isinstance(value, dict):
                continue
            try:
                x = int(value["x"])
                y = int(value["y"])
                w = int(value["w"])
                h = int(value["h"])
            except Exception:
                continue
            if w <= 0 or h <= 0 or x < 0 or y < 0:
                continue
            result[key] = {"x": x, "y": y, "w": w, "h": h}
        return result

    def save_roi_config(data: dict[str, dict[str, int]]) -> None:
        roi_config_path.parent.mkdir(parents=True, exist_ok=True)
        roi_config_path.write_text(
            json.dumps(data, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    def load_android_settings() -> dict[str, object]:
        defaults = _default_android_settings()
        path = android_settings_path or Path("config/android_watch.json")
        if not path.exists():
            return defaults
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            return defaults
        if not isinstance(payload, dict):
            return defaults
        merged = dict(defaults)
        for key in defaults:
            if key in payload:
                merged[key] = payload[key]
        packages = merged.get("watch_packages")
        if not isinstance(packages, list):
            merged["watch_packages"] = defaults["watch_packages"]
        else:
            merged["watch_packages"] = [
                str(x).strip()
                for x in packages
                if isinstance(x, str) and str(x).strip()
            ]
        merged["approval_mode"] = _parse_approval_mode(str(merged.get("approval_mode") or "A"))
        merged["mode_b_auto_send_enabled"] = bool(merged.get("mode_b_auto_send_enabled"))
        merged["poll_interval_seconds"] = int(merged.get("poll_interval_seconds") or 60)
        merged["auto_fill_on_trigger"] = bool(merged.get("auto_fill_on_trigger"))
        merged["dry_run"] = bool(merged.get("dry_run"))
        merged["use_adb_keyboard"] = bool(merged.get("use_adb_keyboard"))
        merged["adb_path"] = str(merged.get("adb_path") or "adb").strip() or "adb"
        merged["adbk_ime_id"] = str(merged.get("adbk_ime_id") or "com.android.adbkeyboard/.AdbIME").strip() or "com.android.adbkeyboard/.AdbIME"
        return merged

    def save_android_settings(cfg: dict[str, object]) -> None:
        path = android_settings_path or Path("config/android_watch.json")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")

    def _cleanup_stale_pending(*, contact_key: str | None) -> int:
        fn = getattr(sessions, "cleanup_stale_pending_turns", None)
        if not callable(fn):
            return 0
        try:
            return int(fn(contact_key=contact_key))
        except Exception as exc:
            logger.warning(
                "cleanup stale pending failed scope=%s: %s",
                contact_key,
                str(exc)[:220],
            )
            return 0

    def _history_rows(limit: int) -> list[dict[str, object]]:
        if not hasattr(sessions, "_connect"):
            return []
        with sessions._connect() as conn:  # type: ignore[attr-defined]
            rows = conn.execute(
                """
                SELECT id, contact_key, incoming_text, suggested_reply, suggestion_items_json, strategy_tag,
                       generation_source, rag_used, rag_hit_count, rag_top_score, rag_sources,
                       approval_status, approved_reply, approved_at, timestamp
                FROM conversation_turns
                ORDER BY id DESC
                LIMIT ?
                """,
                (max(1, int(limit)),),
            ).fetchall()
        return [_row_to_dict(row) for row in rows]

    def _feedback_rows_by_turn(turn_id: int) -> list[dict[str, object]]:
        if not hasattr(sessions, "_connect"):
            return []
        with sessions._connect() as conn:  # type: ignore[attr-defined]
            cols_raw = conn.execute("PRAGMA table_info(feedback_events)").fetchall()
            cols: set[str] = set()
            for row in cols_raw:
                rowd = _row_to_dict(row)
                if "name" in rowd:
                    cols.add(str(rowd["name"]))
                elif 1 in rowd:
                    cols.add(str(rowd[1]))
            opt_cols = ["turn_id", "rating", "user_score", "auto_score", "effect_score", "note"]
            select_cols = ["id", "contact_key", "feedback", "timestamp"]
            select_cols.extend([c for c in opt_cols if c in cols])
            rows = conn.execute(
                f"""
                SELECT {", ".join(select_cols)}
                FROM feedback_events
                WHERE turn_id = ?
                ORDER BY id DESC
                """,
                (int(turn_id),),
            ).fetchall()
        return [_row_to_dict(row) for row in rows]

    def decode_image_bytes(image_base64: str) -> bytes:
        raw = image_base64.strip()
        if "," in raw and raw.lower().startswith("data:"):
            raw = raw.split(",", 1)[1]
        try:
            return base64.b64decode(raw, validate=True)
        except Exception as exc:
            raise HTTPException(status_code=400, detail="invalid image_base64 payload") from exc

    @app.get("/console", response_class=HTMLResponse)
    def console() -> str:
        page = Path(__file__).resolve().parent.parent / "ui" / "approvals.html"
        if not page.exists():
            raise HTTPException(status_code=404, detail="console page not found")
        return page.read_text(encoding="utf-8")

    @app.get("/admin/llm", response_class=HTMLResponse)
    def llm_admin() -> str:
        page = Path(__file__).resolve().parent.parent / "ui" / "llm_admin.html"
        if not page.exists():
            raise HTTPException(status_code=404, detail="llm admin page not found")
        return page.read_text(encoding="utf-8")

    @app.get("/admin/settings", response_class=HTMLResponse)
    def settings_admin() -> str:
        page = Path(__file__).resolve().parent.parent / "ui" / "llm_admin.html"
        if not page.exists():
            raise HTTPException(status_code=404, detail="settings page not found")
        return page.read_text(encoding="utf-8")

    @app.get("/settings")
    def get_android_settings() -> dict[str, object]:
        return load_android_settings()

    @app.put("/settings")
    def put_android_settings(payload: AndroidSettingsRequest) -> dict[str, object]:
        cfg = load_android_settings()
        if payload.watch_packages is not None:
            cfg["watch_packages"] = [
                str(x).strip()
                for x in payload.watch_packages
                if isinstance(x, str) and str(x).strip()
            ]
        if payload.approval_mode is not None:
            try:
                mode = _parse_approval_mode(payload.approval_mode, strict=True)
            except ValueError:
                raise HTTPException(status_code=400, detail="approval_mode must be A or B")
            cfg["approval_mode"] = mode
        if payload.mode_b_auto_send_enabled is not None:
            cfg["mode_b_auto_send_enabled"] = bool(payload.mode_b_auto_send_enabled)
        if payload.poll_interval_seconds is not None:
            cfg["poll_interval_seconds"] = int(payload.poll_interval_seconds)
        if payload.auto_fill_on_trigger is not None:
            cfg["auto_fill_on_trigger"] = bool(payload.auto_fill_on_trigger)
        if payload.dry_run is not None:
            cfg["dry_run"] = bool(payload.dry_run)
        if payload.use_adb_keyboard is not None:
            cfg["use_adb_keyboard"] = bool(payload.use_adb_keyboard)
        if payload.adb_path is not None:
            cfg["adb_path"] = str(payload.adb_path).strip() or "adb"
        if payload.adbk_ime_id is not None:
            cfg["adbk_ime_id"] = str(payload.adbk_ime_id).strip() or "com.android.adbkeyboard/.AdbIME"
        save_android_settings(cfg)
        return {"saved": True, **cfg}

    @app.post("/watch/trigger")
    def watch_trigger(payload: WatchTriggerRequest) -> dict[str, object]:
        cfg = load_android_settings()
        approval_mode = _parse_approval_mode(str(cfg.get("approval_mode") or "A"))
        mode_b_auto_send_enabled = bool(cfg.get("mode_b_auto_send_enabled"))
        package_name = payload.package_name.strip()
        if not package_name:
            raise HTTPException(status_code=400, detail="package_name cannot be empty")

        watch_packages = {
            str(x).strip()
            for x in (cfg.get("watch_packages") or [])
            if isinstance(x, str) and str(x).strip()
        }
        if watch_packages and package_name not in watch_packages:
            raise HTTPException(status_code=400, detail=f"package not allowed: {package_name}")

        profile_hint = (
            (payload.profile_id or "").strip()
            or (payload.debug_contact_id or "").strip()
            or (payload.debug_contact_name or "").strip()
            or (payload.notification_title or "").strip()
        )
        if not profile_hint:
            profile_hint = "android_unknown"

        if payload.debug_raw_text is not None or payload.debug_visible_messages is not None:
            visible_messages = [x.strip() for x in (payload.debug_visible_messages or []) if isinstance(x, str) and x.strip()]
            raw_text = (payload.debug_raw_text or "").strip()
            if not raw_text:
                raw_text = "\n".join(visible_messages)
            state = UIState(
                platform="android_debug",
                contact_id=profile_hint,
                contact_name=profile_hint,
                visible_messages=visible_messages,
                raw_text=raw_text,
                latest_message=(payload.debug_latest_message or "").strip() or None,
                latest_speaker=_normalize_speaker(payload.debug_latest_speaker),
            )
        else:
            vision_settings = _resolve_vision_settings(
                ocr_provider=None,
                vision_provider=None,
                vision_base_url=None,
                vision_model=None,
                vision_api_key=None,
                vision_timeout=None,
                vision_insecure_skip_verify=None,
            )
            vision_client = _build_llm_client(
                enabled=True,
                provider=str(vision_settings["vision_provider"] or ""),
                base_url=str(vision_settings["vision_base_url"] or "") or None,
                model=str(vision_settings["vision_model"] or "") or None,
                api_key=str(vision_settings["vision_api_key"] or "") or None,
                timeout=float(vision_settings["vision_timeout"]),
                insecure_skip_verify=bool(vision_settings["vision_insecure_skip_verify"]),
            )
            watcher = AndroidWatcher(
                adb_path=str(cfg.get("adb_path") or "adb"),
                use_adb_keyboard=bool(cfg.get("use_adb_keyboard")),
                adbk_ime_id=str(cfg.get("adbk_ime_id") or "com.android.adbkeyboard/.AdbIME"),
                vision_client=vision_client,
            )
            try:
                state = watcher.read_state(
                    package_name=package_name,
                    profile_id=profile_hint,
                    profile_name=profile_hint,
                    language_hint="zh",
                )
            except Exception as exc:
                raise HTTPException(status_code=400, detail=f"watch trigger read state failed: {str(exc)[:260]}") from exc

        profile_id = (payload.profile_id or "").strip() or (state.contact_id or "").strip() or (state.contact_name or "").strip() or profile_hint
        sessions.upsert_contact(contact_key=profile_id, contact_name=profile_id)
        state.contact_id = profile_id
        state.contact_name = profile_id

        raw_text = (state.raw_text or "").strip() or "\n".join(state.visible_messages).strip()
        if not raw_text:
            raise HTTPException(status_code=400, detail="empty chat text from watcher")
        latest_message = (state.latest_message or "").strip() or _extract_last_visible_line(raw_text)
        latest_speaker = _normalize_speaker(state.latest_speaker)
        if not latest_message:
            latest_message = _extract_last_visible_line(raw_text)
        # If speaker is still unknown (e.g. debug_raw_text without debug_latest_speaker),
        # try to infer it from the raw_text using line prefixes like [other]: or [对方]:
        if latest_speaker == "unknown" and raw_text:
            _inferred_msg, _inferred_spk = _infer_latest_message_heuristic(raw_text)
            if _inferred_spk != "unknown":
                latest_speaker = _inferred_spk
                if not latest_message or latest_message == _extract_last_visible_line(raw_text):
                    latest_message = _inferred_msg or latest_message

        # Ensure mobile App can always read dossier + 3 icebreakers for this profile.
        dossier_bootstrap_required = False
        try:
            dossier = sessions.get_profile_dossier(contact_key=profile_id) or {}
            has_analysis = bool(str(dossier.get("analysis_text") or "").strip())
            has_icebreakers = bool((dossier.get("icebreakers") or []))
            if not has_analysis or not has_icebreakers:
                dossier_bootstrap_required = True
                llm_settings = _resolve_llm_settings(
                    llm_enabled=None,
                    llm_provider=None,
                    llm_base_url=None,
                    llm_model=None,
                    llm_api_key=None,
                    llm_timeout=None,
                    llm_insecure_skip_verify=None,
                    llm_system_prompt=None,
                )
                source_seed = str(dossier.get("source_text") or "").strip() or raw_text[:8000]
                analysis = str(dossier.get("analysis_text") or "").strip()
                analysis_meta: dict[str, object] | None = None
                if not analysis:
                    analysis, analysis_meta = _analyze_profile_source(
                        profile_id=profile_id,
                        source_text=source_seed,
                        llm_settings=llm_settings,
                        require_llm=True,
                    )
                icebreakers = list(dossier.get("icebreakers") or [])
                icebreaker_meta: dict[str, object] | None = None
                if not icebreakers:
                    icebreakers, icebreaker_meta = _generate_profile_icebreakers(
                        profile_id=profile_id,
                        source_text=source_seed,
                        analysis_text=analysis,
                        llm_settings=llm_settings,
                        require_llm=True,
                    )
                sessions.upsert_profile_dossier(
                    contact_key=profile_id,
                    display_name=profile_id,
                    source_text=source_seed,
                    analysis_text=analysis,
                    icebreaker_items=icebreakers,
                    status="ready",
                    analysis_meta=analysis_meta,
                    icebreaker_meta=icebreaker_meta,
                )
        except Exception as exc:
            logger.warning("watch trigger dossier ensure failed for %s: %s", profile_id, str(exc)[:220])
            if dossier_bootstrap_required:
                raise HTTPException(status_code=503, detail=f"profile dossier generation requires LLM: {str(exc)[:220]}") from exc

        def _sync_manual_sent_from_ocr(speaker: str, message: str) -> tuple[bool, int | None, str | None]:
            spk = str(speaker or "").strip().lower()
            if spk not in {"self", "system", "self_inferred"}:
                return False, None, None
            final_reply = _strip_chat_speaker_prefix(message)
            if not final_reply:
                return False, None, None
            pending = sessions.list_pending_approvals(contact_key=profile_id, limit=1)
            if not pending:
                return False, None, None
            turn_id = int(pending[0]["turn_id"])
            ai_draft = str(pending[0].get("suggested_reply") or "")
            try:
                sessions.approve_turn_by_id(
                    turn_id=turn_id,
                    contact_key=profile_id,
                    final_reply=final_reply,
                    ai_draft_override=ai_draft or None,
                )
                sessions.record_approved_edit(
                    contact_key=profile_id,
                    ai_draft=ai_draft,
                    final_reply=final_reply,
                )
                samples = sessions.recent_approved_edits(profile_id, limit=20)
                guide_service.apply_learning(profile_id, samples)
                return True, turn_id, final_reply
            except Exception as exc:
                logger.warning("watch trigger manual-send sync failed: %s", str(exc)[:220])
                return False, turn_id, None

        notification_text = (payload.notification_text or "").strip()
        if notification_text and latest_speaker in {"unknown", "self", "system"}:
            # Notification trigger strongly implies a new inbound message from the contact.
            latest_message = notification_text
            latest_speaker = "other"

        if payload.switch_trigger and latest_speaker != "other":
            synced, synced_turn_id, synced_reply = _sync_manual_sent_from_ocr(latest_speaker, latest_message)
            return {
                "ok": True,
                "approval_mode": approval_mode,
                "mode_b_auto_send_enabled": mode_b_auto_send_enabled,
                "profile_id": profile_id,
                "skipped": True,
                "skip_reason": "profile_switch_no_unread",
                "latest_message": latest_message,
                "latest_speaker": latest_speaker,
                "fill_attempted": False,
                "fill_success": False,
                "send_attempted": False,
                "send_success": False,
                "synced_manual_send": synced,
                "synced_turn_id": synced_turn_id,
                "synced_final_reply": synced_reply,
            }

        if not payload.force_generate and latest_speaker == "unknown":
            has_labeled = bool(re.search(r"^\[对方\]\s*[::：]", raw_text, re.MULTILINE))
            last_line_is_other = bool(re.match(r"^\[对方\]\s*[::：]", latest_message or ""))
            if has_labeled and not last_line_is_other:
                _sync_msg, _sync_spk = _infer_latest_message_heuristic(raw_text)
                inferred_speaker = "self_inferred" if _sync_spk in {"self", "system"} else "self_inferred"
                sync_text = _sync_msg or latest_message
                synced, synced_turn_id, synced_reply = _sync_manual_sent_from_ocr(inferred_speaker, sync_text)
                return {
                    "ok": True,
                    "approval_mode": approval_mode,
                    "mode_b_auto_send_enabled": mode_b_auto_send_enabled,
                    "profile_id": profile_id,
                    "skipped": True,
                    "skip_reason": "latest_message_not_from_other",
                    "latest_message": latest_message,
                    "latest_speaker": "self_inferred",
                    "fill_attempted": False,
                    "fill_success": False,
                    "send_attempted": False,
                    "send_success": False,
                    "synced_manual_send": synced,
                    "synced_turn_id": synced_turn_id,
                    "synced_final_reply": synced_reply,
                }
        if latest_speaker in {"self", "system"} and not payload.force_generate:
            synced, synced_turn_id, synced_reply = _sync_manual_sent_from_ocr(latest_speaker, latest_message)
            return {
                "ok": True,
                "approval_mode": approval_mode,
                "mode_b_auto_send_enabled": mode_b_auto_send_enabled,
                "profile_id": profile_id,
                "skipped": True,
                "skip_reason": "latest_message_not_from_other",
                "latest_message": latest_message,
                "latest_speaker": latest_speaker,
                "fill_attempted": False,
                "fill_success": False,
                "send_attempted": False,
                "send_success": False,
                "synced_manual_send": synced,
                "synced_turn_id": synced_turn_id,
                "synced_final_reply": synced_reply,
            }

        last_incoming = sessions.latest_incoming_text(profile_id)
        if not payload.force_generate and _should_skip_duplicate(last_incoming, raw_text):
            # Same text as last turn — but if latest_speaker is "other" and there's a pending
            # draft, retry fill so the user sees it (conversation not yet replied to).
            _dup_pending = sessions.list_pending_approvals(contact_key=profile_id, limit=1) if latest_speaker == "other" else []
            _dup_turn_id = int(_dup_pending[0]["turn_id"]) if _dup_pending else None
            _dup_suggestion_items = _normalize_reply_suggestion_items(
                list(_dup_pending[0].get("suggestion_items") or []),
                max_items=3,
            ) if _dup_pending else []
            if _dup_pending and not _dup_suggestion_items:
                _dup_reply_seed = str(_dup_pending[0].get("suggested_reply") or "").strip()
                if _dup_reply_seed:
                    _dup_suggestion_items = _fallback_reply_suggestion_items(
                        base_reply=_dup_reply_seed,
                        coach_reason="沿用当前待审批草稿。",
                    )
            _dup_drafts = [str(x.get("reply") or "").strip() for x in _dup_suggestion_items if str(x.get("reply") or "").strip()]
            _dup_fill_attempted = False
            _dup_fill_success = False
            _dup_fill_error: str | None = None
            if _dup_pending:
                _dup_reply = str(_dup_pending[0]["suggested_reply"])
                _dup_should_fill = _should_autofill_on_watch(
                    approval_mode=approval_mode,
                    mode_b_auto_send_enabled=mode_b_auto_send_enabled,
                    auto_fill_requested=(
                        bool(payload.auto_fill)
                        if payload.auto_fill is not None
                        else bool(cfg.get("auto_fill_on_trigger"))
                    ),
                    dry_run=bool(cfg.get("dry_run")),
                )
                if _dup_should_fill and _dup_reply.strip():
                    try:
                        _dup_w = AndroidWatcher(
                            adb_path=str(cfg.get("adb_path") or "adb"),
                            use_adb_keyboard=bool(cfg.get("use_adb_keyboard")),
                            adbk_ime_id=str(cfg.get("adbk_ime_id") or "com.android.adbkeyboard/.AdbIME"),
                            vision_client=None,
                        )
                        if not _dup_w.is_package_foreground(package_name):
                            _dup_fill_error = "target_app_not_foreground"
                        else:
                            _dup_fill_attempted = True
                            _dup_fill_success = _dup_w.fill_input(_dup_reply)
                    except Exception as _exc:
                        _dup_fill_error = str(_exc)[:220]
                        logger.warning("watch trigger dup-fill failed: %s", _dup_fill_error)
            return {
                "ok": True,
                "approval_mode": approval_mode,
                "mode_b_auto_send_enabled": mode_b_auto_send_enabled,
                "profile_id": profile_id,
                "skipped": True,
                "skip_reason": "same_visible_text_as_last_turn",
                "latest_message": latest_message,
                "latest_speaker": latest_speaker,
                "turn_id": _dup_turn_id,
                "suggestion_items": _dup_suggestion_items,
                "drafts": _dup_drafts,
                "fill_attempted": _dup_fill_attempted,
                "fill_success": _dup_fill_success,
                "fill_error": _dup_fill_error,
                "send_attempted": False,
                "send_success": False,
            }
        if not payload.force_generate:
            existing_pending = sessions.list_pending_approvals(contact_key=profile_id, limit=1)
            if existing_pending:
                # In Mode-B auto-send flow we should not block on stale pending drafts.
                if approval_mode == "B" and mode_b_auto_send_enabled:
                    existing_pending = []
                else:
                    # Pending draft exists — retry fill so user sees it in the input box
                    _pending_reply = str(existing_pending[0]["suggested_reply"])
                    _pending_turn_id = int(existing_pending[0]["turn_id"])
                    _pending_suggestion_items = _normalize_reply_suggestion_items(
                        list(existing_pending[0].get("suggestion_items") or []),
                        max_items=3,
                    )
                    if not _pending_suggestion_items and _pending_reply.strip():
                        _pending_suggestion_items = _fallback_reply_suggestion_items(
                            base_reply=_pending_reply,
                            coach_reason="沿用当前待审批草稿。",
                        )
                    _pf_attempted = False
                    _pf_success = False
                    _pf_error: str | None = None
                    _should_fill = _should_autofill_on_watch(
                        approval_mode=approval_mode,
                        mode_b_auto_send_enabled=mode_b_auto_send_enabled,
                        auto_fill_requested=(
                            bool(payload.auto_fill)
                            if payload.auto_fill is not None
                            else bool(cfg.get("auto_fill_on_trigger"))
                        ),
                        dry_run=bool(cfg.get("dry_run")),
                    )
                    if _should_fill and _pending_reply.strip():
                        try:
                            _fill_w = AndroidWatcher(
                                adb_path=str(cfg.get("adb_path") or "adb"),
                                use_adb_keyboard=bool(cfg.get("use_adb_keyboard")),
                                adbk_ime_id=str(cfg.get("adbk_ime_id") or "com.android.adbkeyboard/.AdbIME"),
                                vision_client=None,
                            )
                            if not _fill_w.is_package_foreground(package_name):
                                _pf_error = "target_app_not_foreground"
                            else:
                                _pf_attempted = True
                                _pf_success = _fill_w.fill_input(_pending_reply)
                        except Exception as _exc:
                            _pf_error = str(_exc)[:220]
                            logger.warning("watch trigger pending-fill failed: %s", _pf_error)
                    return {
                        "ok": True,
                        "approval_mode": approval_mode,
                        "mode_b_auto_send_enabled": mode_b_auto_send_enabled,
                        "profile_id": profile_id,
                        "skipped": True,
                        "skip_reason": "pending_reply_exists",
                        "turn_id": _pending_turn_id,
                        "suggested_reply": _pending_reply,
                        "suggestion_items": _pending_suggestion_items,
                        "drafts": [str(x.get("reply") or "").strip() for x in _pending_suggestion_items if str(x.get("reply") or "").strip()],
                        "fill_attempted": _pf_attempted,
                        "fill_success": _pf_success,
                        "fill_error": _pf_error,
                        "send_attempted": False,
                        "send_success": False,
                    }

        llm_settings = _resolve_llm_settings(
            llm_enabled=None,
            llm_provider=None,
            llm_base_url=None,
            llm_model=None,
            llm_api_key=None,
            llm_timeout=None,
            llm_insecure_skip_verify=None,
            llm_system_prompt=None,
        )
        router = StrategyRouter.from_json_file(Path("config/strategy_routes.json"))

        def _approval_stats(pid: str) -> dict[str, int]:
            counts = sessions.approval_status_counts(contact_key=pid)
            approved = int(counts.get("approved", 0))
            rejected = int(counts.get("rejected", 0))
            recent = sessions.list_recent_turn_dicts(contact_key=pid, limit=10)
            consecutive = 0
            for t in reversed(recent):
                if str(t.get("approval_status") or "") == "rejected":
                    consecutive += 1
                else:
                    break
            return {"approved": approved, "rejected": rejected, "consecutive_rejects": consecutive}

        orchestrator = ReplyOrchestrator(
            adapter=_NullAdapter(),
            strategy=StrategyEngine(
                router=router,
                llm_client=_build_llm_client(
                    enabled=bool(llm_settings["llm_enabled"]),
                    provider=str(llm_settings["llm_provider"] or ""),
                    base_url=str(llm_settings["llm_base_url"] or "") or None,
                    model=str(llm_settings["llm_model"] or "") or None,
                    api_key=str(llm_settings["llm_api_key"] or "") or None,
                    timeout=float(llm_settings["llm_timeout"]),
                    insecure_skip_verify=bool(llm_settings["llm_insecure_skip_verify"]),
        thinking_enabled=bool(llm_settings.get("llm_thinking_enabled")),
                    system_prompt=_compose_prompt_for_module(llm_settings, "reply", with_knowledge=True),
                    **_llm_resilience_kwargs(llm_settings),
                ),
                guide_lookup=guide_service.read_text,
                context_lookup=lambda pid: _build_profile_context_text(sessions, pid),
                dossier_lookup=lambda pid: sessions.get_profile_dossier(contact_key=pid),
                approval_stats_lookup=_approval_stats,
                rag_api_key=str(llm_settings["llm_api_key"] or "") or None,
                rag_base_url=str(llm_settings["llm_base_url"] or "") or None,
            ),
            approvals=ApprovalGate(require_manual_approval=True),
            sessions=sessions,
        )
        result = orchestrator.run_once_from_state(state, approved=False, auto_send=False)
        pending = sessions.list_pending_approvals(contact_key=profile_id, limit=1)
        turn_id = int(pending[0]["turn_id"]) if pending else None
        suggested_reply = str(pending[0]["suggested_reply"]) if pending else str(result.get("reply") or "")
        suggestion_items = _normalize_reply_suggestion_items(
            list((pending[0].get("suggestion_items") if pending else result.get("suggestion_items")) or []),
            max_items=3,
        )
        if not suggestion_items and suggested_reply.strip():
            suggestion_items = _fallback_reply_suggestion_items(
                base_reply=suggested_reply,
                coach_reason="基于当前对话生成的备选回复。",
            )
        drafts = [str(x.get("reply") or "").strip() for x in suggestion_items if str(x.get("reply") or "").strip()]

        fill_attempted = False
        fill_success = False
        fill_error: str | None = None
        send_attempted = False
        send_success = False
        send_error: str | None = None

        should_fill = _should_autofill_on_watch(
            approval_mode=approval_mode,
            mode_b_auto_send_enabled=mode_b_auto_send_enabled,
            auto_fill_requested=(
                bool(payload.auto_fill) if payload.auto_fill is not None else bool(cfg.get("auto_fill_on_trigger"))
            ),
            dry_run=bool(cfg.get("dry_run")),
        )
        if should_fill and suggested_reply.strip():
            try:
                watcher = AndroidWatcher(
                    adb_path=str(cfg.get("adb_path") or "adb"),
                    use_adb_keyboard=bool(cfg.get("use_adb_keyboard")),
                    adbk_ime_id=str(cfg.get("adbk_ime_id") or "com.android.adbkeyboard/.AdbIME"),
                    vision_client=None,
                )
                if not watcher.is_package_foreground(package_name):
                    fill_error = "target_app_not_foreground"
                else:
                    fill_attempted = True
                    fill_success = watcher.fill_input(suggested_reply)
            except Exception as exc:
                fill_error = str(exc)[:220]
                logger.warning("watch trigger auto-fill failed: %s", fill_error)

        # Mode B: auto-send only after successful fill.
        if approval_mode == "B" and mode_b_auto_send_enabled and fill_success and not bool(cfg.get("dry_run")):
            try:
                watcher = AndroidWatcher(
                    adb_path=str(cfg.get("adb_path") or "adb"),
                    use_adb_keyboard=bool(cfg.get("use_adb_keyboard")),
                    adbk_ime_id=str(cfg.get("adbk_ime_id") or "com.android.adbkeyboard/.AdbIME"),
                    vision_client=None,
                )
                if not watcher.is_package_foreground(package_name):
                    send_error = "target_app_not_foreground"
                else:
                    send_attempted = True
                    watcher.send()
                    send_success = True
            except Exception as exc:
                send_error = str(exc)[:220]
                logger.warning("watch trigger auto-send failed: %s", send_error)

        # Mode-A keeps pending items for manual approval; never auto-reject/auto-approve here.
        # Manual review happens via /approvals/* endpoints.

        # In Mode-B auto-send, mark turn approved after a successful send to avoid stale pending queue.
        if turn_id is not None and approval_mode == "B" and mode_b_auto_send_enabled and send_success:
            try:
                sessions.approve_turn_by_id(
                    turn_id=int(turn_id),
                    contact_key=profile_id,
                    final_reply=suggested_reply,
                    ai_draft_override=suggested_reply,
                )
                sessions.record_approved_edit(
                    contact_key=profile_id,
                    ai_draft=suggested_reply,
                    final_reply=suggested_reply,
                )
                samples = sessions.recent_approved_edits(profile_id, limit=20)
                guide_service.apply_learning(profile_id, samples)
            except Exception as exc:
                logger.warning("watch trigger auto-approve failed: %s", str(exc)[:220])

        return {
            "ok": True,
            "approval_mode": approval_mode,
            "mode_b_auto_send_enabled": mode_b_auto_send_enabled,
            "profile_id": profile_id,
            "turn_id": turn_id,
            "suggested_reply": suggested_reply,
            "suggestion_items": suggestion_items,
            "drafts": drafts,
            "result": result,
            "latest_message": latest_message,
            "latest_speaker": latest_speaker,
            "skipped": False,
            "fill_attempted": fill_attempted,
            "fill_success": fill_success,
            "fill_error": fill_error,
            "send_attempted": send_attempted,
            "send_success": send_success,
            "send_error": send_error,
        }

    @app.post("/watch/start")
    def watch_start(payload: WatchStartRequest) -> dict[str, object]:
        global _poll_stop_event, _poll_thread, _poll_state, _last_seen_message
        cfg = load_android_settings()
        package_name = (payload.package_name or "").strip() or str(cfg.get("watch_packages", [""])[0] if cfg.get("watch_packages") else "")
        profile_id = (payload.profile_id or "").strip() or "android_unknown"
        interval = int(cfg.get("poll_interval_seconds") or 60)

        # Stop existing thread if running
        if _poll_state["running"]:
            _poll_stop_event.set()
            if _poll_thread is not None:
                _poll_thread.join(timeout=5)

        _poll_stop_event = threading.Event()
        _last_seen_message = None
        _poll_state.update({
            "running": True,
            "package_name": package_name,
            "profile_id": profile_id,
            "interval_seconds": interval,
            "last_trigger_at": None,
            "last_message": None,
            "total_triggers": 0,
        })

        def _poll_loop() -> None:
            global _last_seen_message
            import datetime as _dt
            while not _poll_stop_event.is_set():
                try:
                    cfg2 = load_android_settings()
                    interval2 = int(cfg2.get("poll_interval_seconds") or 60)
                    pkg = str(_poll_state.get("package_name") or "")
                    pid = str(_poll_state.get("profile_id") or "android_unknown")
                    approval_mode = _parse_approval_mode(str(cfg2.get("approval_mode") or "A"))
                    mode_b_auto_send = bool(cfg2.get("mode_b_auto_send_enabled"))
                    if not pkg:
                        _poll_stop_event.wait(interval2)
                        continue

                    vision_settings = _resolve_vision_settings(
                        ocr_provider=None, vision_provider=None, vision_base_url=None,
                        vision_model=None, vision_api_key=None, vision_timeout=None,
                        vision_insecure_skip_verify=None,
                    )
                    vision_client = _build_llm_client(
                        enabled=True,
                        provider=str(vision_settings["vision_provider"] or ""),
                        base_url=str(vision_settings["vision_base_url"] or "") or None,
                        model=str(vision_settings["vision_model"] or "") or None,
                        api_key=str(vision_settings["vision_api_key"] or "") or None,
                        timeout=float(vision_settings["vision_timeout"]),
                        insecure_skip_verify=bool(vision_settings["vision_insecure_skip_verify"]),
                    )
                    watcher = AndroidWatcher(
                        adb_path=str(cfg2.get("adb_path") or "adb"),
                        use_adb_keyboard=bool(cfg2.get("use_adb_keyboard")),
                        adbk_ime_id=str(cfg2.get("adbk_ime_id") or "com.android.adbkeyboard/.AdbIME"),
                        vision_client=vision_client,
                    )
                    try:
                        state = watcher.read_state(package_name=pkg, profile_id=pid, language_hint="zh")
                    except Exception as exc:
                        logger.warning("poll read_state failed: %s", str(exc)[:200])
                        _poll_stop_event.wait(interval2)
                        continue

                    latest_msg = (state.latest_message or "").strip()
                    latest_spk = _normalize_speaker(state.latest_speaker)
                    _SOUL_SYSTEM_PHRASES = ("对话由AI生成", "非Soul立场", "AI生成")
                    if latest_msg and any(p in latest_msg for p in _SOUL_SYSTEM_PHRASES):
                        latest_spk = "system"
                    logger.info("poll tick: spk=%r msg=%.40s last=%.40s", latest_spk, latest_msg, _last_seen_message or "")

                    if not latest_msg:
                        _poll_stop_event.wait(interval2)
                        continue

                    if latest_spk != "other":
                        # Keep last handled incoming marker.
                        # Otherwise switching between apps can clear state and
                        # cause the same incoming message to be regenerated.
                        _poll_stop_event.wait(interval2)
                        continue

                    # latest_spk == "other": ball is in our court
                    # Guard by persisted turn history to survive process restarts.
                    last_incoming = sessions.latest_incoming_text(pid) or ""
                    last_latest_msg = _extract_last_visible_line(last_incoming)
                    if (
                        len(_normalize_text_for_compare(latest_msg)) >= 4
                        and _normalize_text_for_compare(last_latest_msg) == _normalize_text_for_compare(latest_msg)
                    ):
                        _last_seen_message = latest_msg
                        _poll_state["last_message"] = latest_msg
                        _poll_stop_event.wait(interval2)
                        continue

                    # Skip only if we already generated a draft AND successfully filled for this exact message
                    already_handled = latest_msg == _last_seen_message
                    if already_handled:
                        # Check if input box has our text — if empty, retry fill without regenerating
                        try:
                            retry_watcher = AndroidWatcher(
                                adb_path=str(cfg2.get("adb_path") or "adb"),
                                use_adb_keyboard=bool(cfg2.get("use_adb_keyboard")),
                                adbk_ime_id=str(cfg2.get("adbk_ime_id") or "com.android.adbkeyboard/.AdbIME"),
                                vision_client=None,
                            )
                            if retry_watcher.is_package_foreground(pkg):
                                pending_retry = sessions.list_pending_approvals(contact_key=pid, limit=1)
                                retry_fill_enabled = _should_autofill_on_watch(
                                    approval_mode=approval_mode,
                                    mode_b_auto_send_enabled=mode_b_auto_send,
                                    auto_fill_requested=bool(cfg2.get("auto_fill_on_trigger")),
                                    dry_run=bool(cfg2.get("dry_run")),
                                )
                                if pending_retry and retry_fill_enabled:
                                    retry_watcher.fill_input(str(pending_retry[0]["suggested_reply"]))
                        except Exception as exc:
                            logger.warning("poll retry fill failed: %s", str(exc)[:200])
                        _poll_stop_event.wait(interval2)
                        continue

                    _last_seen_message = latest_msg
                    _poll_state["last_message"] = latest_msg
                    _poll_state["last_trigger_at"] = _dt.datetime.now(tz=_dt.timezone.utc).isoformat()
                    _poll_state["total_triggers"] = int(_poll_state.get("total_triggers") or 0) + 1

                    # Generate draft using same path as watch_trigger
                    sessions.upsert_contact(contact_key=pid, contact_name=pid)
                    state.contact_id = pid
                    state.contact_name = pid
                    raw_text = (state.raw_text or "").strip() or "\n".join(state.visible_messages).strip()
                    if not raw_text:
                        _poll_stop_event.wait(interval2)
                        continue

                    try:
                        llm_settings = _resolve_llm_settings(
                            llm_enabled=None, llm_provider=None, llm_base_url=None,
                            llm_model=None, llm_api_key=None, llm_timeout=None,
                            llm_insecure_skip_verify=None, llm_system_prompt=None,
                        )
                        poll_router = StrategyRouter.from_json_file(Path("config/strategy_routes.json"))
                        def _poll_approval_stats(apid: str) -> dict[str, int]:
                            counts = sessions.approval_status_counts(contact_key=apid)
                            return {"approved": int(counts.get("approved", 0)), "rejected": int(counts.get("rejected", 0)), "consecutive_rejects": 0}
                        orchestrator = ReplyOrchestrator(
                            adapter=_NullAdapter(),
                            strategy=StrategyEngine(
                                router=poll_router,
                                llm_client=_build_llm_client(
                                    enabled=bool(llm_settings["llm_enabled"]),
                                    provider=str(llm_settings["llm_provider"] or ""),
                                    base_url=str(llm_settings["llm_base_url"] or "") or None,
                                    model=str(llm_settings["llm_model"] or "") or None,
                                    api_key=str(llm_settings["llm_api_key"] or "") or None,
                                    timeout=float(llm_settings["llm_timeout"]),
                                    insecure_skip_verify=bool(llm_settings["llm_insecure_skip_verify"]),
        thinking_enabled=bool(llm_settings.get("llm_thinking_enabled")),
                                    system_prompt=_compose_prompt_for_module(llm_settings, "reply", with_knowledge=True),
                                    **_llm_resilience_kwargs(llm_settings),
                                ),
                                guide_lookup=guide_service.read_text,
                                context_lookup=lambda apid: _build_profile_context_text(sessions, apid),
                                dossier_lookup=lambda apid: sessions.get_profile_dossier(contact_key=apid),
                                approval_stats_lookup=_poll_approval_stats,
                                rag_api_key=str(llm_settings["llm_api_key"] or "") or None,
                                rag_base_url=str(llm_settings["llm_base_url"] or "") or None,
                            ),
                            approvals=ApprovalGate(require_manual_approval=True),
                            sessions=sessions,
                        )
                        result = orchestrator.run_once_from_state(state, approved=False, auto_send=False)
                        pending = sessions.list_pending_approvals(contact_key=pid, limit=1)
                        turn_id = int(pending[0]["turn_id"]) if pending else None
                        suggested_reply = str(pending[0]["suggested_reply"]) if pending else str(result.get("reply") or "").strip()
                    except Exception as exc:
                        logger.warning("poll orchestrator failed: %s", str(exc)[:200])
                        _poll_stop_event.wait(interval2)
                        continue

                    if not suggested_reply:
                        _poll_stop_event.wait(interval2)
                        continue

                    # Fill input box
                    poll_fill_success = False
                    poll_should_fill = _should_autofill_on_watch(
                        approval_mode=approval_mode,
                        mode_b_auto_send_enabled=mode_b_auto_send,
                        auto_fill_requested=bool(cfg2.get("auto_fill_on_trigger")),
                        dry_run=bool(cfg2.get("dry_run")),
                    )
                    if poll_should_fill:
                        try:
                            fill_watcher = AndroidWatcher(
                                adb_path=str(cfg2.get("adb_path") or "adb"),
                                use_adb_keyboard=bool(cfg2.get("use_adb_keyboard")),
                                adbk_ime_id=str(cfg2.get("adbk_ime_id") or "com.android.adbkeyboard/.AdbIME"),
                                vision_client=None,
                            )
                            fg = fill_watcher.is_package_foreground(pkg)
                            logger.info("poll fill attempt: pkg=%s fg=%s reply=%r", pkg, fg, suggested_reply[:30])
                            if fg:
                                poll_fill_success = fill_watcher.fill_input(suggested_reply)
                                logger.info("poll fill_input result: %s", poll_fill_success)
                            else:
                                logger.warning("poll fill skipped: %s not foreground", pkg)
                        except Exception as exc:
                            logger.warning("poll fill_input failed: %s", str(exc)[:200])

                    # Mode A keeps pending items for manual approval.

                    # Mode B auto-send
                    if approval_mode == "B" and mode_b_auto_send and not bool(cfg2.get("dry_run")):
                        try:
                            send_watcher = AndroidWatcher(
                                adb_path=str(cfg2.get("adb_path") or "adb"),
                                use_adb_keyboard=bool(cfg2.get("use_adb_keyboard")),
                                adbk_ime_id=str(cfg2.get("adbk_ime_id") or "com.android.adbkeyboard/.AdbIME"),
                                vision_client=None,
                            )
                            if send_watcher.is_package_foreground(pkg):
                                send_watcher.send()
                                if turn_id is not None:
                                    sessions.approve_turn_by_id(
                                        turn_id=int(turn_id), contact_key=pid,
                                        final_reply=suggested_reply, ai_draft_override=suggested_reply,
                                    )
                        except Exception as exc:
                            logger.warning("poll send failed: %s", str(exc)[:200])

                except Exception as exc:
                    logger.warning("poll loop error: %s", str(exc)[:200])

                _poll_stop_event.wait(interval2)

            _poll_state["running"] = False

        _poll_thread = threading.Thread(target=_poll_loop, daemon=True, name="ocr-poll")
        _poll_thread.start()
        return {"ok": True, "running": True, "package_name": package_name, "profile_id": profile_id, "interval_seconds": interval}

    @app.post("/watch/stop")
    def watch_stop() -> dict[str, object]:
        global _poll_stop_event, _poll_thread
        if not _poll_state["running"]:
            return {"ok": True, "running": False}
        _poll_stop_event.set()
        if _poll_thread is not None:
            _poll_thread.join(timeout=5)
        _poll_state["running"] = False
        return {"ok": True, "running": False}

    @app.get("/watch/status")
    def watch_status() -> dict[str, object]:
        return {
            "running": bool(_poll_state.get("running")),
            "package_name": _poll_state.get("package_name"),
            "profile_id": _poll_state.get("profile_id"),
            "interval_seconds": _poll_state.get("interval_seconds"),
            "last_trigger_at": _poll_state.get("last_trigger_at"),
            "last_message": _poll_state.get("last_message"),
            "total_triggers": _poll_state.get("total_triggers", 0),
        }

    @app.get("/drafts/current")
    def get_current_draft() -> dict[str, object]:
        _cleanup_stale_pending(contact_key=None)
        items = sessions.list_pending_approvals(contact_key=None, limit=1)
        if not items:
            return {"has_draft": False}
        item = items[0]
        suggestion_items = _normalize_reply_suggestion_items(
            list(item.get("suggestion_items") or []),
            max_items=3,
        )
        suggested_reply = str(item["suggested_reply"] or "").strip()
        if not suggestion_items and suggested_reply:
            suggestion_items = _fallback_reply_suggestion_items(
                base_reply=suggested_reply,
                coach_reason="基于当前对话生成的候选回复。",
            )
        return {
            "has_draft": True,
            "turn_id": int(item["turn_id"]),
            "profile_id": str(item["profile_id"]),
            "incoming_text": str(item.get("incoming_text") or ""),
            "suggested_reply": suggested_reply,
            "suggestion_items": suggestion_items,
            "drafts": [
                str(x.get("reply") or "").strip()
                for x in suggestion_items
                if str(x.get("reply") or "").strip()
            ],
            "strategy_tag": str(item.get("strategy_tag") or ""),
            "generation_source": str(item.get("generation_source") or ""),
            "rag_used": bool(item.get("rag_used")),
            "rag_hit_count": int(item.get("rag_hit_count") or 0),
            "rag_top_score": float(item.get("rag_top_score") or 0.0),
            "rag_sources": _coerce_str_list(item.get("rag_sources")),
            "created_at": str(item.get("created_at") or ""),
        }

    @app.post("/drafts/fill")
    def fill_draft(payload: DraftFillRequest) -> dict[str, object]:
        turn = sessions.get_turn_by_id(int(payload.turn_id))
        if turn is None:
            raise HTTPException(status_code=404, detail="turn not found")
        profile_id = (payload.profile_id or "").strip() or str(turn.get("profile_id") or "").strip()
        if not profile_id:
            raise HTTPException(status_code=400, detail="profile_id missing")
        final_reply = (payload.final_reply or "").strip() or str(turn.get("suggested_reply") or "").strip()
        if not final_reply:
            raise HTTPException(status_code=400, detail="draft text is empty")
        try:
            approved_turn_id, ai_draft = sessions.approve_turn_by_id(
                turn_id=int(payload.turn_id),
                contact_key=profile_id,
                final_reply=final_reply,
                ai_draft_override=None,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

        sessions.record_approved_edit(
            contact_key=profile_id,
            ai_draft=ai_draft,
            final_reply=final_reply,
        )
        samples = sessions.recent_approved_edits(profile_id, limit=20)
        guide_service.apply_learning(profile_id, samples)

        cfg = load_android_settings()
        if not bool(cfg.get("dry_run")):
            try:
                watcher = AndroidWatcher(
                    adb_path=str(cfg.get("adb_path") or "adb"),
                    use_adb_keyboard=bool(cfg.get("use_adb_keyboard")),
                    adbk_ime_id=str(cfg.get("adbk_ime_id") or "com.android.adbkeyboard/.AdbIME"),
                    vision_client=None,
                )
                watcher.fill_input(final_reply)
            except Exception as exc:
                logger.warning("draft fill failed to inject text: %s", str(exc)[:220])

        return {
            "filled": True,
            "turn_id": approved_turn_id,
            "profile_id": profile_id,
            "final_reply": final_reply,
        }

    @app.post("/drafts/regenerate")
    def regenerate_draft(payload: DraftRegenerateRequest) -> dict[str, object]:
        turn = sessions.get_turn_by_id(int(payload.turn_id))
        if turn is None:
            raise HTTPException(status_code=404, detail="turn not found")
        profile_id = (payload.profile_id or "").strip() or str(turn.get("profile_id") or "").strip()
        if not profile_id:
            raise HTTPException(status_code=400, detail="profile_id missing")
        try:
            sessions.reject_turn_by_id(turn_id=int(payload.turn_id), contact_key=profile_id)
        except ValueError as exc:
            # allow idempotent regenerate when already rejected
            if "status=rejected" not in str(exc):
                raise HTTPException(status_code=400, detail=str(exc)) from exc

        incoming = str(turn.get("incoming_text") or "").strip()
        visible = [line.strip() for line in incoming.splitlines() if line.strip()]
        if not visible:
            visible = [incoming or "请基于上下文给出一个自然回复。"]
        state = UIState(
            platform="android_regenerate",
            contact_id=profile_id,
            contact_name=profile_id,
            visible_messages=visible,
            raw_text=incoming or "\n".join(visible),
        )

        llm_settings = _resolve_llm_settings(
            llm_enabled=None,
            llm_provider=None,
            llm_base_url=None,
            llm_model=None,
            llm_api_key=None,
            llm_timeout=None,
            llm_insecure_skip_verify=None,
            llm_system_prompt=None,
        )
        router = StrategyRouter.from_json_file(Path("config/strategy_routes.json"))
        orchestrator = ReplyOrchestrator(
            adapter=_NullAdapter(),
            strategy=StrategyEngine(
                router=router,
                llm_client=_build_llm_client(
                    enabled=bool(llm_settings["llm_enabled"]),
                    provider=str(llm_settings["llm_provider"] or ""),
                    base_url=str(llm_settings["llm_base_url"] or "") or None,
                    model=str(llm_settings["llm_model"] or "") or None,
                    api_key=str(llm_settings["llm_api_key"] or "") or None,
                    timeout=float(llm_settings["llm_timeout"]),
                    insecure_skip_verify=bool(llm_settings["llm_insecure_skip_verify"]),
        thinking_enabled=bool(llm_settings.get("llm_thinking_enabled")),
                    system_prompt=_compose_prompt_for_module(llm_settings, "reply", with_knowledge=True),
                    **_llm_resilience_kwargs(llm_settings),
                ),
                guide_lookup=guide_service.read_text,
                context_lookup=lambda pid: _build_profile_context_text(sessions, pid),
                dossier_lookup=lambda pid: sessions.get_profile_dossier(contact_key=pid),
                approval_stats_lookup=None,
                rag_api_key=str(llm_settings["llm_api_key"] or "") or None,
                rag_base_url=str(llm_settings["llm_base_url"] or "") or None,
            ),
            approvals=ApprovalGate(require_manual_approval=True),
            sessions=sessions,
        )
        result = orchestrator.run_once_from_state(state, approved=False, auto_send=False)
        pending = sessions.list_pending_approvals(contact_key=profile_id, limit=1)
        turn_id = int(pending[0]["turn_id"]) if pending else None
        suggested_reply = str(pending[0]["suggested_reply"]) if pending else str(result.get("reply") or "")
        suggestion_items = _normalize_reply_suggestion_items(
            list((pending[0].get("suggestion_items") if pending else result.get("suggestion_items")) or []),
            max_items=3,
        )
        if not suggestion_items and suggested_reply.strip():
            suggestion_items = _fallback_reply_suggestion_items(
                base_reply=suggested_reply,
                coach_reason="重生成后给出三条候选，方便你快速选择。",
            )
        return {
            "ok": True,
            "turn_id": turn_id,
            "profile_id": profile_id,
            "suggested_reply": suggested_reply,
            "suggestion_items": suggestion_items,
            "drafts": [str(x.get("reply") or "").strip() for x in suggestion_items if str(x.get("reply") or "").strip()],
            "result": result,
        }

    @app.get("/history")
    def get_history(limit: int = Query(default=50, ge=1, le=500)) -> dict[str, object]:
        rows = _history_rows(limit=limit)
        items: list[dict[str, object]] = []
        for row in rows:
            turn_id = int(row.get("id") or 0)
            feedback_rows = _feedback_rows_by_turn(turn_id)
            latest_feedback = feedback_rows[0] if feedback_rows else {}
            suggestion_items = _parse_reply_suggestion_items_blob(row.get("suggestion_items_json"), max_items=3)
            items.append(
                {
                    "turn_id": turn_id,
                    "profile_id": str(row.get("contact_key") or ""),
                    "incoming_text": str(row.get("incoming_text") or ""),
                    "suggested_reply": str(row.get("suggested_reply") or ""),
                    "suggestion_items": suggestion_items,
                    "drafts": [str(x.get("reply") or "").strip() for x in suggestion_items if str(x.get("reply") or "").strip()],
                    "approved_reply": str(row.get("approved_reply") or ""),
                    "approval_status": str(row.get("approval_status") or "pending"),
                    "strategy_tag": str(row.get("strategy_tag") or ""),
                    "generation_source": str(row.get("generation_source") or ""),
                    "rag_used": bool(row.get("rag_used")),
                    "rag_hit_count": int(row.get("rag_hit_count") or 0),
                    "rag_top_score": float(row.get("rag_top_score") or 0.0),
                    "rag_sources": _coerce_str_list(row.get("rag_sources")),
                    "timestamp": str(row.get("timestamp") or ""),
                    "effect_score": latest_feedback.get("effect_score"),
                    "user_score": latest_feedback.get("user_score"),
                    "auto_score": latest_feedback.get("auto_score"),
                }
            )
        return {"count": len(items), "items": items}

    @app.get("/history/{turn_id}")
    def get_history_detail(turn_id: int) -> dict[str, object]:
        turn = sessions.get_turn_by_id(int(turn_id))
        if turn is None:
            raise HTTPException(status_code=404, detail="turn not found")
        feedback = _feedback_rows_by_turn(int(turn_id))
        return {
            "turn_id": int(turn_id),
            "turn": turn,
            "feedback": feedback,
        }

    @app.post("/feedback/{turn_id}")
    def submit_android_feedback(turn_id: int, payload: AndroidFeedbackRequest) -> dict[str, object]:
        turn = sessions.get_turn_by_id(int(turn_id))
        if turn is None:
            raise HTTPException(status_code=404, detail="turn not found")
        profile_id = str(turn.get("profile_id") or "").strip()
        if not profile_id:
            raise HTTPException(status_code=400, detail="profile_id missing on turn")
        effect_score = compute_effect_score(
            auto_score=payload.auto_score,
            user_score=payload.user_score,
        )
        sessions.mark_feedback(
            turn_id=int(turn_id),
            contact_key=profile_id,
            rating=None,
            user_score=payload.user_score,
            auto_score=payload.auto_score,
            effect_score=effect_score,
            note=(payload.note or "").strip() or None,
            feedback=(
                f"user_score:{payload.user_score} auto_score:{payload.auto_score} effect_score:{effect_score}"
            ),
        )
        return {
            "ok": True,
            "turn_id": int(turn_id),
            "profile_id": profile_id,
            "effect_score": effect_score,
        }

    @app.get("/settings/llm")
    def get_llm_settings() -> dict[str, object]:
        cfg = _load_runtime_llm_config()
        key = str(cfg.get("llm_api_key") or "")
        fallback_key = str(cfg.get("llm_fallback_api_key") or "")
        return {
            "llm_enabled": bool(cfg.get("llm_enabled")),
            "llm_provider": cfg.get("llm_provider"),
            "llm_base_url": cfg.get("llm_base_url"),
            "llm_model": cfg.get("llm_model"),
            "llm_timeout": cfg.get("llm_timeout"),
            "llm_insecure_skip_verify": bool(cfg.get("llm_insecure_skip_verify")),
            "llm_system_prompt": cfg.get("llm_system_prompt"),
            "llm_global_prompt": cfg.get("llm_global_prompt"),
            "llm_module_profile_prompt": cfg.get("llm_module_profile_prompt"),
            "llm_module_reply_prompt": cfg.get("llm_module_reply_prompt"),
            "llm_module_review_prompt": cfg.get("llm_module_review_prompt"),
            "llm_max_retries": cfg.get("llm_max_retries"),
            "llm_retry_backoff_ms": cfg.get("llm_retry_backoff_ms"),
            "llm_fallback_enabled": bool(cfg.get("llm_fallback_enabled")),
            "llm_fallback_provider": cfg.get("llm_fallback_provider"),
            "llm_fallback_base_url": cfg.get("llm_fallback_base_url"),
            "llm_fallback_model": cfg.get("llm_fallback_model"),
            "llm_fallback_timeout": cfg.get("llm_fallback_timeout"),
            "llm_thinking_enabled": bool(cfg.get("llm_thinking_enabled")),
            "llm_api_key_present": bool(key.strip()),
            "llm_fallback_api_key_present": bool(fallback_key.strip()),
        }

    @app.put("/settings/llm")
    def put_llm_settings(payload: LLMRuntimeConfigRequest) -> dict[str, object]:
        cfg = _load_runtime_llm_config()
        cfg["llm_enabled"] = bool(payload.llm_enabled)
        cfg["llm_provider"] = payload.llm_provider.strip()
        cfg["llm_base_url"] = (payload.llm_base_url or "").strip() or None
        cfg["llm_model"] = (payload.llm_model or "").strip() or None
        if payload.llm_api_key is not None:
            cfg["llm_api_key"] = payload.llm_api_key.strip() or None
        cfg["llm_timeout"] = float(payload.llm_timeout)
        cfg["llm_insecure_skip_verify"] = bool(payload.llm_insecure_skip_verify)
        cfg["llm_system_prompt"] = (payload.llm_system_prompt or "").strip() or None
        cfg["llm_global_prompt"] = (payload.llm_global_prompt or "").strip() or None
        cfg["llm_module_profile_prompt"] = (payload.llm_module_profile_prompt or "").strip() or None
        cfg["llm_module_reply_prompt"] = (payload.llm_module_reply_prompt or "").strip() or None
        cfg["llm_module_review_prompt"] = (payload.llm_module_review_prompt or "").strip() or None
        cfg["llm_max_retries"] = int(payload.llm_max_retries)
        cfg["llm_retry_backoff_ms"] = int(payload.llm_retry_backoff_ms)
        cfg["llm_fallback_enabled"] = bool(payload.llm_fallback_enabled)
        cfg["llm_fallback_provider"] = (payload.llm_fallback_provider or "").strip() or None
        cfg["llm_fallback_base_url"] = (payload.llm_fallback_base_url or "").strip() or None
        cfg["llm_fallback_model"] = (payload.llm_fallback_model or "").strip() or None
        cfg["llm_fallback_timeout"] = float(payload.llm_fallback_timeout) if payload.llm_fallback_timeout is not None else None
        cfg["llm_thinking_enabled"] = bool(payload.llm_thinking_enabled)
        if payload.llm_fallback_api_key is not None:
            cfg["llm_fallback_api_key"] = payload.llm_fallback_api_key.strip() or None
        _save_runtime_llm_config(cfg)
        return {"saved": True}

    @app.get("/settings/vision")
    def get_vision_settings() -> dict[str, object]:
        cfg = _load_runtime_vision_config()
        key = str(cfg.get("vision_api_key") or "")
        return {
            "ocr_provider": cfg.get("ocr_provider"),
            "vision_provider": cfg.get("vision_provider"),
            "vision_base_url": cfg.get("vision_base_url"),
            "vision_model": cfg.get("vision_model"),
            "vision_timeout": cfg.get("vision_timeout"),
            "vision_insecure_skip_verify": bool(cfg.get("vision_insecure_skip_verify")),
            "vision_api_key_present": bool(key.strip()),
        }

    @app.put("/settings/vision")
    def put_vision_settings(payload: VisionRuntimeConfigRequest) -> dict[str, object]:
        cfg = _load_runtime_vision_config()
        cfg["ocr_provider"] = (payload.ocr_provider or "").strip() or "glm_ocr"
        cfg["vision_provider"] = (payload.vision_provider or "").strip() or "zai"
        cfg["vision_base_url"] = (payload.vision_base_url or "").strip() or None
        cfg["vision_model"] = (payload.vision_model or "").strip() or None
        if payload.vision_api_key is not None:
            cfg["vision_api_key"] = payload.vision_api_key.strip() or None
        cfg["vision_timeout"] = float(payload.vision_timeout)
        cfg["vision_insecure_skip_verify"] = bool(payload.vision_insecure_skip_verify)
        _save_runtime_vision_config(cfg)
        return {"saved": True}

    @app.get("/settings/runtime")
    def get_runtime_settings() -> dict[str, object]:
        llm_cfg = get_llm_settings()
        vision_cfg = get_vision_settings()
        return {"llm": llm_cfg, "vision": vision_cfg}

    @app.get("/settings/knowledge")
    def list_knowledge() -> dict[str, object]:
        items = _list_knowledge_items()
        return {"count": len(items), "items": items}

    @app.get("/settings/rag/stats")
    def get_rag_stats() -> dict[str, object]:
        db_path = Path("data/rag.db")
        if not db_path.exists():
            return {
                "exists": False,
                "db_path": str(db_path),
                "total_chunks": 0,
                "source_count": 0,
                "sources": [],
            }
        try:
            from social_assistant.rag.indexer import KnowledgeIndex

            idx = KnowledgeIndex(db_path)
            stats = idx.stats()
            sources = list(stats.get("sources") or [])
            return {
                "exists": True,
                "db_path": str(db_path),
                "total_chunks": int(stats.get("total_chunks") or 0),
                "source_count": len(sources),
                "sources": sources,
            }
        except Exception as exc:
            raise HTTPException(status_code=500, detail=f"load rag stats failed: {str(exc)[:240]}") from exc

    @app.delete("/settings/knowledge/{item_id}")
    def delete_knowledge(item_id: str) -> dict[str, object]:
        items = _list_knowledge_items()
        keep: list[dict[str, object]] = []
        removed = False
        for row in items:
            if str(row.get("id")) == item_id:
                removed = True
                filename = str(row.get("filename") or "")
                if filename:
                    path = _knowledge_dir() / filename
                    if path.exists():
                        path.unlink(missing_ok=True)
                continue
            keep.append(row)
        _save_knowledge_items(keep)
        return {"deleted": removed, "id": item_id}

    @app.get("/approvals")
    def list_approvals(
        profile_id: str | None = Query(default=None),
        limit: int = Query(default=20, ge=1, le=200),
        cleanup_stale: bool = Query(default=True),
    ) -> dict[str, object]:
        scope = profile_id.strip() if profile_id else None
        cleaned = _cleanup_stale_pending(contact_key=scope) if cleanup_stale else 0
        items = sessions.list_pending_approvals(contact_key=scope, limit=limit)
        normalized_items: list[dict[str, object]] = []
        for row in items:
            item = dict(row)
            suggestion_items = _normalize_reply_suggestion_items(
                list(item.get("suggestion_items") or []),
                max_items=3,
            )
            suggested_reply = str(item.get("suggested_reply") or "").strip()
            if not suggestion_items and suggested_reply:
                suggestion_items = _fallback_reply_suggestion_items(
                    base_reply=suggested_reply,
                    coach_reason="基于当前对话的候选回复。",
                )
            item["suggestion_items"] = suggestion_items
            item["drafts"] = [str(x.get("reply") or "").strip() for x in suggestion_items if str(x.get("reply") or "").strip()]
            normalized_items.append(item)
        return {
            "scope": scope or "ALL",
            "pending_count": len(normalized_items),
            "cleaned_count": cleaned,
            "items": normalized_items,
        }

    @app.post("/approvals/cleanup")
    def cleanup_approvals(
        profile_id: str | None = Query(default=None),
    ) -> dict[str, object]:
        scope = profile_id.strip() if profile_id else None
        cleaned = _cleanup_stale_pending(contact_key=scope)
        items = sessions.list_pending_approvals(contact_key=scope, limit=200)
        return {
            "scope": scope or "ALL",
            "cleaned_count": cleaned,
            "pending_count": len(items),
        }

    @app.get("/profiles")
    def list_profiles(
        limit: int = Query(default=100, ge=1, le=500),
        ready_only: bool = Query(default=True),
    ) -> dict[str, object]:
        items = sessions.list_contacts(limit=limit, ready_only=ready_only)
        return {"count": len(items), "items": items}

    @app.post("/profiles/save")
    def save_profile(payload: ProfileSaveRequest) -> dict[str, object]:
        profile_id = payload.profile_id.strip()
        display_name = (payload.display_name or "").strip() or profile_id
        sessions.upsert_contact(contact_key=profile_id, contact_name=display_name)
        if sessions.get_profile_dossier(contact_key=profile_id) is None:
            sessions.upsert_profile_dossier(
                contact_key=profile_id,
                display_name=display_name,
                source_text="",
                analysis_text="",
                status="building",
            )
        else:
            sessions.upsert_profile_dossier(
                contact_key=profile_id,
                display_name=display_name,
                source_text=None,
                analysis_text=None,
                status=None,
            )
        return {"saved": True, "profile_id": profile_id, "display_name": display_name}

    @app.get("/profiles/{profile_id}/detail")
    def profile_detail(profile_id: str, limit: int = Query(default=50, ge=1, le=200)) -> dict[str, object]:
        pid = profile_id.strip()
        dossier = sessions.get_profile_dossier(contact_key=pid)
        turns = sessions.list_recent_turn_dicts(contact_key=pid, limit=limit)
        images = _collect_profile_images(pid)
        return {
            "profile_id": pid,
            "dossier": dossier,
            "recent_turns": turns,
            "uploaded_images": images,
        }

    @app.get("/profiles/{profile_id}/images/{filename}")
    def get_profile_image(profile_id: str, filename: str) -> FileResponse:
        pid = profile_id.strip()
        if not pid:
            raise HTTPException(status_code=400, detail="profile_id cannot be empty")
        if "/" in filename or "\\" in filename or ".." in filename:
            raise HTTPException(status_code=400, detail="invalid filename")
        path = _profile_upload_dir(pid) / filename
        if not path.exists() or not path.is_file():
            raise HTTPException(status_code=404, detail="image not found")
        media = "application/octet-stream"
        ext = path.suffix.lower()
        if ext in {".jpg", ".jpeg"}:
            media = "image/jpeg"
        elif ext == ".png":
            media = "image/png"
        elif ext == ".webp":
            media = "image/webp"
        elif ext == ".bmp":
            media = "image/bmp"
        return FileResponse(path=str(path), media_type=media)

    @app.get("/profiles/dossiers")
    def list_profile_dossiers(limit: int = Query(default=200, ge=1, le=500)) -> dict[str, object]:
        items = sessions.list_profile_dossiers(limit=limit)
        return {"count": len(items), "items": items}

    @app.post("/profiles/dossier/text")
    def save_profile_dossier_text(payload: ProfileDossierTextRequest) -> dict[str, object]:
        pid = payload.profile_id.strip()
        display_name = (payload.display_name or "").strip() or pid
        src = (payload.source_text or "").strip()
        llm_settings = _resolve_llm_settings(
            llm_enabled=None,
            llm_provider=None,
            llm_base_url=None,
            llm_model=None,
            llm_api_key=None,
            llm_timeout=None,
            llm_insecure_skip_verify=None,
            llm_system_prompt=None,
        )
        try:
            analysis, analysis_meta = _analyze_profile_source(
                profile_id=pid,
                source_text=src,
                llm_settings=llm_settings,
                require_llm=True,
            )
            icebreakers, icebreaker_meta = _generate_profile_icebreakers(
                profile_id=pid,
                source_text=src,
                analysis_text=analysis,
                llm_settings=llm_settings,
                user_hint=(payload.user_hint or "").strip() or None,
                require_llm=True,
            )
        except RuntimeError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        sessions.upsert_profile_dossier(
            contact_key=pid,
            display_name=display_name,
            source_text=src,
            analysis_text=analysis,
            icebreaker_items=icebreakers,
            status="ready",
            analysis_meta=analysis_meta,
            icebreaker_meta=icebreaker_meta,
        )
        return {"saved": True, "profile_id": pid, "analysis_text": analysis, "icebreakers": icebreakers, "status": "ready"}

    @app.post("/profiles/dossier/icebreakers")
    def save_profile_icebreakers(payload: ProfileIcebreakerSaveRequest) -> dict[str, object]:
        pid = payload.profile_id.strip()
        dossier = sessions.get_profile_dossier(contact_key=pid)
        if dossier is None:
            raise HTTPException(status_code=404, detail="profile not found")
        items = _normalize_icebreaker_items(
            [{"draft": x.draft, "reason": (x.reason or "")} for x in payload.items],
            max_items=12,
        )
        if not items:
            raise HTTPException(status_code=400, detail="至少需要一条话术")
        selected_index = int(payload.selected_index or 0)
        if selected_index < 0 or selected_index >= len(items):
            selected_index = 0
        selected = items[selected_index]
        sessions.upsert_profile_dossier(
            contact_key=pid,
            display_name=None,
            source_text=None,
            analysis_text=None,
            icebreaker_items=items,
            opener_text=selected["draft"],
            opener_reason=selected["reason"],
            status="ready",
        )
        turn = ConversationTurn(
            contact_key=pid,
            incoming_text="[建档首句选择]",
            suggested_reply=selected["draft"],
            strategy_tag="profile_icebreaker",
            generation_source="manual_icebreaker",
            llm_fallback_used=False,
            llm_error=None,
            approved=False,
            sent=False,
            timestamp=datetime.now(UTC),
        )
        sessions.append_turn(turn)
        approved_turn_id, ai_draft = sessions.approve_latest_pending_turn(
            contact_key=pid,
            final_reply=selected["draft"],
            ai_draft_override=selected["draft"],
        )
        sessions.record_approved_edit(
            contact_key=pid,
            ai_draft=ai_draft,
            final_reply=selected["draft"],
        )
        samples = sessions.recent_approved_edits(pid, limit=20)
        guide_path = guide_service.apply_learning(pid, samples)
        return {
            "saved": True,
            "profile_id": pid,
            "icebreakers": items,
            "selected_index": selected_index,
            "selected_draft": selected["draft"],
            "approved_turn_id": approved_turn_id,
            "guide_path": str(guide_path),
        }

    @app.post("/profiles/dossier/icebreakers/regenerate")
    def regenerate_profile_icebreaker(payload: ProfileIcebreakerRegenerateRequest) -> dict[str, object]:
        pid = payload.profile_id.strip()
        dossier = sessions.get_profile_dossier(contact_key=pid)
        if dossier is None:
            raise HTTPException(status_code=404, detail="profile not found")
        current_items = _normalize_icebreaker_items(
            [{"draft": x.draft, "reason": (x.reason or "")} for x in payload.items],
            max_items=12,
        )
        if not current_items:
            current_items = _normalize_icebreaker_items(
                list(dossier.get("icebreakers") or []),
                max_items=12,
            )
        if not current_items:
            current_items = _fallback_icebreakers(pid)
        index = int(payload.index)
        while len(current_items) <= index:
            current_items.append(_pick_fallback_icebreaker(pid, avoid_drafts=[x["draft"] for x in current_items]))
        llm_settings = _resolve_llm_settings(
            llm_enabled=None,
            llm_provider=None,
            llm_base_url=None,
            llm_model=None,
            llm_api_key=None,
            llm_timeout=None,
            llm_insecure_skip_verify=None,
            llm_system_prompt=None,
        )
        try:
            regenerated, regenerated_meta = _generate_single_icebreaker(
                profile_id=pid,
                source_text=str(dossier.get("source_text") or ""),
                analysis_text=str(dossier.get("analysis_text") or ""),
                llm_settings=llm_settings,
                avoid_drafts=[x["draft"] for i, x in enumerate(current_items) if i != index],
                user_hint=(payload.user_hint or "").strip() or None,
                require_llm=True,
            )
        except RuntimeError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        current_items[index] = regenerated
        sessions.upsert_profile_dossier(
            contact_key=pid,
            display_name=None,
            source_text=None,
            analysis_text=None,
            icebreaker_items=current_items,
            status=None,
            icebreaker_meta=regenerated_meta,
        )
        return {
            "ok": True,
            "profile_id": pid,
            "index": index,
            "item": regenerated,
            "icebreakers": current_items,
        }

    @app.post("/profiles/rename")
    def rename_profile(payload: ProfileRenameRequest) -> dict[str, object]:
        old_id = payload.old_profile_id.strip()
        new_id = payload.new_profile_id.strip()
        try:
            sessions.rename_contact_key(old_key=old_id, new_key=new_id)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return {"ok": True, "old_profile_id": old_id, "new_profile_id": new_id}

    @app.delete("/profiles/{profile_id}")
    def delete_profile(profile_id: str) -> dict[str, object]:
        pid = profile_id.strip()
        if not pid:
            raise HTTPException(status_code=400, detail="profile_id cannot be empty")
        try:
            deleted = bool(sessions.delete_contact_key(contact_key=pid))
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return {"deleted": deleted, "profile_id": pid}

    @app.get("/learning/report")
    def learning_report(profile_id: str | None = Query(default=None)) -> dict[str, object]:
        pid = profile_id.strip() if profile_id else None
        metrics = sessions.report(contact_key=pid)
        approval_counts = sessions.approval_status_counts(contact_key=pid)
        scope = pid or "ALL"
        guide_text = guide_service.read_text(scope) if pid else None
        recent_samples = sessions.recent_approved_edits(scope, limit=5) if pid else []
        score = 0.0
        approved = int(approval_counts.get("approved", 0))
        rejected = int(approval_counts.get("rejected", 0))
        if approved + rejected > 0:
            score = (approved / (approved + rejected)) * 100.0
        _guide_content = guide_text or ""
        return {
            "scope": scope,
            "metrics": metrics,
            "approval_counts": approval_counts,
            "score": round(score, 2),
            "guide_preview": _guide_content[:1200],
            # 展开字段别名，兴容旧客户端
            "guide_text": _guide_content[:1200],
            "content": _guide_content[:1200],
            "recent_approved_samples": [
                {"ai_draft": s.ai_draft, "final_reply": s.final_reply}
                for s in recent_samples
            ],
        }

    @app.post("/llm/test")
    def test_llm(payload: LLMTestRequest) -> dict[str, object]:
        llm_settings = _resolve_llm_settings(
            llm_enabled=payload.llm_enabled,
            llm_provider=payload.llm_provider,
            llm_base_url=payload.llm_base_url,
            llm_model=payload.llm_model,
            llm_api_key=payload.llm_api_key,
            llm_timeout=payload.llm_timeout,
            llm_insecure_skip_verify=payload.llm_insecure_skip_verify,
            llm_system_prompt=payload.llm_system_prompt,
            llm_global_prompt=payload.llm_global_prompt,
            llm_module_profile_prompt=payload.llm_module_profile_prompt,
            llm_module_reply_prompt=payload.llm_module_reply_prompt,
            llm_module_review_prompt=payload.llm_module_review_prompt,
            llm_max_retries=payload.llm_max_retries,
            llm_retry_backoff_ms=payload.llm_retry_backoff_ms,
            llm_fallback_enabled=payload.llm_fallback_enabled,
            llm_fallback_provider=payload.llm_fallback_provider,
            llm_fallback_base_url=payload.llm_fallback_base_url,
            llm_fallback_model=payload.llm_fallback_model,
            llm_fallback_api_key=payload.llm_fallback_api_key,
            llm_fallback_timeout=payload.llm_fallback_timeout,
            llm_thinking_enabled=payload.llm_thinking_enabled,
        )
        if not bool(llm_settings["llm_enabled"]):
            raise HTTPException(status_code=400, detail="llm_enabled is false")
        client = _build_llm_client(
            enabled=bool(llm_settings["llm_enabled"]),
            provider=str(llm_settings["llm_provider"] or ""),
            base_url=str(llm_settings["llm_base_url"] or "") or None,
            model=str(llm_settings["llm_model"] or "") or None,
            api_key=str(llm_settings["llm_api_key"] or "") or None,
            timeout=float(llm_settings["llm_timeout"]),
            insecure_skip_verify=bool(llm_settings["llm_insecure_skip_verify"]),
        thinking_enabled=bool(llm_settings.get("llm_thinking_enabled")),
            system_prompt=_compose_prompt_for_module(llm_settings, "reply", with_knowledge=True),
            **_llm_resilience_kwargs(llm_settings),
        )
        if not client.is_ready():
            raise HTTPException(status_code=400, detail="LLM config incomplete: require model and api_key")
        t0 = time.perf_counter()
        try:
            reply = client.generate_reply(
                strategy_name="reflective_probe",
                profile_id="llm_connectivity_test",
                visible_messages=["你好，很高兴认识你。"],
                profile_guide_text=None,
            )
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"llm test failed: {str(exc)[:300]}") from exc
        elapsed = time.perf_counter() - t0
        logger.info("llm-test timings total=%.3fs model=%s", elapsed, llm_settings.get("llm_model") or "(empty)")
        return {
            "ok": True,
            "latency_seconds": round(elapsed, 3),
            "preview_reply": reply,
            "observability": client.last_observability(),
        }

    @app.post("/vision/roi-suggest")
    def suggest_roi(payload: ROISuggestRequest) -> dict[str, object]:
        vision_settings = _resolve_vision_settings(
            ocr_provider=None,
            vision_provider=payload.vision_provider,
            vision_base_url=payload.vision_base_url,
            vision_model=payload.vision_model,
            vision_api_key=payload.vision_api_key,
            vision_timeout=payload.vision_timeout,
            vision_insecure_skip_verify=payload.vision_insecure_skip_verify,
        )
        image_bytes = decode_image_bytes(payload.image_base64)
        resolved_model = str(vision_settings["vision_model"] or "")
        models_to_try = [resolved_model] if resolved_model else []
        if resolved_model.endswith("-flash"):
            models_to_try.append(resolved_model.removesuffix("-flash"))
        if not models_to_try:
            models_to_try = ["glm-4.6v"]
        roi = None
        last_error: Exception | None = None
        for candidate_model in models_to_try:
            try:
                client = _build_llm_client(
                    enabled=True,
                    provider=str(vision_settings["vision_provider"] or ""),
                    base_url=str(vision_settings["vision_base_url"] or "") or None,
                    model=candidate_model,
                    api_key=str(vision_settings["vision_api_key"] or "") or None,
                    timeout=float(vision_settings["vision_timeout"]),
                    insecure_skip_verify=bool(vision_settings["vision_insecure_skip_verify"]),
                )
                if not client.is_ready():
                    raise HTTPException(status_code=400, detail="vision config incomplete: require model and api_key")
                roi = client.suggest_chat_roi(image_bytes=image_bytes)
                break
            except Exception as exc:
                last_error = exc
                if "unsupported_model" not in str(exc):
                    break
        if roi is None:
            raise HTTPException(status_code=400, detail=f"vision roi failed: {str(last_error)[:320]}") from last_error
        return {"ok": True, "roi": roi}

    @app.get("/settings/roi")
    def get_roi(profile_id: str = Query(..., min_length=1)) -> dict[str, object]:
        profile = profile_id.strip()
        data = load_roi_config()
        roi = data.get(profile)
        return {"profile_id": profile, "roi": roi}

    @app.put("/settings/roi")
    def upsert_roi(payload: ROIUpdateRequest) -> dict[str, object]:
        profile = payload.profile_id.strip()
        data = load_roi_config()
        data[profile] = {
            "x": int(payload.x),
            "y": int(payload.y),
            "w": int(payload.w),
            "h": int(payload.h),
        }
        save_roi_config(data)
        return {"saved": True, "profile_id": profile, "roi": data[profile]}

    @app.post("/approvals/{turn_id}/approve")
    def approve(turn_id: int, payload: ApproveRequest) -> dict[str, object]:
        profile_id = payload.profile_id.strip()
        final_reply = payload.final_reply.strip()
        ai_draft_override = payload.ai_draft.strip() if payload.ai_draft else None
        try:
            approved_turn_id, ai_draft = sessions.approve_turn_by_id(
                turn_id=turn_id,
                contact_key=profile_id,
                final_reply=final_reply,
                ai_draft_override=ai_draft_override,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

        sessions.record_approved_edit(
            contact_key=profile_id,
            ai_draft=ai_draft,
            final_reply=final_reply,
        )
        samples = sessions.recent_approved_edits(profile_id, limit=20)
        guide_path = guide_service.apply_learning(profile_id, samples)
        return {
            "approval_recorded": True,
            "profile_id": profile_id,
            "approved_turn_id": approved_turn_id,
            "guide_path": str(guide_path),
            "sample_count": len(samples),
        }

    @app.post("/approvals/{turn_id}/reject")
    def reject(turn_id: int, payload: RejectRequest) -> dict[str, object]:
        profile_id = payload.profile_id.strip()
        try:
            rejected_turn_id = sessions.reject_turn_by_id(turn_id=turn_id, contact_key=profile_id)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return {
            "rejected": True,
            "profile_id": profile_id,
            "turn_id": rejected_turn_id,
        }

    @app.post("/approvals/{turn_id}/feedback")
    def submit_feedback(turn_id: int, payload: FeedbackRequest) -> dict[str, object]:
        """记录用户对某条回复的主观评分（1-5星），写入 feedback_events 表。"""
        profile_id = payload.profile_id.strip()
        try:
            sessions.mark_feedback(
                turn_id=turn_id,
                contact_key=profile_id,
                rating=payload.rating,
                note=(payload.note or "").strip() or None,
            )
        except Exception as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return {
            "ok": True,
            "turn_id": turn_id,
            "profile_id": profile_id,
            "rating": payload.rating,
        }

    @app.post("/approvals/{turn_id}/reject-regenerate")
    def reject_and_regenerate(turn_id: int, payload: RejectRequest) -> dict[str, object]:
        profile_id = payload.profile_id.strip()
        turn = sessions.get_turn_by_id(turn_id)
        if turn is None:
            raise HTTPException(status_code=404, detail="turn not found")
        try:
            sessions.reject_turn_by_id(turn_id=turn_id, contact_key=profile_id)
        except ValueError as exc:
            err_msg = str(exc)
            # 如果 turn 已经是 rejected 状态，允许幂等重试（继续生成新回复）
            if "is not pending" in err_msg and "rejected" in err_msg:
                pass  # 已经 rejected，跳过，继续重新生成
            else:
                raise HTTPException(status_code=400, detail=err_msg) from exc

        incoming = str(turn.get("incoming_text") or "").strip()
        visible_lines = [line.strip() for line in incoming.splitlines() if line.strip()]
        if not visible_lines and incoming:
            visible_lines = [incoming]
        if not visible_lines:
            visible_lines = ["请根据上下文重写更自然的回复。"]
        state = UIState(
            platform="server_preview",
            contact_id=profile_id,
            contact_name=profile_id,
            visible_messages=visible_lines,
            raw_text=incoming,
        )
        llm_settings = _resolve_llm_settings(
            llm_enabled=None,
            llm_provider=None,
            llm_base_url=None,
            llm_model=None,
            llm_api_key=None,
            llm_timeout=None,
            llm_insecure_skip_verify=None,
            llm_system_prompt=None,
        )
        router = StrategyRouter.from_json_file(Path("config/strategy_routes.json"))
        def _get_approval_stats(pid: str) -> dict | None:
            try:
                counts = sessions.approval_status_counts(contact_key=pid)
                approved = int(counts.get("approved", 0))
                rejected = int(counts.get("rejected", 0))
                # 计算连续拒绝次数（取最近 10 条）
                recent = sessions.list_recent_turn_dicts(contact_key=pid, limit=10)
                consecutive = 0
                for t in reversed(recent):
                    if str(t.get("approval_status") or "") == "rejected":
                        consecutive += 1
                    else:
                        break
                return {"approved": approved, "rejected": rejected, "consecutive_rejects": consecutive}
            except Exception:
                return None

        orchestrator = ReplyOrchestrator(
            adapter=_NullAdapter(),
            strategy=StrategyEngine(
                router=router,
                llm_client=_build_llm_client(
                    enabled=bool(llm_settings["llm_enabled"]),
                    provider=str(llm_settings["llm_provider"] or ""),
                    base_url=str(llm_settings["llm_base_url"] or "") or None,
                    model=str(llm_settings["llm_model"] or "") or None,
                    api_key=str(llm_settings["llm_api_key"] or "") or None,
                    timeout=float(llm_settings["llm_timeout"]),
                    insecure_skip_verify=bool(llm_settings["llm_insecure_skip_verify"]),
        thinking_enabled=bool(llm_settings.get("llm_thinking_enabled")),
                    system_prompt=_compose_prompt_for_module(llm_settings, "reply", with_knowledge=True),
                    **_llm_resilience_kwargs(llm_settings),
                ),
                guide_lookup=guide_service.read_text,
                context_lookup=lambda pid: _build_profile_context_text(sessions, pid),
                dossier_lookup=lambda pid: sessions.get_profile_dossier(contact_key=pid),
                approval_stats_lookup=_get_approval_stats,
                rag_api_key=str(llm_settings["llm_api_key"] or "") or None,
                rag_base_url=str(llm_settings["llm_base_url"] or "") or None,
            ),
            approvals=ApprovalGate(require_manual_approval=True),
            sessions=sessions,
        )
        # 修复：拒绝前先检查是否还有其他 pending turn（非本次被拒绝的）
        # 如果有，则不重新生成，直接返回现有的 pending turn_id
        remaining_pending = sessions.list_pending_approvals(contact_key=profile_id, limit=5)
        other_pending = [p for p in remaining_pending if p["turn_id"] != turn_id]
        if other_pending:
            return {
                "ok": True,
                "rejected_turn_id": turn_id,
                "new_turn_id": other_pending[0]["turn_id"],
                "reply_result": None,
                "skipped_regen": True,
                "skip_reason": "other_pending_exists",
            }
        result = orchestrator.run_once_from_state(state, approved=False, auto_send=False)
        pending = sessions.list_pending_approvals(contact_key=profile_id, limit=1)
        latest_turn_id = pending[0]["turn_id"] if pending else None
        return {
            "ok": True,
            "rejected_turn_id": turn_id,
            "new_turn_id": latest_turn_id,
            "reply_result": result,
        }

    @app.post("/run/reply-preview")
    def run_reply_preview(payload: ReplyPreviewRequest) -> dict[str, object]:
        t0 = time.perf_counter()
        profile_id = payload.profile_id.strip()
        if not profile_id:
            raise HTTPException(status_code=400, detail="profile_id cannot be empty")
        _require_profile_ready(sessions, profile_id)
        vision_settings = _resolve_vision_settings(
            ocr_provider=payload.ocr_provider,
            vision_provider=payload.vision_provider,
            vision_base_url=payload.vision_base_url,
            vision_model=payload.vision_model,
            vision_api_key=payload.vision_api_key,
            vision_timeout=payload.vision_timeout,
            vision_insecure_skip_verify=payload.vision_insecure_skip_verify,
        )

        roi = None
        if payload.roi is not None:
            roi = (payload.roi.x, payload.roi.y, payload.roi.w, payload.roi.h)
        else:
            data = load_roi_config()
            maybe = data.get(profile_id)
            if maybe is not None:
                roi = (int(maybe["x"]), int(maybe["y"]), int(maybe["w"]), int(maybe["h"]))

        image_bytes = decode_image_bytes(payload.image_base64)
        t_decode = time.perf_counter()
        try:
            state = _build_ocr_state_with_provider(
                image_bytes=image_bytes,
                roi=roi,
                ocr_lang=payload.ocr_lang,
                ocr_provider=str(vision_settings["ocr_provider"] or "glm_ocr"),
                vision_provider=str(vision_settings["vision_provider"] or ""),
                vision_base_url=str(vision_settings["vision_base_url"] or "") or None,
                vision_model=str(vision_settings["vision_model"] or "") or None,
                vision_api_key=str(vision_settings["vision_api_key"] or "") or None,
                vision_timeout=float(vision_settings["vision_timeout"]),
                vision_insecure_skip_verify=bool(vision_settings["vision_insecure_skip_verify"]),
            )
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"ocr failed: {str(exc)[:300]}") from exc
        t_ocr = time.perf_counter()
        state.contact_id = profile_id
        state.contact_name = profile_id
        sessions.upsert_contact(contact_key=profile_id, contact_name=profile_id)

        current_text = state.raw_text or "\n".join(state.visible_messages)
        if len(_normalize_text_for_compare(current_text)) < 2:
            raise HTTPException(status_code=400, detail="ocr result is empty; adjust ROI or OCR model")

        latest_text, latest_speaker = _infer_latest_message_heuristic(current_text)
        if str(vision_settings["ocr_provider"] or "").strip().lower() in {"glm_ocr", "vision"}:
            try:
                v_latest, v_speaker, v_conf = _infer_latest_message_with_vision(
                    image_bytes=image_bytes,
                    roi=roi,
                    ocr_lang=payload.ocr_lang,
                    vision_provider=str(vision_settings["vision_provider"] or ""),
                    vision_base_url=str(vision_settings["vision_base_url"] or "") or None,
                    vision_model=str(vision_settings["vision_model"] or "") or None,
                    vision_api_key=str(vision_settings["vision_api_key"] or "") or None,
                    vision_timeout=float(vision_settings["vision_timeout"]),
                    vision_insecure_skip_verify=bool(vision_settings["vision_insecure_skip_verify"]),
                )
                if v_latest:
                    latest_text = v_latest
                if v_conf >= 0.35:
                    latest_speaker = v_speaker
            except Exception as exc:
                logger.info("latest-message vision inference fallback: %s", str(exc)[:180])
        if not latest_text:
            latest_text = _extract_last_visible_line(current_text)
        latest_speaker = _normalize_speaker(latest_speaker)
        if latest_speaker == "unknown" and latest_text:
            last_suggested = sessions.latest_suggested_reply(profile_id) or ""
            if (
                len(_normalize_text_for_compare(last_suggested)) >= 4
                and _normalize_text_for_compare(last_suggested) == _normalize_text_for_compare(latest_text)
            ):
                latest_speaker = "self"
        state.latest_message = latest_text or None
        state.latest_speaker = latest_speaker

        last_incoming = sessions.latest_incoming_text(profile_id)
        last_latest_text = _extract_last_visible_line(last_incoming or "")
        # 如果 OCR 文本包含 [\u5bf9\u65b9]: / [\u6211]: 格式，但最后一行没有 [\u5bf9\u65b9]: 前缀，保守跳过
        if not payload.force_generate and latest_speaker == "unknown":
            has_labeled = bool(re.search(r"^\[\u5bf9\u65b9\]", current_text, re.MULTILINE))
            last_line_is_other = bool(re.match(r"^\[\u5bf9\u65b9\]", latest_text or ""))
            if has_labeled and not last_line_is_other:
                return {
                    "ok": True,
                    "profile_id": profile_id,
                    "roi_used": {"x": roi[0], "y": roi[1], "w": roi[2], "h": roi[3]} if roi else None,
                    "ocr_text": state.raw_text,
                    "skipped": True,
                    "skip_reason": "latest_message_not_from_other",
                    "latest_message": latest_text,
                    "latest_speaker": "self_inferred",
                    "reply_result": None,
                    "pending_turn_id": None,
                }
        if not payload.force_generate and latest_speaker in {"self", "system"}:
            return {
                "ok": True,
                "profile_id": profile_id,
                "roi_used": {"x": roi[0], "y": roi[1], "w": roi[2], "h": roi[3]} if roi else None,
                "ocr_text": state.raw_text,
                "skipped": True,
                "skip_reason": "latest_message_not_from_other",
                "latest_message": latest_text,
                "latest_speaker": latest_speaker,
                "reply_result": None,
                "pending_turn_id": None,
            }
        if (
            not payload.force_generate
            and len(_normalize_text_for_compare(latest_text)) >= 4
            and _normalize_text_for_compare(last_latest_text) == _normalize_text_for_compare(latest_text)
        ):
            return {
                "ok": True,
                "profile_id": profile_id,
                "roi_used": {"x": roi[0], "y": roi[1], "w": roi[2], "h": roi[3]} if roi else None,
                "ocr_text": state.raw_text,
                "skipped": True,
                "skip_reason": "same_latest_message_as_last_turn",
                "latest_message": latest_text,
                "latest_speaker": latest_speaker,
                "reply_result": None,
                "pending_turn_id": None,
            }
        if not payload.force_generate and _should_skip_duplicate(last_incoming, current_text):
            return {
                "ok": True,
                "profile_id": profile_id,
                "roi_used": {"x": roi[0], "y": roi[1], "w": roi[2], "h": roi[3]} if roi else None,
                "ocr_text": state.raw_text,
                "skipped": True,
                "skip_reason": "same_visible_text_as_last_turn",
                "latest_message": latest_text,
                "latest_speaker": latest_speaker,
                "reply_result": None,
                "pending_turn_id": None,
            }
        # 如果当前 profile 已有 pending 话术未处理，不重复生成
        if not payload.force_generate:
            _existing_pending = sessions.list_pending_approvals(contact_key=profile_id, limit=1)
            if _existing_pending:
                _existing_turn_id = _existing_pending[0]["turn_id"]
                return {
                    "ok": True,
                    "profile_id": profile_id,
                    "roi_used": {"x": roi[0], "y": roi[1], "w": roi[2], "h": roi[3]} if roi else None,
                    "ocr_text": state.raw_text,
                    "skipped": True,
                    "skip_reason": "pending_reply_exists",
                    "latest_message": latest_text,
                    "latest_speaker": latest_speaker,
                    "reply_result": None,
                    "pending_turn_id": _existing_turn_id,
                }
        router = StrategyRouter.from_json_file(Path("config/strategy_routes.json"))
        llm_settings = _resolve_llm_settings(
            llm_enabled=payload.llm_enabled,
            llm_provider=payload.llm_provider,
            llm_base_url=payload.llm_base_url,
            llm_model=payload.llm_model,
            llm_api_key=payload.llm_api_key,
            llm_timeout=payload.llm_timeout,
            llm_insecure_skip_verify=payload.llm_insecure_skip_verify,
            llm_system_prompt=payload.llm_system_prompt,
        )

        def _get_approval_stats_preview(pid: str) -> dict | None:
            try:
                counts = sessions.approval_status_counts(contact_key=pid)
                approved = int(counts.get("approved", 0))
                rejected = int(counts.get("rejected", 0))
                recent = sessions.list_recent_turn_dicts(contact_key=pid, limit=10)
                consecutive = 0
                for t in reversed(recent):
                    if str(t.get("approval_status") or "") == "rejected":
                        consecutive += 1
                    else:
                        break
                return {"approved": approved, "rejected": rejected, "consecutive_rejects": consecutive}
            except Exception:
                return None

        orchestrator = ReplyOrchestrator(
            adapter=_NullAdapter(),
            strategy=StrategyEngine(
                router=router,
                llm_client=_build_llm_client(
                    enabled=bool(llm_settings["llm_enabled"]),
                    provider=str(llm_settings["llm_provider"] or ""),
                    base_url=str(llm_settings["llm_base_url"] or "") or None,
                    model=str(llm_settings["llm_model"] or "") or None,
                    api_key=str(llm_settings["llm_api_key"] or "") or None,
                    timeout=float(llm_settings["llm_timeout"]),
                    insecure_skip_verify=bool(llm_settings["llm_insecure_skip_verify"]),
        thinking_enabled=bool(llm_settings.get("llm_thinking_enabled")),
                    system_prompt=_compose_prompt_for_module(llm_settings, "reply", with_knowledge=True),
                    **_llm_resilience_kwargs(llm_settings),
                ),
                guide_lookup=guide_service.read_text,
                context_lookup=lambda pid: _build_profile_context_text(sessions, pid),
                dossier_lookup=lambda pid: sessions.get_profile_dossier(contact_key=pid),
                approval_stats_lookup=_get_approval_stats_preview,
                rag_api_key=str(llm_settings["llm_api_key"] or "") or None,
                rag_base_url=str(llm_settings["llm_base_url"] or "") or None,
            ),
            approvals=ApprovalGate(require_manual_approval=True),
            sessions=sessions,
        )
        result = orchestrator.run_once_from_state(state, approved=False, auto_send=False)
        t_generate = time.perf_counter()
        pending = sessions.list_pending_approvals(contact_key=profile_id, limit=1)
        latest_turn_id = pending[0]["turn_id"] if pending else None
        logger.info(
            "reply-preview timings profile=%s decode=%.3fs ocr=%.3fs generate=%.3fs total=%.3fs",
            profile_id,
            t_decode - t0,
            t_ocr - t_decode,
            t_generate - t_ocr,
            t_generate - t0,
        )
        # 展开 reply_result 中的关键字段到顶层，方便客户端直接读取
        _result_dict = result if isinstance(result, dict) else {}
        _suggested_reply = str(_result_dict.get("reply") or _result_dict.get("suggested_reply") or "").strip()
        _suggestion_items = _normalize_reply_suggestion_items(
            list(_result_dict.get("suggestion_items") or []),
            max_items=3,
        )
        if not _suggestion_items and _suggested_reply:
            _suggestion_items = _fallback_reply_suggestion_items(
                base_reply=_suggested_reply,
                coach_reason="基于当前对话生成的候选回复。",
            )
        _strategy_tag = str(_result_dict.get("strategy") or _result_dict.get("strategy_tag") or "").strip()
        # 生成建议原因（基于策略标签和最新消息）
        _strategy_reasons = {
            "reflective_probe_llm": "对方分享了个人信息，建议用反射式提问加深了解",
            "topic_advance_llm": "对话有良好势头，建议推进话题或提升亲密度",
            "empathy_reopen_llm": "对话有所停滞，建议用共情语气重新开起话题",
            "icebreaker_llm": "初次接触，建议用轻松开场白建立开局",
            "small_talk_llm": "轻松闲聊阶段，建议保持趣味性和互动感",
            "rule_based": "基于规则策略生成，可根据实际情况手动修改",
        }
        _coach_reason = _strategy_reasons.get(_strategy_tag, "")
        if not _coach_reason and latest_speaker == "other":
            _coach_reason = "对方刚发了消息，建议回复要自然、有趣、不要过于热情"
        elif not _coach_reason and latest_speaker == "self":
            _coach_reason = "最新一条是你发的，建议推进话题而不是重复自己"
        return {
            "ok": True,
            "profile_id": profile_id,
            "roi_used": {"x": roi[0], "y": roi[1], "w": roi[2], "h": roi[3]} if roi else None,
            "ocr_text": state.raw_text,
            "skipped": False,
            "latest_message": latest_text,
            "latest_speaker": latest_speaker,
            "reply_result": result,
            "pending_turn_id": latest_turn_id,
            # 顶层兼容字段（方便客户端直接读取，无需解析嵌套 reply_result）
            "suggested_reply": _suggested_reply,
            "suggestion_items": _suggestion_items,
            "drafts": [str(x.get("reply") or "").strip() for x in _suggestion_items if str(x.get("reply") or "").strip()],
            "strategy_tag": _strategy_tag,
            "turn_id": latest_turn_id,
            "coach_reason": _coach_reason,
        }

    @app.post("/run/ocr-preview")
    def run_ocr_preview(payload: OCRPreviewRequest) -> dict[str, object]:
        t0 = time.perf_counter()
        vision_settings = _resolve_vision_settings(
            ocr_provider=payload.ocr_provider,
            vision_provider=payload.vision_provider,
            vision_base_url=payload.vision_base_url,
            vision_model=payload.vision_model,
            vision_api_key=payload.vision_api_key,
            vision_timeout=payload.vision_timeout,
            vision_insecure_skip_verify=payload.vision_insecure_skip_verify,
        )
        roi = None
        if payload.roi is not None:
            roi = (payload.roi.x, payload.roi.y, payload.roi.w, payload.roi.h)
        image_bytes = decode_image_bytes(payload.image_base64)
        t_decode = time.perf_counter()
        try:
            state = _build_ocr_state_with_provider(
                image_bytes=image_bytes,
                roi=roi,
                ocr_lang=payload.ocr_lang,
                ocr_provider=str(vision_settings["ocr_provider"] or "glm_ocr"),
                vision_provider=str(vision_settings["vision_provider"] or ""),
                vision_base_url=str(vision_settings["vision_base_url"] or "") or None,
                vision_model=str(vision_settings["vision_model"] or "") or None,
                vision_api_key=str(vision_settings["vision_api_key"] or "") or None,
                vision_timeout=float(vision_settings["vision_timeout"]),
                vision_insecure_skip_verify=bool(vision_settings["vision_insecure_skip_verify"]),
            )
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"ocr failed: {str(exc)[:300]}") from exc
        t_ocr = time.perf_counter()

        header_name = _extract_header_name(state.raw_text)
        inferred_name = header_name or state.contact_name
        inferred_id = inferred_name or state.contact_id

        logger.info(
            "ocr-preview timings decode=%.3fs ocr=%.3fs total=%.3fs",
            t_decode - t0,
            t_ocr - t_decode,
            t_ocr - t0,
        )
        return {
            "ok": True,
            "roi_used": {"x": roi[0], "y": roi[1], "w": roi[2], "h": roi[3]} if roi else None,
            "ocr_text": state.raw_text,
            "visible_messages": state.visible_messages,
            "inferred_contact_name": inferred_name,
            "inferred_contact_id": inferred_id,
            "inference_source": "header_line" if header_name else "message_heuristic",
        }

    if HAS_MULTIPART:
        @app.post("/profiles/dossier/upload")
        async def upload_profile_dossier(
            profile_id: str = Form(...),
            display_name: str | None = Form(default=None),
            source_text: str | None = Form(default=None),
            user_hint: str | None = Form(default=None),
            images: list[UploadFile] | None = File(default=None),
            image: UploadFile | None = File(default=None),
        ) -> dict[str, object]:
            pid = profile_id.strip()
            if not pid:
                raise HTTPException(status_code=400, detail="profile_id cannot be empty")
            merged_text = (source_text or "").strip()
            uploads: list[UploadFile] = []
            if images:
                uploads.extend(images)
            if image is not None:
                uploads.append(image)
            upload_dir = _profile_upload_dir(pid)
            upload_dir.mkdir(parents=True, exist_ok=True)
            if uploads:
                vision_settings = _resolve_vision_settings(
                    ocr_provider=None,
                    vision_provider=None,
                    vision_base_url=None,
                    vision_model=None,
                    vision_api_key=None,
                    vision_timeout=None,
                    vision_insecure_skip_verify=None,
                )
                client = _build_llm_client(
                    enabled=True,
                    provider=str(vision_settings["vision_provider"] or ""),
                    base_url=str(vision_settings["vision_base_url"] or "") or None,
                    model=str(vision_settings["vision_model"] or "") or None,
                    api_key=str(vision_settings["vision_api_key"] or "") or None,
                    timeout=float(vision_settings["vision_timeout"]),
                    insecure_skip_verify=bool(vision_settings["vision_insecure_skip_verify"]),
                )
                client_ready = client.is_ready()
                for idx, upload in enumerate(uploads, start=1):
                    image_bytes = await upload.read()
                    if not image_bytes:
                        continue
                    ext = Path(str(upload.filename or "")).suffix.lower()
                    if ext not in {".jpg", ".jpeg", ".png", ".webp", ".bmp"}:
                        ext = ".jpg"
                    save_name = f"{int(time.time() * 1000)}_{idx}{ext}"
                    save_path = upload_dir / save_name
                    try:
                        save_path.write_bytes(image_bytes)
                    except Exception:
                        pass
                    if not client_ready:
                        continue
                    try:
                        ocr = client.extract_text_from_image(image_bytes=image_bytes, language_hint="zh")
                        ocr_text = ocr.strip()
                        if not ocr_text:
                            continue
                        filename = str(upload.filename or f"image_{idx}.png")
                        merged_text = f"{merged_text}\n\n[图片OCR#{idx}:{filename}]\n{ocr_text}".strip()
                    except Exception:
                        continue
            llm_settings = _resolve_llm_settings(
                llm_enabled=None,
                llm_provider=None,
                llm_base_url=None,
                llm_model=None,
                llm_api_key=None,
                llm_timeout=None,
                llm_insecure_skip_verify=None,
                llm_system_prompt=None,
            )
            try:
                analysis, analysis_meta = _analyze_profile_source(
                    profile_id=pid,
                    source_text=merged_text,
                    llm_settings=llm_settings,
                    require_llm=True,
                )
                icebreakers, icebreaker_meta = _generate_profile_icebreakers(
                    profile_id=pid,
                    source_text=merged_text,
                    analysis_text=analysis,
                    llm_settings=llm_settings,
                    user_hint=(user_hint or "").strip() or None,
                    require_llm=True,
                )
            except RuntimeError as exc:
                raise HTTPException(status_code=503, detail=str(exc)) from exc
            sessions.upsert_profile_dossier(
                contact_key=pid,
                display_name=(display_name or "").strip() or pid,
                source_text=merged_text,
                analysis_text=analysis,
                icebreaker_items=icebreakers,
                status="ready",
                analysis_meta=analysis_meta,
                icebreaker_meta=icebreaker_meta,
            )
            return {
                "saved": True,
                "profile_id": pid,
                "analysis_text": analysis,
                "icebreakers": icebreakers,
                "status": "ready",
                "uploaded_images": _collect_profile_images(pid),
            }

        @app.post("/settings/knowledge/upload")
        async def upload_knowledge(
            file: UploadFile = File(...),
            title: str | None = Form(default=None),
        ) -> dict[str, object]:
            content = await file.read()
            if not content:
                raise HTTPException(status_code=400, detail="empty upload")
            text = content.decode("utf-8", errors="ignore").strip()
            if not text:
                raise HTTPException(status_code=400, detail="knowledge text is empty after decode")
            item_id = uuid.uuid4().hex[:12]
            safe_name = f"{item_id}.txt"
            dst = _knowledge_dir()
            dst.mkdir(parents=True, exist_ok=True)
            (dst / safe_name).write_text(text, encoding="utf-8")
            items = _list_knowledge_items()
            items.append(
                {
                    "id": item_id,
                    "title": (title or file.filename or item_id).strip()[:120],
                    "filename": safe_name,
                    "size": len(text),
                    "uploaded_at": time.strftime("%Y-%m-%d %H:%M:%S"),
                }
            )
            _save_knowledge_items(items)
            return {"ok": True, "id": item_id, "title": items[-1]["title"]}

        @app.post("/vision/roi-suggest-file")
        async def suggest_roi_file(
            image: UploadFile = File(...),
            vision_provider: str | None = Form(default=None),
            vision_base_url: str | None = Form(default=None),
            vision_model: str | None = Form(default=None),
            vision_api_key: str | None = Form(default=None),
            vision_timeout: float | None = Form(default=None),
            vision_insecure_skip_verify: bool | None = Form(default=None),
        ) -> dict[str, object]:
            image_bytes = await image.read()
            if not image_bytes:
                raise HTTPException(status_code=400, detail="empty image upload")
            vision_settings = _resolve_vision_settings(
                ocr_provider=None,
                vision_provider=vision_provider,
                vision_base_url=vision_base_url,
                vision_model=vision_model,
                vision_api_key=vision_api_key,
                vision_timeout=vision_timeout,
                vision_insecure_skip_verify=vision_insecure_skip_verify,
            )
            resolved_model = str(vision_settings["vision_model"] or "")
            models_to_try = [resolved_model] if resolved_model else []
            if resolved_model.endswith("-flash"):
                models_to_try.append(resolved_model.removesuffix("-flash"))
            if not models_to_try:
                models_to_try = ["glm-4.6v"]
            roi = None
            last_error: Exception | None = None
            for candidate_model in models_to_try:
                try:
                    client = _build_llm_client(
                        enabled=True,
                        provider=str(vision_settings["vision_provider"] or ""),
                        base_url=str(vision_settings["vision_base_url"] or "") or None,
                        model=candidate_model,
                        api_key=str(vision_settings["vision_api_key"] or "") or None,
                        timeout=float(vision_settings["vision_timeout"]),
                        insecure_skip_verify=bool(vision_settings["vision_insecure_skip_verify"]),
                    )
                    if not client.is_ready():
                        raise HTTPException(status_code=400, detail="vision config incomplete: require model and api_key")
                    roi = client.suggest_chat_roi(image_bytes=image_bytes)
                    break
                except Exception as exc:
                    last_error = exc
                    if "unsupported_model" not in str(exc):
                        break
            if roi is None:
                raise HTTPException(status_code=400, detail=f"vision roi failed: {str(last_error)[:320]}") from last_error
            return {"ok": True, "roi": roi}

        @app.post("/run/ocr-preview-file")
        async def run_ocr_preview_file(
            image: UploadFile = File(...),
            ocr_lang: str = Form("ch"),
            ocr_provider: str | None = Form(default=None),
            vision_provider: str | None = Form(default=None),
            vision_base_url: str | None = Form(default=None),
            vision_model: str | None = Form(default=None),
            vision_api_key: str | None = Form(default=None),
            vision_timeout: float | None = Form(default=None),
            vision_insecure_skip_verify: bool | None = Form(default=None),
            roi_x: int | None = Form(default=None),
            roi_y: int | None = Form(default=None),
            roi_w: int | None = Form(default=None),
            roi_h: int | None = Form(default=None),
        ) -> dict[str, object]:
            t0 = time.perf_counter()
            vision_settings = _resolve_vision_settings(
                ocr_provider=ocr_provider,
                vision_provider=vision_provider,
                vision_base_url=vision_base_url,
                vision_model=vision_model,
                vision_api_key=vision_api_key,
                vision_timeout=vision_timeout,
                vision_insecure_skip_verify=vision_insecure_skip_verify,
            )
            roi = _parse_roi_form(roi_x, roi_y, roi_w, roi_h)
            image_bytes = await image.read()
            if not image_bytes:
                raise HTTPException(status_code=400, detail="empty image upload")
            t_decode = time.perf_counter()
            try:
                state = _build_ocr_state_with_provider(
                    image_bytes=image_bytes,
                    roi=roi,
                    ocr_lang=ocr_lang,
                    ocr_provider=str(vision_settings["ocr_provider"] or "glm_ocr"),
                    vision_provider=str(vision_settings["vision_provider"] or ""),
                    vision_base_url=str(vision_settings["vision_base_url"] or "") or None,
                    vision_model=str(vision_settings["vision_model"] or "") or None,
                    vision_api_key=str(vision_settings["vision_api_key"] or "") or None,
                    vision_timeout=float(vision_settings["vision_timeout"]),
                    vision_insecure_skip_verify=bool(vision_settings["vision_insecure_skip_verify"]),
                )
            except Exception as exc:
                raise HTTPException(status_code=400, detail=f"ocr failed: {str(exc)[:300]}") from exc
            t_ocr = time.perf_counter()

            header_name = _extract_header_name(state.raw_text)
            inferred_name = header_name or state.contact_name
            inferred_id = inferred_name or state.contact_id
            logger.info(
                "ocr-preview-file timings read=%.3fs ocr=%.3fs total=%.3fs",
                t_decode - t0,
                t_ocr - t_decode,
                t_ocr - t0,
            )
            return {
                "ok": True,
                "roi_used": {"x": roi[0], "y": roi[1], "w": roi[2], "h": roi[3]} if roi else None,
                "ocr_text": state.raw_text,
                "visible_messages": state.visible_messages,
                "inferred_contact_name": inferred_name,
                "inferred_contact_id": inferred_id,
                "inference_source": "header_line" if header_name else "message_heuristic",
            }

        @app.post("/run/reply-preview-file")
        async def run_reply_preview_file(
            profile_id: str = Form(...),
            image: UploadFile = File(...),
            ocr_lang: str = Form("ch"),
            ocr_provider: str | None = Form(default=None),
            vision_provider: str | None = Form(default=None),
            vision_base_url: str | None = Form(default=None),
            vision_model: str | None = Form(default=None),
            vision_api_key: str | None = Form(default=None),
            vision_timeout: float | None = Form(default=None),
            vision_insecure_skip_verify: bool | None = Form(default=None),
            llm_enabled: bool | None = Form(default=None),
            llm_provider: str | None = Form(default=None),
            llm_base_url: str | None = Form(default=None),
            llm_model: str | None = Form(default=None),
            llm_api_key: str | None = Form(default=None),
            llm_timeout: float | None = Form(default=None),
            llm_insecure_skip_verify: bool | None = Form(default=None),
            llm_system_prompt: str | None = Form(default=None),
            force_generate: bool = Form(default=False),
            roi_x: int | None = Form(default=None),
            roi_y: int | None = Form(default=None),
            roi_w: int | None = Form(default=None),
            roi_h: int | None = Form(default=None),
        ) -> dict[str, object]:
            t0 = time.perf_counter()
            profile_id = profile_id.strip()
            if not profile_id:
                raise HTTPException(status_code=400, detail="profile_id cannot be empty")
            _require_profile_ready(sessions, profile_id)
            vision_settings = _resolve_vision_settings(
                ocr_provider=ocr_provider,
                vision_provider=vision_provider,
                vision_base_url=vision_base_url,
                vision_model=vision_model,
                vision_api_key=vision_api_key,
                vision_timeout=vision_timeout,
                vision_insecure_skip_verify=vision_insecure_skip_verify,
            )

            roi = _parse_roi_form(roi_x, roi_y, roi_w, roi_h)
            if roi is None:
                data = load_roi_config()
                maybe = data.get(profile_id)
                if maybe is not None:
                    roi = (int(maybe["x"]), int(maybe["y"]), int(maybe["w"]), int(maybe["h"]))

            image_bytes = await image.read()
            if not image_bytes:
                raise HTTPException(status_code=400, detail="empty image upload")
            t_read = time.perf_counter()
            try:
                state = _build_ocr_state_with_provider(
                    image_bytes=image_bytes,
                    roi=roi,
                    ocr_lang=ocr_lang,
                    ocr_provider=str(vision_settings["ocr_provider"] or "glm_ocr"),
                    vision_provider=str(vision_settings["vision_provider"] or ""),
                    vision_base_url=str(vision_settings["vision_base_url"] or "") or None,
                    vision_model=str(vision_settings["vision_model"] or "") or None,
                    vision_api_key=str(vision_settings["vision_api_key"] or "") or None,
                    vision_timeout=float(vision_settings["vision_timeout"]),
                    vision_insecure_skip_verify=bool(vision_settings["vision_insecure_skip_verify"]),
                )
            except Exception as exc:
                raise HTTPException(status_code=400, detail=f"ocr failed: {str(exc)[:300]}") from exc
            t_ocr = time.perf_counter()
            state.contact_id = profile_id
            state.contact_name = profile_id
            sessions.upsert_contact(contact_key=profile_id, contact_name=profile_id)

            current_text = state.raw_text or "\n".join(state.visible_messages)
            if len(_normalize_text_for_compare(current_text)) < 2:
                raise HTTPException(status_code=400, detail="ocr result is empty; adjust ROI or OCR model")

            latest_text, latest_speaker = _infer_latest_message_heuristic(current_text)
            if str(vision_settings["ocr_provider"] or "").strip().lower() in {"glm_ocr", "vision"}:
                try:
                    v_latest, v_speaker, v_conf = _infer_latest_message_with_vision(
                        image_bytes=image_bytes,
                        roi=roi,
                        ocr_lang=ocr_lang,
                        vision_provider=str(vision_settings["vision_provider"] or ""),
                        vision_base_url=str(vision_settings["vision_base_url"] or "") or None,
                        vision_model=str(vision_settings["vision_model"] or "") or None,
                        vision_api_key=str(vision_settings["vision_api_key"] or "") or None,
                        vision_timeout=float(vision_settings["vision_timeout"]),
                        vision_insecure_skip_verify=bool(vision_settings["vision_insecure_skip_verify"]),
                    )
                    if v_latest:
                        latest_text = v_latest
                    if v_conf >= 0.35:
                        latest_speaker = v_speaker
                except Exception as exc:
                    logger.info("latest-message vision inference fallback: %s", str(exc)[:180])
            if not latest_text:
                latest_text = _extract_last_visible_line(current_text)
            latest_speaker = _normalize_speaker(latest_speaker)
            if latest_speaker == "unknown" and latest_text:
                last_suggested = sessions.latest_suggested_reply(profile_id) or ""
                if (
                    len(_normalize_text_for_compare(last_suggested)) >= 4
                    and _normalize_text_for_compare(last_suggested) == _normalize_text_for_compare(latest_text)
                ):
                    latest_speaker = "self"
            state.latest_message = latest_text or None
            state.latest_speaker = latest_speaker

            last_incoming = sessions.latest_incoming_text(profile_id)
            last_latest_text = _extract_last_visible_line(last_incoming or "")
            # 如果 OCR 文本包含 [\u5bf9\u65b9]: 格式，但最后一行没有 [\u5bf9\u65b9]: 前缀，保守跳过
            if not force_generate and latest_speaker == "unknown":
                _has_labeled_f = bool(re.search(r"^\[\u5bf9\u65b9\]", current_text, re.MULTILINE))
                _last_is_other_f = bool(re.match(r"^\[\u5bf9\u65b9\]", latest_text or ""))
                if _has_labeled_f and not _last_is_other_f:
                    return {
                        "ok": True,
                        "profile_id": profile_id,
                        "roi_used": {"x": roi[0], "y": roi[1], "w": roi[2], "h": roi[3]} if roi else None,
                        "ocr_text": state.raw_text,
                        "skipped": True,
                        "skip_reason": "latest_message_not_from_other",
                        "latest_message": latest_text,
                        "latest_speaker": "self_inferred",
                        "reply_result": None,
                        "pending_turn_id": None,
                    }
            if not force_generate and latest_speaker in {"self", "system"}:
                logger.info(
                    "reply-preview-file timings profile=%s read=%.3fs ocr=%.3fs total=%.3fs skipped=1 reason=latest_message_not_from_other",
                    profile_id,
                    t_read - t0,
                    t_ocr - t_read,
                    t_ocr - t0,
                )
                return {
                    "ok": True,
                    "profile_id": profile_id,
                    "roi_used": {"x": roi[0], "y": roi[1], "w": roi[2], "h": roi[3]} if roi else None,
                    "ocr_text": state.raw_text,
                    "skipped": True,
                    "skip_reason": "latest_message_not_from_other",
                    "latest_message": latest_text,
                    "latest_speaker": latest_speaker,
                    "reply_result": None,
                    "pending_turn_id": None,
                }
            if (
                not force_generate
                and len(_normalize_text_for_compare(latest_text)) >= 4
                and _normalize_text_for_compare(last_latest_text) == _normalize_text_for_compare(latest_text)
            ):
                logger.info(
                    "reply-preview-file timings profile=%s read=%.3fs ocr=%.3fs total=%.3fs skipped=1 reason=same_latest_message",
                    profile_id,
                    t_read - t0,
                    t_ocr - t_read,
                    t_ocr - t0,
                )
                return {
                    "ok": True,
                    "profile_id": profile_id,
                    "roi_used": {"x": roi[0], "y": roi[1], "w": roi[2], "h": roi[3]} if roi else None,
                    "ocr_text": state.raw_text,
                    "skipped": True,
                    "skip_reason": "same_latest_message_as_last_turn",
                    "latest_message": latest_text,
                    "latest_speaker": latest_speaker,
                    "reply_result": None,
                    "pending_turn_id": None,
                }
            if not force_generate and _should_skip_duplicate(last_incoming, current_text):
                logger.info(
                    "reply-preview-file timings profile=%s read=%.3fs ocr=%.3fs total=%.3fs skipped=1",
                    profile_id,
                    t_read - t0,
                    t_ocr - t_read,
                    t_ocr - t0,
                )
                return {
                    "ok": True,
                    "profile_id": profile_id,
                    "roi_used": {"x": roi[0], "y": roi[1], "w": roi[2], "h": roi[3]} if roi else None,
                    "ocr_text": state.raw_text,
                    "skipped": True,
                    "skip_reason": "same_visible_text_as_last_turn",
                    "latest_message": latest_text,
                    "latest_speaker": latest_speaker,
                    "reply_result": None,
                    "pending_turn_id": None,
                }
            # 如果当前 profile 已有 pending 话术未处理，不重复生成
            if not force_generate:
                _existing_pending_f = sessions.list_pending_approvals(contact_key=profile_id, limit=1)
                if _existing_pending_f:
                    _existing_turn_id_f = _existing_pending_f[0]["turn_id"]
                    return {
                        "ok": True,
                        "profile_id": profile_id,
                        "roi_used": {"x": roi[0], "y": roi[1], "w": roi[2], "h": roi[3]} if roi else None,
                        "ocr_text": state.raw_text,
                        "skipped": True,
                        "skip_reason": "pending_reply_exists",
                        "latest_message": latest_text,
                        "latest_speaker": latest_speaker,
                        "reply_result": None,
                        "pending_turn_id": _existing_turn_id_f,
                    }
            router = StrategyRouter.from_json_file(Path("config/strategy_routes.json"))
            llm_settings = _resolve_llm_settings(
                llm_enabled=llm_enabled,
                llm_provider=llm_provider,
                llm_base_url=llm_base_url,
                llm_model=llm_model,
                llm_api_key=llm_api_key,
                llm_timeout=llm_timeout,
                llm_insecure_skip_verify=llm_insecure_skip_verify,
                llm_system_prompt=llm_system_prompt,
            )

            def _get_approval_stats_file(pid: str) -> dict | None:
                try:
                    counts = sessions.approval_status_counts(contact_key=pid)
                    approved = int(counts.get("approved", 0))
                    rejected = int(counts.get("rejected", 0))
                    recent = sessions.list_recent_turn_dicts(contact_key=pid, limit=10)
                    consecutive = 0
                    for t in reversed(recent):
                        if str(t.get("approval_status") or "") == "rejected":
                            consecutive += 1
                        else:
                            break
                    return {"approved": approved, "rejected": rejected, "consecutive_rejects": consecutive}
                except Exception:
                    return None

            orchestrator = ReplyOrchestrator(
                adapter=_NullAdapter(),
                strategy=StrategyEngine(
                    router=router,
                    llm_client=_build_llm_client(
                        enabled=bool(llm_settings["llm_enabled"]),
                        provider=str(llm_settings["llm_provider"] or ""),
                        base_url=str(llm_settings["llm_base_url"] or "") or None,
                        model=str(llm_settings["llm_model"] or "") or None,
                        api_key=str(llm_settings["llm_api_key"] or "") or None,
                        timeout=float(llm_settings["llm_timeout"]),
                        insecure_skip_verify=bool(llm_settings["llm_insecure_skip_verify"]),
        thinking_enabled=bool(llm_settings.get("llm_thinking_enabled")),
                        system_prompt=_compose_prompt_for_module(llm_settings, "reply", with_knowledge=True),
                        **_llm_resilience_kwargs(llm_settings),
                    ),
                    guide_lookup=guide_service.read_text,
                    context_lookup=lambda pid: _build_profile_context_text(sessions, pid),
                    dossier_lookup=lambda pid: sessions.get_profile_dossier(contact_key=pid),
                    approval_stats_lookup=_get_approval_stats_file,
                    rag_api_key=str(llm_settings["llm_api_key"] or "") or None,
                    rag_base_url=str(llm_settings["llm_base_url"] or "") or None,
                ),
                approvals=ApprovalGate(require_manual_approval=True),
                sessions=sessions,
            )
            result = orchestrator.run_once_from_state(state, approved=False, auto_send=False)
            t_generate = time.perf_counter()
            pending = sessions.list_pending_approvals(contact_key=profile_id, limit=1)
            latest_turn_id = pending[0]["turn_id"] if pending else None
            logger.info(
                "reply-preview-file timings profile=%s read=%.3fs ocr=%.3fs generate=%.3fs total=%.3fs",
                profile_id,
                t_read - t0,
                t_ocr - t_read,
                t_generate - t_ocr,
                t_generate - t0,
            )
            return {
                "ok": True,
                "profile_id": profile_id,
                "roi_used": {"x": roi[0], "y": roi[1], "w": roi[2], "h": roi[3]} if roi else None,
                "ocr_text": state.raw_text,
                "skipped": False,
                "latest_message": latest_text,
                "latest_speaker": latest_speaker,
                "reply_result": result,
                "pending_turn_id": latest_turn_id,
            }
    else:
        logger.warning("python-multipart not installed; file upload OCR endpoints are disabled")

    # ─────────────────────────────────────────────────────────────────────────
    # 用户自身画像模块
    # ─────────────────────────────────────────────────────────────────────────

    # SelfProfileAnalyzeRequest, SelfProfileSaveRequest 已移至模块级别

    SELF_PROFILE_PATH = Path("config/self_profile.json")

    def _load_self_profile() -> dict:
        if not SELF_PROFILE_PATH.exists():
            return {}
        try:
            return json.loads(SELF_PROFILE_PATH.read_text(encoding="utf-8"))
        except Exception:
            return {}

    def _save_self_profile(data: dict) -> None:
        SELF_PROFILE_PATH.parent.mkdir(parents=True, exist_ok=True)
        SELF_PROFILE_PATH.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    @app.get("/self-profile")
    def get_self_profile() -> dict[str, object]:
        """\u8bfb\u53d6\u5f53\u524d\u7528\u6237\u81ea\u8eab\u753b\u50cf"""
        data = _load_self_profile()
        return {"ok": True, "profile": data, "has_profile": bool(data.get("analysis_text"))}

    @app.post("/self-profile/analyze")
    def analyze_self_profile(payload: SelfProfileAnalyzeRequest) -> dict[str, object]:
        """\u4e0a\u4f20\u793e\u4ea4\u5a92\u4f53\u622a\u56fe\u6216\u6587\u672c\uff0c\u751f\u6210\u5bfc\u5e08\u89c6\u89d2\u7684\u81ea\u8eab\u753b\u50cf\u5206\u6790"""
        source_text = (payload.source_text or "").strip()

        # \u5982\u679c\u6709\u56fe\u7247\uff0c\u5148 OCR \u63d0\u53d6\u6587\u672c
        if payload.image_base64:
            vision_settings = _resolve_vision_settings(
                ocr_provider="glm_ocr",
                vision_provider=payload.vision_provider,
                vision_base_url=payload.vision_base_url,
                vision_model=payload.vision_model,
                vision_api_key=payload.vision_api_key,
                vision_timeout=payload.vision_timeout,
                vision_insecure_skip_verify=payload.vision_insecure_skip_verify,
            )
            try:
                image_bytes = base64.b64decode(payload.image_base64.split(",")[-1])
                state = _build_ocr_state_with_provider(
                    image_bytes=image_bytes,
                    roi=None,
                    ocr_lang="ch",
                    ocr_provider="glm_ocr",
                    vision_provider=str(vision_settings["vision_provider"] or ""),
                    vision_base_url=str(vision_settings["vision_base_url"] or "") or None,
                    vision_model=str(vision_settings["vision_model"] or "") or None,
                    vision_api_key=str(vision_settings["vision_api_key"] or "") or None,
                    vision_timeout=float(vision_settings["vision_timeout"]),
                    vision_insecure_skip_verify=bool(vision_settings["vision_insecure_skip_verify"]),
                )
                ocr_text = (state.raw_text or "").strip()
                if ocr_text:
                    source_text = (source_text + "\n" + ocr_text).strip() if source_text else ocr_text
            except Exception as exc:
                logger.warning("self-profile ocr failed: %s", str(exc)[:200])

        if not source_text:
            raise HTTPException(status_code=400, detail="\u8bf7\u63d0\u4f9b\u793e\u4ea4\u5a92\u4f53\u622a\u56fe\u6216\u4e2a\u4eba\u8d44\u6599\u6587\u672c")

        llm_settings = _resolve_llm_settings(
            llm_enabled=None, llm_provider=None, llm_base_url=None,
            llm_model=None, llm_api_key=None, llm_timeout=None,
            llm_insecure_skip_verify=None, llm_system_prompt=None,
        )
        client = _build_llm_client(
            enabled=bool(llm_settings["llm_enabled"]),
            provider=str(llm_settings["llm_provider"] or ""),
            base_url=str(llm_settings["llm_base_url"] or "") or None,
            model=str(llm_settings["llm_model"] or "") or None,
            api_key=str(llm_settings["llm_api_key"] or "") or None,
            timeout=float(llm_settings["llm_timeout"]),
            insecure_skip_verify=bool(llm_settings["llm_insecure_skip_verify"]),
        thinking_enabled=bool(llm_settings.get("llm_thinking_enabled")),
            **_llm_resilience_kwargs(llm_settings),
        )
        if not client.is_ready():
            raise HTTPException(status_code=400, detail="LLM \u672a\u914d\u7f6e\uff0c\u8bf7\u5148\u5728\u6a21\u578b\u914d\u7f6e\u4e2d\u8bbe\u7f6e LLM")

        prompt = (
            "\u4f60\u662f\u4e00\u4f4d\u6df1\u8c19\u7684\u604b\u7231\u5bfc\u5e08\u3002\u8bf7\u57fa\u4e8e\u4ee5\u4e0b\u7528\u6237\u7684\u793e\u4ea4\u5a92\u4f53\u8d44\u6599\uff0c\u4ece\u5bfc\u5e08\u89c6\u89d2\u8f93\u51fa\u4e00\u4efd\u7b80\u6d01\u7684\u81ea\u8eab\u753b\u50cf\u5206\u6790\uff0c\u5305\u542b\uff1a\n"
            "1\uff09\u6027\u683c\u4e0e\u9b45\u529b\u70b9\uff1a\u5206\u6790\u7528\u6237\u7684\u6027\u683c\u7279\u5f81\u3001\u793e\u4ea4\u98ce\u683c\u548c\u5bf9\u5f02\u6027\u7684\u5438\u5f15\u529b\n"
            "2\uff09\u5f31\u70b9\u4e0e\u76f2\u533a\uff1a\u53ef\u80fd\u5f71\u54cd\u604b\u7231\u5173\u7cfb\u7684\u884c\u4e3a\u6a21\u5f0f\u6216\u601d\u7ef4\u5c40\u9650\n"
            "3\uff09\u5bfc\u5e08\u5efa\u8bae\uff1a\u5177\u4f53\u53ef\u64cd\u4f5c\u7684\u81ea\u6211\u63d0\u5347\u5efa\u8bae\uff08\u804a\u5929\u98ce\u683c\u3001\u5c55\u793a\u65b9\u5f0f\u3001\u8981\u907f\u514d\u7684\u8bef\u533a\uff09\n"
            "\u8981\u6c42\uff1a300\u5b57\u4ee5\u5185\uff0c\u4e2d\u6587\uff0c\u76f4\u63a5\u3001\u5b9e\u7528\u3001\u4e0d\u8fc7\u5ea6\u591f\u5986\u3002"
        )
        payload_llm = {
            "model": client.config.model,
            "messages": [
                {"role": "system", "content": prompt},
                {"role": "user", "content": f"\u7528\u6237\u8d44\u6599:\n{source_text[:8000]}"},
            ],
            "thinking": {"type": "disabled"},
            "temperature": 0.4,
            "max_tokens": 600,
        }
        try:
            response = client._post_chat_completions(payload_llm)  # noqa: SLF001
            analysis = client._extract_content(response)  # noqa: SLF001
        except Exception as exc:
            raise HTTPException(status_code=500, detail=f"\u5206\u6790\u5931\u8d25: {str(exc)[:300]}") from exc

        return {
            "ok": True,
            "analysis_text": analysis,
            "source_text": source_text[:2000],
            "display_name": (payload.display_name or "").strip() or "\u6211",
        }

    @app.post("/self-profile/save")
    def save_self_profile(payload: SelfProfileSaveRequest) -> dict[str, object]:
        """\u4fdd\u5b58\u7528\u6237\u81ea\u8eab\u753b\u50cf\uff08\u53ef\u4fee\u6539\u540e\u4fdd\u5b58\uff09"""
        data = _load_self_profile()
        data["display_name"] = (payload.display_name or "").strip() or "\u6211"
        data["analysis_text"] = payload.analysis_text.strip()
        data["source_text"] = (payload.source_text or "").strip()
        data["updated_at"] = time.strftime("%Y-%m-%dT%H:%M:%S")
        _save_self_profile(data)
        return {"ok": True, "profile": data}

    # ─────────────────────────────────────────────────────────────────────────
    # 恋爱导师点评模块
    # ─────────────────────────────────────────────────────────────────────────


    @app.post("/coach/review")
    def coach_review(payload: CoachReviewRequest) -> dict[str, object]:
        """恋爱导师点评：返回 3 条可审批话术 + 理由，可按 user_topic 重生成。"""
        pid = payload.profile_id.strip()
        dossier = sessions.get_profile_dossier(contact_key=pid)
        if not dossier:
            raise HTTPException(status_code=404, detail="请先建档该聊天对象的 Profile")

        turns = sessions.list_recent_turn_dicts(contact_key=pid, limit=20)
        self_profile = _load_self_profile()
        focus_turn: dict[str, object] | None = None
        if payload.turn_id is not None:
            maybe_turn = sessions.get_turn_by_id(int(payload.turn_id))
            if maybe_turn is None:
                raise HTTPException(status_code=404, detail="turn not found")
            if str(maybe_turn.get("profile_id") or "") != pid:
                raise HTTPException(status_code=400, detail="turn does not belong to profile")
            focus_turn = maybe_turn

        llm_settings = _resolve_llm_settings(
            llm_enabled=None, llm_provider=None, llm_base_url=None,
            llm_model=None, llm_api_key=None, llm_timeout=None,
            llm_insecure_skip_verify=None, llm_system_prompt=None,
        )
        client = _build_llm_client(
            enabled=bool(llm_settings["llm_enabled"]),
            provider=str(llm_settings["llm_provider"] or ""),
            base_url=str(llm_settings["llm_base_url"] or "") or None,
            model=str(llm_settings["llm_model"] or "") or None,
            api_key=str(llm_settings["llm_api_key"] or "") or None,
            timeout=float(llm_settings["llm_timeout"]),
            insecure_skip_verify=bool(llm_settings["llm_insecure_skip_verify"]),
        thinking_enabled=bool(llm_settings.get("llm_thinking_enabled")),
            system_prompt=_compose_prompt_for_module(llm_settings, "review", with_knowledge=True),
            **_llm_resilience_kwargs(llm_settings),
        )
        if not client.is_ready():
            raise HTTPException(status_code=400, detail="LLM 未配置")

        dossier_text = str(dossier.get("analysis_text") or "").strip()
        source_text = str(dossier.get("source_text") or "").strip()
        history_lines = []
        for t in reversed(turns[-20:]):
            inc = str(t.get("incoming_text") or "").strip()
            rep = str(t.get("suggested_reply") or "").strip()
            status = str(t.get("approval_status") or "pending")
            if inc:
                history_lines.append(f"[对方] {inc}")
            if rep:
                history_lines.append(f"[我/{status}] {rep}")
        history_text = "\n".join(history_lines[-40:]) if history_lines else "暂无聊天记录"
        self_analysis = str(self_profile.get("analysis_text") or "").strip()

        incoming_focus = ""
        base_suggested = ""
        if focus_turn is not None:
            incoming_focus = str(focus_turn.get("incoming_text") or "").strip()
            base_suggested = str(focus_turn.get("suggested_reply") or "").strip()
        elif turns:
            latest_turn = turns[0]
            incoming_focus = str(latest_turn.get("incoming_text") or "").strip()
            base_suggested = str(latest_turn.get("suggested_reply") or "").strip()

        coach_reason = ""
        if base_suggested:
            coach_reason = "当前草稿可用，但建议准备多种语气版本，便于人工审批时选择。"
        if payload.user_topic:
            coach_reason = "已按你的话题意图重排策略，重点保证自然和可继续。"

        task_instruction = (
            "你是恋爱聊天导师，任务是给审批台提供可直接发送的话术备选。\n"
            "必须输出严格 JSON，不要 Markdown，不要额外文本，格式如下：\n"
            "{\"coach_comment\":\"...\",\"suggestion_items\":[{\"reply\":\"...\",\"reason\":\"...\"},{\"reply\":\"...\",\"reason\":\"...\"},{\"reply\":\"...\",\"reason\":\"...\"}]}\n"
            "要求：\n"
            "1) suggestion_items 必须恰好 3 条；\n"
            "2) 每条 reply 为 8~60 字，口语化，不油腻，不说教；\n"
            "3) 每条 reason 为一句具体解释，说明为何此时适用；\n"
            "4) 若用户给了 user_topic，三条都要围绕该意图；\n"
            "5) 若信息不足，仍需给 3 条可执行回复。"
        )
        user_content = (
            f"聊天对象 ({pid}) 画像:\n{dossier_text[:2000]}\n\n"
            f"资料:\n{source_text[:1200]}\n\n"
            f"近期聊天记录:\n{history_text}\n\n"
            + (f"我的自身画像:\n{self_analysis[:800]}\n\n" if self_analysis else "")
            + (f"当前审批 turn_id: {payload.turn_id}\n" if payload.turn_id else "")
            + (f"当前最新收到消息:\n{incoming_focus[:500]}\n\n" if incoming_focus else "")
            + (f"当前草稿:\n{base_suggested[:500]}\n\n" if base_suggested else "")
            + (f"用户话题思路:\n{payload.user_topic}\n\n" if payload.user_topic else "")
            + "请返回 JSON。"
        )

        final_system_prompt, _review_rag_meta = _build_task_system_prompt(
            llm_settings=llm_settings,
            module_key="review",
            task_instruction=task_instruction,
            rag_query=f"{pid}\n{dossier_text[:2000]}\n{source_text[:2000]}\n{history_text[:2000]}\n{payload.user_topic or ''}",
            knowledge_limit=4000,
        )
        payload_llm = {
            "model": client.config.model,
            "messages": [
                {"role": "system", "content": final_system_prompt},
                {"role": "user", "content": user_content},
            ],
            "thinking": {"type": "disabled"},
            "temperature": 0.5,
            "max_tokens": 700,
        }
        try:
            response = client._post_chat_completions(payload_llm)  # noqa: SLF001
            review_text = client._extract_content(response)  # noqa: SLF001
        except Exception as exc:
            raise HTTPException(status_code=500, detail=f"点评生成失败: {str(exc)[:300]}") from exc

        coach_comment = ""
        suggestion_items: list[dict[str, str]] = []
        try:
            parsed = _parse_json_text(review_text)
            if isinstance(parsed, dict):
                coach_comment = str(parsed.get("coach_comment") or "").strip()
                raw_items = parsed.get("suggestion_items") or parsed.get("suggestions") or []
                if isinstance(raw_items, list):
                    suggestion_items = _normalize_reply_suggestion_items(
                        [x for x in raw_items if isinstance(x, dict)],
                        max_items=3,
                    )
        except Exception:
            suggestion_items = []

        if not suggestion_items:
            extracted: list[dict[str, str]] = []
            for line in review_text.splitlines():
                txt = line.strip()
                if not txt:
                    continue
                if (txt.startswith(("「", "“", '"')) or
                        (len(txt) > 2 and txt[0].isdigit() and txt[1] in ".）)、")):
                    clean = txt.lstrip("0123456789.）)、").strip().strip('「」“”"').strip()
                    if len(clean) >= 4:
                        extracted.append({"reply": clean, "reason": "基于当前上下文抽取出的可执行话术。"})
            suggestion_items = _normalize_reply_suggestion_items(extracted, max_items=3)

        if not suggestion_items:
            suggestion_items = _fallback_reply_suggestion_items(
                base_reply=base_suggested,
                coach_reason=coach_reason,
                user_topic=payload.user_topic,
            )
        else:
            while len(suggestion_items) < 3:
                for row in _fallback_reply_suggestion_items(
                    base_reply=base_suggested,
                    coach_reason=coach_reason,
                    user_topic=payload.user_topic,
                ):
                    if len(suggestion_items) >= 3:
                        break
                    suggestion_items.append(row)
            suggestion_items = suggestion_items[:3]

        suggestions = [str(x.get("reply") or "").strip() for x in suggestion_items if str(x.get("reply") or "").strip()]
        if not coach_comment:
            coach_comment = coach_reason or "给你 3 条不同语气的建议，先选最贴近你当下意图的一条。"

        return {
            "ok": True,
            "profile_id": pid,
            "review_text": review_text,
            "coach_comment": coach_comment,
            "suggestion_items": suggestion_items,
            "suggestions": suggestions[:3],
            "has_user_topic": bool(payload.user_topic),
        }


    return app


app = create_app()
class _SessionStoreLike(Protocol):
    def get_profile_dossier(self, *, contact_key: str) -> dict[str, object] | None: ...
    def list_recent_turn_dicts(self, *, contact_key: str, limit: int = 50) -> list[dict[str, object]]: ...
    def is_profile_ready(self, *, contact_key: str) -> bool: ...
