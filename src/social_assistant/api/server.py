from __future__ import annotations

import base64
from datetime import UTC, datetime
from io import BytesIO
import json
import logging
import os
from pathlib import Path
import re
import time
import uuid
from typing import Annotated, Protocol
from fastapi import Body, FastAPI, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from social_assistant.adapters.screen_android import AndroidScreenAdapter, PaddleOCRService
from social_assistant.adapters.base import UIState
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


class LLMRuntimeConfigRequest(BaseModel):
    llm_enabled: bool
    llm_provider: str
    llm_base_url: str | None = None
    llm_model: str | None = None
    llm_api_key: str | None = None
    llm_timeout: float = Field(default=30.0, ge=1.0, le=180.0)
    llm_insecure_skip_verify: bool = False
    llm_system_prompt: str | None = None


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

    def fill_input(self, text: str) -> None:
        return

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


def _infer_latest_message_heuristic(raw_text: str) -> tuple[str, str]:
    latest = _extract_last_visible_line(raw_text)
    if not latest:
        return "", "unknown"
    # 支持新格式: [对方]: 和 [我]: 前缀
    if re.match(r"^\[对方\]\s*[::：]", latest):
        content = re.sub(r"^\[对方\]\s*[::：]\s*", "", latest)
        return content, "other"
    if re.match(r"^\[我\]\s*[::：]", latest):
        content = re.sub(r"^\[我\]\s*[::：]\s*", "", latest)
        return content, "self"
    if re.match(r"^\[系统\]\s*[::：]", latest):
        content = re.sub(r"^\[系统\]\s*[::：]\s*", "", latest)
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
) -> LLMClient:
    provider_name = (provider or "openai_compatible").strip() or "openai_compatible"
    secret = _load_provider_secret(provider_name)
    resolved_model = model or secret.get("model") or os.getenv("LLM_MODEL")
    resolved_base_url = base_url or secret.get("base_url") or os.getenv("LLM_BASE_URL", "https://api.openai.com/v1")
    resolved_api_key = api_key or secret.get("api_key") or os.getenv("LLM_API_KEY")
    config = LLMConfig(
        enabled=enabled,
        provider=provider_name,
        model=resolved_model,
        base_url=resolved_base_url,
        api_key=resolved_api_key,
        timeout_seconds=float(timeout),
        insecure_skip_verify=bool(insecure_skip_verify),
        system_prompt=(system_prompt or "").strip() or None,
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
        "llm_system_prompt": None,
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


def _compose_system_prompt_with_knowledge(system_prompt: str | None) -> str | None:
    base = (system_prompt or "").strip()
    knowledge = _load_knowledge_text(limit_chars=12000).strip()
    if not knowledge:
        return base or None
    if base:
        return f"{base}\n\n[Knowledge Base]\n{knowledge}"
    return f"[Knowledge Base]\n{knowledge}"


def _analyze_profile_source(
    *,
    profile_id: str,
    source_text: str,
    llm_settings: dict[str, object],
) -> str:
    text = source_text.strip()
    if not text:
        return "资料为空，尚未生成画像。"
    client = _build_llm_client(
        enabled=bool(llm_settings["llm_enabled"]),
        provider=str(llm_settings["llm_provider"] or ""),
        base_url=str(llm_settings["llm_base_url"] or "") or None,
        model=str(llm_settings["llm_model"] or "") or None,
        api_key=str(llm_settings["llm_api_key"] or "") or None,
        timeout=float(llm_settings["llm_timeout"]),
        insecure_skip_verify=bool(llm_settings["llm_insecure_skip_verify"]),
        system_prompt=_compose_system_prompt_with_knowledge(
            str(llm_settings["llm_system_prompt"] or "") or None
        ),
    )
    if not client.is_ready():
        return (
            "LLM未就绪，先记录原始资料。\n"
            f"资料摘要：{text[:240]}"
        )
    prompt = (
        "你是恋爱聊天助手的建档分析器。基于给定资料输出结构化中文分析，包含：\n"
        "1) 人物画像（性格/沟通风格）\n"
        "2) 兴趣关键词\n"
        "3) 建议开场白3条\n"
        "4) 聊天禁忌/风险点\n"
        "5) 后续跟进策略\n"
        "要求简洁，使用小标题和要点。"
    )
    payload = {
        "model": client.config.model,
        "messages": [
            {"role": "system", "content": prompt},
            {"role": "user", "content": f"profile_id: {profile_id}\n\n资料:\n{text[:12000]}"},
        ],
        "thinking": {"type": "disabled"},
        "temperature": 0.3,
        "max_tokens": 700,
    }
    try:
        response = client._post_chat_completions(payload)  # noqa: SLF001
        return client._extract_content(response)  # noqa: SLF001
    except Exception as exc:
        return f"画像分析失败，已保存原始资料。\n错误：{str(exc)[:200]}"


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
) -> dict[str, str]:
    client = _build_llm_client(
        enabled=bool(llm_settings["llm_enabled"]),
        provider=str(llm_settings["llm_provider"] or ""),
        base_url=str(llm_settings["llm_base_url"] or "") or None,
        model=str(llm_settings["llm_model"] or "") or None,
        api_key=str(llm_settings["llm_api_key"] or "") or None,
        timeout=float(llm_settings["llm_timeout"]),
        insecure_skip_verify=bool(llm_settings["llm_insecure_skip_verify"]),
        system_prompt=_compose_system_prompt_with_knowledge(
            str(llm_settings["llm_system_prompt"] or "") or None
        ),
    )
    if not client.is_ready():
        return _pick_fallback_icebreaker(profile_id, avoid_drafts=avoid_drafts)
    avoid_text = "\n".join([f"- {x}" for x in avoid_drafts if x.strip()][:10]) or "- (无)"
    prompt = (
        "你是恋爱聊天助手。请基于资料与画像生成1条新的破冰话术，并给推荐理由。"
        "要求中文、自然、不过度油腻、话术不超过35字，且避免重复候选。"
        "只返回JSON，不要额外解释。格式："
        '{"draft":"...","reason":"..."}'
    )
    payload = {
        "model": client.config.model,
        "messages": [
            {"role": "system", "content": prompt},
            {
                "role": "user",
                "content": (
                    f"profile_id: {profile_id}\n\n"
                    f"资料:\n{source_text[:7000]}\n\n"
                    f"画像分析:\n{analysis_text[:5000]}\n\n"
                    f"避免重复:\n{avoid_text}"
                ),
            },
        ],
        "thinking": {"type": "disabled"},
        "temperature": 0.7,
        "max_tokens": 320,
    }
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
                    return picked
    except Exception:
        pass
    return _pick_fallback_icebreaker(profile_id, avoid_drafts=avoid_drafts)


def _generate_profile_icebreakers(
    *,
    profile_id: str,
    source_text: str,
    analysis_text: str,
    llm_settings: dict[str, object],
) -> list[dict[str, str]]:
    result: list[dict[str, str]] = []
    for _ in range(3):
        one = _generate_single_icebreaker(
            profile_id=profile_id,
            source_text=source_text,
            analysis_text=analysis_text,
            llm_settings=llm_settings,
            avoid_drafts=[x["draft"] for x in result],
        )
        result.append(one)
    normalized = _normalize_icebreaker_items(result, max_items=3)
    if len(normalized) >= 3:
        return normalized
    return _fallback_icebreakers(profile_id)


def _build_profile_context_text(sessions: _SessionStoreLike, profile_id: str, *, limit_turns: int = 20) -> str:
    dossier = sessions.get_profile_dossier(contact_key=profile_id) or {}
    turns = sessions.list_recent_turn_dicts(contact_key=profile_id, limit=limit_turns)
    lines: list[str] = []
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


def create_app(
    *,
    db_path: Path | None = None,
    storage_backend: str | None = None,
    guide_dir: Path = Path("config/learning_guides"),
    roi_config_path: Path = Path("config/roi_profiles.json"),
) -> FastAPI:
    app = FastAPI(title="Social Assistant Approval API", version="0.1.0")
    ui_dir = Path(__file__).resolve().parent.parent / "ui"
    ui_dist_dir = Path(__file__).resolve().parent.parent / "ui_dist"
    ui_assets_dir = ui_dist_dir / "assets"
    ui_index_path = ui_dist_dir / "index.html"

    if ui_assets_dir.exists():
        app.mount("/assets", StaticFiles(directory=ui_assets_dir), name="ui-assets")

    sessions = create_session_store(db_path=db_path, backend=storage_backend)
    guide_service = LearningGuideService(guide_dir=guide_dir)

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

    def decode_image_bytes(image_base64: str) -> bytes:
        raw = image_base64.strip()
        if "," in raw and raw.lower().startswith("data:"):
            raw = raw.split(",", 1)[1]
        try:
            return base64.b64decode(raw, validate=True)
        except Exception as exc:
            raise HTTPException(status_code=400, detail="invalid image_base64 payload") from exc

    def render_ui_entry(legacy_name: str) -> str:
        if ui_index_path.exists():
            return ui_index_path.read_text(encoding="utf-8")

        legacy_page = ui_dir / legacy_name
        if not legacy_page.exists():
            raise HTTPException(status_code=404, detail=f"{legacy_name} page not found")
        return legacy_page.read_text(encoding="utf-8")

    @app.get("/console", response_class=HTMLResponse)
    def console() -> str:
        return render_ui_entry("approvals.html")

    @app.get("/admin/llm", response_class=HTMLResponse)
    def llm_admin() -> str:
        return render_ui_entry("llm_admin.html")

    @app.get("/admin/settings", response_class=HTMLResponse)
    def settings_admin() -> str:
        return render_ui_entry("llm_admin.html")

    @app.get("/settings/llm")
    def get_llm_settings() -> dict[str, object]:
        cfg = _load_runtime_llm_config()
        key = str(cfg.get("llm_api_key") or "")
        return {
            "llm_enabled": bool(cfg.get("llm_enabled")),
            "llm_provider": cfg.get("llm_provider"),
            "llm_base_url": cfg.get("llm_base_url"),
            "llm_model": cfg.get("llm_model"),
            "llm_timeout": cfg.get("llm_timeout"),
            "llm_insecure_skip_verify": bool(cfg.get("llm_insecure_skip_verify")),
            "llm_system_prompt": cfg.get("llm_system_prompt"),
            "llm_api_key_present": bool(key.strip()),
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
    ) -> dict[str, object]:
        scope = profile_id.strip() if profile_id else None
        items = sessions.list_pending_approvals(contact_key=scope, limit=limit)
        return {"scope": scope or "ALL", "pending_count": len(items), "items": items}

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
        return {
            "profile_id": pid,
            "dossier": dossier,
            "recent_turns": turns,
        }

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
        analysis = _analyze_profile_source(profile_id=pid, source_text=src, llm_settings=llm_settings)
        icebreakers = _generate_profile_icebreakers(
            profile_id=pid,
            source_text=src,
            analysis_text=analysis,
            llm_settings=llm_settings,
        )
        sessions.upsert_profile_dossier(
            contact_key=pid,
            display_name=display_name,
            source_text=src,
            analysis_text=analysis,
            icebreaker_items=icebreakers,
            status="ready",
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
        regenerated = _generate_single_icebreaker(
            profile_id=pid,
            source_text=str(dossier.get("source_text") or ""),
            analysis_text=str(dossier.get("analysis_text") or ""),
            llm_settings=llm_settings,
            avoid_drafts=[x["draft"] for i, x in enumerate(current_items) if i != index],
        )
        current_items[index] = regenerated
        sessions.upsert_profile_dossier(
            contact_key=pid,
            display_name=None,
            source_text=None,
            analysis_text=None,
            icebreaker_items=current_items,
            status=None,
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
            system_prompt=_compose_system_prompt_with_knowledge(
                str(llm_settings["llm_system_prompt"] or "") or None
            ),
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
                    system_prompt=_compose_system_prompt_with_knowledge(
                        str(llm_settings["llm_system_prompt"] or "") or None
                    ),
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
                    system_prompt=_compose_system_prompt_with_knowledge(
                        str(llm_settings["llm_system_prompt"] or "") or None
                    ),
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
                if client.is_ready():
                    for idx, upload in enumerate(uploads, start=1):
                        image_bytes = await upload.read()
                        if not image_bytes:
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
            analysis = _analyze_profile_source(profile_id=pid, source_text=merged_text, llm_settings=llm_settings)
            icebreakers = _generate_profile_icebreakers(
                profile_id=pid,
                source_text=merged_text,
                analysis_text=analysis,
                llm_settings=llm_settings,
            )
            sessions.upsert_profile_dossier(
                contact_key=pid,
                display_name=(display_name or "").strip() or pid,
                source_text=merged_text,
                analysis_text=analysis,
                icebreaker_items=icebreakers,
                status="ready",
            )
            return {
                "saved": True,
                "profile_id": pid,
                "analysis_text": analysis,
                "icebreakers": icebreakers,
                "status": "ready",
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
                        system_prompt=_compose_system_prompt_with_knowledge(
                            str(llm_settings["llm_system_prompt"] or "") or None
                        ),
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
        """
        \u604b\u7231\u5bfc\u5e08\u70b9\u8bc4\uff1a\u57fa\u4e8e\u5df2\u5efa\u6863\u7684\u804a\u5929\u5bf9\u8c61\u8d44\u6599 + \u5386\u53f2\u8bb0\u5f55\uff0c\u751f\u6210\u5bfc\u5e08\u89c6\u89d2\u70b9\u8bc4\u3002
        \u5982\u679c\u4f20\u5165 user_topic\uff0c\u5219\u7ed3\u5408\u8be5\u8bdd\u9898\u601d\u8def\u8fdb\u4e00\u6b65\u4fee\u6539\u5efa\u8bae\u3002
        """
        pid = payload.profile_id.strip()
        dossier = sessions.get_profile_dossier(contact_key=pid)
        if not dossier:
            raise HTTPException(status_code=404, detail="\u8bf7\u5148\u5efa\u6863\u8be5\u804a\u5929\u5bf9\u8c61\u7684 Profile")

        turns = sessions.list_recent_turn_dicts(contact_key=pid, limit=20)
        self_profile = _load_self_profile()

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
            system_prompt=_compose_system_prompt_with_knowledge(None),
        )
        if not client.is_ready():
            raise HTTPException(status_code=400, detail="LLM \u672a\u914d\u7f6e")

        # \u6784\u5efa\u4e0a\u4e0b\u6587
        dossier_text = str(dossier.get("analysis_text") or "").strip()
        source_text = str(dossier.get("source_text") or "").strip()
        history_lines = []
        for t in reversed(turns[-20:]):
            inc = str(t.get("incoming_text") or "").strip()
            rep = str(t.get("suggested_reply") or "").strip()
            status = str(t.get("approval_status") or "pending")
            if inc:
                history_lines.append(f"[\u5bf9\u65b9] {inc}")
            if rep:
                history_lines.append(f"[\u6211/{status}] {rep}")
        history_text = "\n".join(history_lines[-40:]) if history_lines else "\u6682\u65e0\u804a\u5929\u8bb0\u5f55"
        self_analysis = str(self_profile.get("analysis_text") or "").strip()

        # \u6784\u5efa\u5bfc\u5e08 prompt
        if payload.user_topic:
            system_prompt = (
                "\u4f60\u662f\u4e00\u4f4d\u6df1\u8c19\u7684\u604b\u7231\u5bfc\u5e08\u3002\u7528\u6237\u5df2\u63d0\u4f9b\u4e86\u81ea\u5df1\u7684\u8bdd\u9898\u601d\u8def\uff0c\u8bf7\u7ed3\u5408\u804a\u5929\u5bf9\u8c61\u8d44\u6599\u548c\u5386\u53f2\uff0c"
                "\u8f93\u51fa\uff1a1) \u4e00\u53e5\u8bdd\u5bfc\u5e08\u70b9\u8bc4\uff08\u8be5\u601d\u8def\u7684\u4f18\u52a3\uff09\u00b7 2) 2-3\u6761\u5efa\u8bae\u8bdd\u672f\uff08\u7ed3\u5408\u5bf9\u65b9\u753b\u50cf\uff09\u00b7 3) \u6ce8\u610f\u4e8b\u9879\u3002"
                "\u8981\u6c42\uff1a200\u5b57\u4ee5\u5185\uff0c\u76f4\u63a5\u5b9e\u7528\u3002"
            )
            user_content = (
                f"\u804a\u5929\u5bf9\u8c61 ({pid}) \u753b\u50cf:\n{dossier_text[:2000]}\n\n"
                f"\u8d44\u6599:\n{source_text[:1000]}\n\n"
                f"\u8fd1\u671f\u804a\u5929\u8bb0\u5f55:\n{history_text}\n\n"
                + (f"\u6211\u7684\u81ea\u8eab\u753b\u50cf:\n{self_analysis[:800]}\n\n" if self_analysis else "")
                + f"\u7528\u6237\u8bdd\u9898\u601d\u8def:\n{payload.user_topic}"
            )
        else:
            system_prompt = (
                "\u4f60\u662f\u4e00\u4f4d\u6df1\u8c19\u7684\u604b\u7231\u5bfc\u5e08\u3002\u8bf7\u57fa\u4e8e\u804a\u5929\u5bf9\u8c61\u8d44\u6599\u548c\u5386\u53f2\uff0c\u8f93\u51fa\u4e00\u4efd 300 \u5b57\u4ee5\u5185\u7684\u5bfc\u5e08\u70b9\u8bc4\uff0c\u5305\u542b\uff1a"
                "1) \u804a\u5929\u5bf9\u8c61 Profile \u5206\u6790\uff08\u6027\u683c/\u5174\u8da3/\u6c9f\u901a\u98ce\u683c\uff09\u00b7 "
                "2) \u8fc7\u5f80\u804a\u5929\u5185\u5bb9\u548c\u72b6\u6001\u603b\u7ed3\u00b7 "
                "3) \u4e0b\u4e00\u6b65\u601d\u8def\u5efa\u8bae\uff08\u5177\u4f53\u8bdd\u672f\u65b9\u5411\uff09\u3002"
                "\u8981\u6c42\uff1a\u7b80\u6d01\u5b9e\u7528\uff0c\u76f4\u63a5\u544a\u8bc9\u7528\u6237\u5e94\u8be5\u600e\u4e48\u505a\u3002"
            )
            user_content = (
                f"\u804a\u5929\u5bf9\u8c61 ({pid}) \u753b\u50cf:\n{dossier_text[:2000]}\n\n"
                f"\u8d44\u6599:\n{source_text[:1000]}\n\n"
                f"\u8fd1\u671f\u804a\u5929\u8bb0\u5f55:\n{history_text}"
                + (f"\n\n\u6211\u7684\u81ea\u8eab\u753b\u50cf:\n{self_analysis[:800]}" if self_analysis else "")
            )

        payload_llm = {
            "model": client.config.model,
            "messages": [
                {"role": "system", "content": system_prompt},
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
            raise HTTPException(status_code=500, detail=f"\u70b9\u8bc4\u751f\u6210\u5931\u8d25: {str(exc)[:300]}") from exc

        # \u63d0\u53d6\u5efa\u8bae\u8bdd\u672f\uff08\u7b80\u5355\u89e3\u6790\uff1a\u5c06\u5e26\u5f15\u53f7\u6216\u5e26\u6570\u5b57\u7f16\u53f7\u7684\u884c\u4f5c\u4e3a\u8bdd\u672f\uff09
        suggestions: list[str] = []
        for line in review_text.splitlines():
            line = line.strip()
            if not line:
                continue
            # \u5339\u914d "\u300c...\u300d" \u6216 "\u201c...\u201d" \u6216 "\"...\"" \u6216\u5e26\u6570\u5b57\u524d\u7f00\u7684\u884c
            if (line.startswith(("\u300c", "\u201c", '"')) or
                    (len(line) > 2 and line[0].isdigit() and line[1] in ".\uff09)\u3001")):
                clean = line.lstrip("0123456789.\uff09)\u3001").strip().strip('\u300c\u300d\u201c\u201d"').strip()
                if len(clean) >= 4:
                    suggestions.append(clean)

        return {
            "ok": True,
            "profile_id": pid,
            "review_text": review_text,
            "suggestions": suggestions[:5],
            "has_user_topic": bool(payload.user_topic),
        }

    return app


app = create_app()
class _SessionStoreLike(Protocol):
    def get_profile_dossier(self, *, contact_key: str) -> dict[str, object] | None: ...
    def list_recent_turn_dicts(self, *, contact_key: str, limit: int = 50) -> list[dict[str, object]]: ...
    def is_profile_ready(self, *, contact_key: str) -> bool: ...
