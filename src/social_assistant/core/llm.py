from __future__ import annotations

from dataclasses import dataclass, field
import base64
import json
import ssl
import re
import time
import urllib.error
import urllib.request


@dataclass(slots=True)
class LLMConfig:
    enabled: bool = False
    provider: str = "openai_compatible"
    model: str | None = None
    base_url: str = "https://api.openai.com/v1"
    api_key: str | None = None
    timeout_seconds: float = 30.0
    insecure_skip_verify: bool = False
    user_agent: str = "curl/8.7.1"
    system_prompt: str | None = None
    max_retries: int = 1
    retry_backoff_seconds: float = 0.6
    fallback_enabled: bool = False
    fallback_provider: str | None = None
    fallback_model: str | None = None
    fallback_base_url: str | None = None
    fallback_api_key: str | None = None
    fallback_timeout_seconds: float | None = None
    thinking_enabled: bool = False


@dataclass(slots=True)
class LLMClient:
    config: LLMConfig
    _last_observability: dict[str, object] = field(default_factory=dict, init=False, repr=False)

    def is_ready(self) -> bool:
        if not self.config.enabled:
            return False
        return bool(self.config.model and self.config.api_key)

    def last_observability(self) -> dict[str, object]:
        return dict(self._last_observability)

    def generate_reply(
        self,
        *,
        strategy_name: str,
        profile_id: str,
        visible_messages: list[str],
        latest_message: str | None = None,
        latest_speaker: str | None = None,
        profile_guide_text: str | None = None,
        profile_context_text: str | None = None,
        rag_context: str | None = None,
        conv_state: str | None = None,
    ) -> str:
        items = self.generate_reply_suggestions(
            strategy_name=strategy_name,
            profile_id=profile_id,
            visible_messages=visible_messages,
            latest_message=latest_message,
            latest_speaker=latest_speaker,
            profile_guide_text=profile_guide_text,
            profile_context_text=profile_context_text,
            rag_context=rag_context,
            conv_state=conv_state,
        )
        if not items:
            raise RuntimeError("llm response missing reply suggestions")
        return str(items[0].get("reply") or "").strip()

    def generate_reply_suggestions(
        self,
        *,
        strategy_name: str,
        profile_id: str,
        visible_messages: list[str],
        latest_message: str | None = None,
        latest_speaker: str | None = None,
        profile_guide_text: str | None = None,
        profile_context_text: str | None = None,
        rag_context: str | None = None,
        conv_state: str | None = None,
    ) -> list[dict[str, str]]:
        if not self.is_ready():
            raise RuntimeError("llm client is not configured")
        target_language = self._infer_target_language(
            visible_messages=visible_messages,
            latest_message=latest_message,
        )

        system_prompt = self._build_system_prompt(
            strategy_name=strategy_name,
            profile_id=profile_id,
            profile_guide_text=profile_guide_text,
            conv_state=conv_state,
            target_language=target_language,
        )
        user_prompt = self._build_user_prompt(
            visible_messages,
            latest_message=latest_message,
            latest_speaker=latest_speaker,
            profile_context_text=profile_context_text,
            rag_context=rag_context,
            target_language=target_language,
        )
        payload = {
            "model": self.config.model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "temperature": 0.8,
            "max_tokens": 420,
        }
        payload.update(self._thinking_payload())
        response = self._post_chat_completions(payload)
        content = self._extract_content(response)
        items = self._parse_reply_suggestion_items(content, target_language=target_language)
        if len(items) < 3:
            seed = items[0]["reply"] if items else ""
            for row in self._fallback_reply_suggestion_items(seed=seed, target_language=target_language):
                if len(items) >= 3:
                    break
                if not any(x.get("reply") == row.get("reply") for x in items):
                    items.append(row)
        return items[:3]

    def extract_text_from_image(
        self,
        *,
        image_bytes: bytes,
        language_hint: str = "zh",
    ) -> str:
        if not self.is_ready():
            raise RuntimeError("llm client is not configured")
        prompt = (
            "你是聊天截图OCR引擎。请识别截图中所有聊天气泡的文字内容，并区分说话人。"
            "规则："
            "1. 气泡在屏幕左侧（靠左对齐）= 聊天对象发的，前缀 [对方]: "
            "2. 气泡在屏幕右侧（靠右对齐）= 用户自己发的，前缀 [我]: "
            "3. 居中的系统消息前缀 [系统]: "
            "4. 按时间顺序从上到下逐条输出，每条一行。"
            "5. 不要解释，不要补充，不要加序号，只输出带前缀的对话内容。"
            f"语言提示: {language_hint}。"
        )
        payload = self._build_vision_payload(prompt=prompt, image_bytes=image_bytes, max_tokens=800)
        response = self._post_chat_completions(payload)
        text = self._extract_content(response).strip()
        return text

    def analyze_latest_chat_message(
        self,
        *,
        image_bytes: bytes,
        language_hint: str = "zh",
    ) -> dict[str, object]:
        if not self.is_ready():
            raise RuntimeError("llm client is not configured")
        prompt = (
            "你是聊天截图解析器。请识别截图里最底部最新的一条聊天气泡文字，"
            "并判断是谁发的。严格只返回JSON，不要其他文字。"
            "speaker 只能是: other, self, system, unknown。"
            "输出格式: "
            '{"latest_text":"...","speaker":"other|self|system|unknown","confidence":0.0}'
            f"语言提示: {language_hint}。"
        )
        payload = self._build_vision_payload(prompt=prompt, image_bytes=image_bytes, max_tokens=220)
        response = self._post_chat_completions(payload)
        content = self._extract_content(response).strip()
        return self._parse_latest_message_json(content)

    def analyze_chat_meta(
        self,
        *,
        image_bytes: bytes,
        language_hint: str = "zh",
    ) -> dict[str, object]:
        if not self.is_ready():
            raise RuntimeError("llm client is not configured")
        prompt = (
            "你是聊天截图解析器。请同时识别："
            "1) 聊天窗口顶部的聊天对象名称（contact_name）；"
            "2) 最底部最新一条聊天气泡文字（latest_text）；"
            "3) 最新一条是谁发的（speaker）。"
            "严格只返回JSON，不要其他文字。"
            "speaker 只能是: other, self, system, unknown。"
            "输出格式: "
            '{"contact_name":"...","latest_text":"...","speaker":"other|self|system|unknown","confidence":0.0}'
            f"语言提示: {language_hint}。"
        )
        payload = self._build_vision_payload(prompt=prompt, image_bytes=image_bytes, max_tokens=260)
        response = self._post_chat_completions(payload)
        content = self._extract_content(response).strip()
        return self._parse_chat_meta_json(content)

    def suggest_chat_roi(
        self,
        *,
        image_bytes: bytes,
    ) -> dict[str, int]:
        if not self.is_ready():
            raise RuntimeError("llm client is not configured")
        prompt = (
            "你是移动聊天界面分析器。请输出聊天正文区域ROI，排除状态栏、顶部导航、底部输入框。"
            "严格只返回JSON，不要其他文字。"
            '格式: {"x":int,"y":int,"w":int,"h":int}'
        )
        payload = self._build_vision_payload(prompt=prompt, image_bytes=image_bytes, max_tokens=220)
        response = self._post_chat_completions(payload)
        content = self._extract_content(response).strip()
        return self._parse_roi_json(content)

    def _build_system_prompt(
        self,
        *,
        strategy_name: str,
        profile_id: str,
        profile_guide_text: str | None,
        conv_state: str | None = None,
        target_language: str = "zh",
    ) -> str:
        style_map = {
            "reflective_probe": "Use reflective questions and continue the topic naturally.",
            "playful_light": "Use light playful humor, short lines, no cringe.",
            "concise_direct": "Be concise and direct, prioritize clarity and momentum.",
            "gentle_supportive": "Be warm and supportive, validate feelings before asking.",
        }
        style = style_map.get(strategy_name, style_map["reflective_probe"])
        guide_text = profile_guide_text.strip() if profile_guide_text else "No approved-edit guide yet."
        state_hint = ""
        if conv_state:
            state_labels = {
                "open": "conversation just started, be warm and curious",
                "small_talk": "in light chat, keep it fun and engaging",
                "advance": "good momentum, gently push toward meeting or deeper connection",
                "stall": "conversation stalling, re-engage with empathy or topic change",
            }
            hint = state_labels.get(conv_state, "")
            if hint:
                state_hint = f" Conversation phase hint: {hint}."
        language_rule = "Use Simplified Chinese." if target_language == "zh" else "Use English."
        return (
            "You are a dating chat reply assistant. "
            f"Target profile id: {profile_id}. "
            f"Style rule: {style}{state_hint} "
            f"Approved-edit guide:\\n{guide_text}\\n"
            f"{language_rule} "
            "Generate exactly 3 candidate replies with different strategies: "
            "A) push-pull or playful reversal, B) sincere extension, C) soft transition/invite when appropriate. "
            "Return strict JSON only in this schema: "
            '{"suggestion_items":[{"reply":"...","reason":"..."},{"reply":"...","reason":"..."},{"reply":"...","reason":"..."}]}. '
            "Each reason must be short and practical. "
            "Do not include markdown, code fences, labels, or extra keys."
            + (f" Additional system constraint:\\n{self.config.system_prompt}" if self.config.system_prompt else "")
        )

    def _build_user_prompt(
        self,
        visible_messages: list[str],
        *,
        latest_message: str | None = None,
        latest_speaker: str | None = None,
        profile_context_text: str | None = None,
        rag_context: str | None = None,
        target_language: str = "zh",
    ) -> str:
        last_lines = visible_messages[-8:] if visible_messages else []
        joined = "\\n".join(last_lines)
        latest = (latest_message or "").strip()
        speaker = (latest_speaker or "unknown").strip().lower()
        context_block = ""
        if profile_context_text and profile_context_text.strip():
            context_block = f"\n\nPersistent profile context:\n{profile_context_text.strip()[:6000]}"
        rag_block = ""
        if rag_context and rag_context.strip():
            rag_block = (
                "\n\nRelevant knowledge from dating books (use as reference, do not quote directly):\n"
                + rag_context.strip()[:4000]
            )
        latest_block = ""
        if latest:
            latest_block = (
                "\n\nLatest message signal:\n"
                f"- latest_message: {latest}\n"
                f"- latest_speaker: {speaker}\n"
                "- If latest_speaker is 'other', reply to that message directly.\n"
                "- If latest_speaker is 'self' or 'system', do not repeat your previous reply; instead send one concise topic-progression line.\n"
            )
        return (
            "Below is the recent visible chat text from screen OCR:\n"
            f"{joined}\n\n"
            f"Generate 3 candidate replies now in language={target_language}."
            f"{latest_block}"
            f"{context_block}"
            f"{rag_block}"
        )

    @staticmethod
    def _infer_target_language(*, visible_messages: list[str], latest_message: str | None) -> str:
        probe = (latest_message or "").strip()
        if not probe and visible_messages:
            probe = "\n".join(visible_messages[-3:])
        if not probe:
            return "zh"
        zh_count = len(re.findall(r"[\u4e00-\u9fff]", probe))
        en_count = len(re.findall(r"[A-Za-z]", probe))
        if en_count > zh_count * 2 and en_count >= 8:
            return "en"
        return "zh"

    def _parse_reply_suggestion_items(self, content: str, *, target_language: str) -> list[dict[str, str]]:
        text = (content or "").strip()
        if not text:
            return []

        def _normalize(raw: object) -> list[dict[str, str]]:
            rows: list[object]
            if isinstance(raw, dict):
                maybe = raw.get("suggestion_items") or raw.get("suggestions") or raw.get("candidates")
                rows = maybe if isinstance(maybe, list) else []
            elif isinstance(raw, list):
                rows = raw
            else:
                rows = []
            out: list[dict[str, str]] = []
            for row in rows:
                if isinstance(row, str):
                    reply = row.strip()
                    reason = ""
                elif isinstance(row, dict):
                    reply = str(row.get("reply") or row.get("text") or row.get("draft") or "").strip()
                    reason = str(row.get("reason") or "").strip()
                else:
                    continue
                if not reply:
                    continue
                if not reason:
                    reason = "Fits the current turn naturally." if target_language == "en" else "贴合当前对话节奏。"
                if any(x["reply"] == reply for x in out):
                    continue
                out.append({"reply": reply, "reason": reason})
                if len(out) >= 3:
                    break
            return out

        cleaned = text
        if "```" in cleaned:
            cleaned = re.sub(r"```(?:json)?", "", cleaned, flags=re.IGNORECASE).replace("```", "").strip()

        # 1) Parse as direct JSON payload
        try:
            parsed = json.loads(cleaned)
            normalized = _normalize(parsed)
            if normalized:
                return normalized
        except Exception:
            pass

        # 2) Extract the first JSON object/array from noisy text
        start_obj = cleaned.find("{")
        end_obj = cleaned.rfind("}")
        if start_obj >= 0 and end_obj > start_obj:
            try:
                parsed = json.loads(cleaned[start_obj : end_obj + 1])
                normalized = _normalize(parsed)
                if normalized:
                    return normalized
            except Exception:
                pass
        start_arr = cleaned.find("[")
        end_arr = cleaned.rfind("]")
        if start_arr >= 0 and end_arr > start_arr:
            try:
                parsed = json.loads(cleaned[start_arr : end_arr + 1])
                normalized = _normalize(parsed)
                if normalized:
                    return normalized
            except Exception:
                pass

        # 3) Fallback: one-line items
        out: list[dict[str, str]] = []
        for raw_line in re.split(r"[\r\n]+", cleaned):
            line = re.sub(r"^\s*[\-\*\d\.\)\(]+\s*", "", raw_line).strip()
            if not line:
                continue
            reply = line
            reason = "Fits the current turn naturally." if target_language == "en" else "贴合当前对话节奏。"
            m = re.search(r"(?:理由|reason)\s*[:：]\s*(.+)$", line, flags=re.IGNORECASE)
            if m:
                reason = m.group(1).strip() or reason
                reply = re.sub(r"(?:理由|reason)\s*[:：].+$", "", line, flags=re.IGNORECASE).strip()
            if not reply or any(x["reply"] == reply for x in out):
                continue
            out.append({"reply": reply, "reason": reason})
            if len(out) >= 3:
                break
        return out

    def _fallback_reply_suggestion_items(self, *, seed: str, target_language: str) -> list[dict[str, str]]:
        base = (seed or "").strip()
        if target_language == "en":
            if not base:
                base = "Sounds good. What part matters most to you?"
            return [
                {"reply": base, "reason": "Directly follows the latest message."},
                {"reply": f"{base} What about you?", "reason": "Adds a light follow-up question."},
                {"reply": f"Nice, {base}", "reason": "Softer tone for better warmth."},
            ]
        if not base:
            base = "听起来不错，你最在意哪一部分？"
        return [
            {"reply": base, "reason": "直接回应对方最新一句。"},
            {"reply": f"{base} 你呢？", "reason": "补一层追问，方便对方继续聊。"},
            {"reply": f"哈哈 {base}", "reason": "语气更轻松，降低压迫感。"},
        ]

    def _post_chat_completions(self, payload: dict[str, object]) -> dict[str, object]:
        stats: dict[str, object] = {
            "used_fallback": False,
            "attempts_primary": 0,
            "attempts_fallback": 0,
            "retries_total": 0,
            "errors": [],
            "selected_model": self.config.model,
        }
        primary_payload = dict(payload)
        primary_payload["model"] = self.config.model
        try:
            return self._post_with_retries(
                payload=primary_payload,
                base_url=self.config.base_url,
                api_key=self.config.api_key,
                timeout_seconds=float(self.config.timeout_seconds),
                phase="primary",
                stats=stats,
            )
        except Exception as primary_exc:
            fallback_ready = (
                bool(self.config.fallback_enabled)
                and bool((self.config.fallback_model or "").strip())
                and bool((self.config.fallback_api_key or "").strip())
                and bool((self.config.fallback_base_url or "").strip())
            )
            if not fallback_ready:
                self._last_observability = stats
                raise primary_exc

            stats["used_fallback"] = True
            stats["selected_model"] = self.config.fallback_model
            fallback_payload = dict(payload)
            fallback_payload["model"] = self.config.fallback_model
            try:
                return self._post_with_retries(
                    payload=fallback_payload,
                    base_url=str(self.config.fallback_base_url or self.config.base_url),
                    api_key=str(self.config.fallback_api_key or self.config.api_key or ""),
                    timeout_seconds=float(self.config.fallback_timeout_seconds or self.config.timeout_seconds),
                    phase="fallback",
                    stats=stats,
                )
            except Exception as fallback_exc:
                self._last_observability = stats
                raise RuntimeError(
                    f"llm primary+fallback failed: primary={str(primary_exc)[:220]} ; fallback={str(fallback_exc)[:220]}"
                ) from fallback_exc
        finally:
            self._last_observability = stats

    def _post_with_retries(
        self,
        *,
        payload: dict[str, object],
        base_url: str,
        api_key: str | None,
        timeout_seconds: float,
        phase: str,
        stats: dict[str, object],
    ) -> dict[str, object]:
        retries = max(0, int(self.config.max_retries))
        attempts = retries + 1
        last_exc: Exception | None = None
        for attempt_idx in range(attempts):
            if phase == "fallback":
                stats["attempts_fallback"] = int(stats.get("attempts_fallback", 0)) + 1
            else:
                stats["attempts_primary"] = int(stats.get("attempts_primary", 0)) + 1
            try:
                return self._post_once(
                    payload=payload,
                    base_url=base_url,
                    api_key=api_key,
                    timeout_seconds=timeout_seconds,
                )
            except RuntimeError as exc:
                message = str(exc)
                last_exc = exc
                errors = list(stats.get("errors") or [])
                errors.append(f"{phase}#{attempt_idx + 1}: {message[:180]}")
                stats["errors"] = errors[-8:]
                if not self._is_retryable_message(message):
                    break
                if attempt_idx >= attempts - 1:
                    break
                stats["retries_total"] = int(stats.get("retries_total", 0)) + 1
                delay = max(0.0, float(self.config.retry_backoff_seconds)) * (2 ** attempt_idx)
                if delay > 0:
                    time.sleep(min(delay, 4.0))
        if last_exc is not None:
            raise last_exc
        raise RuntimeError("llm unknown error")

    def _post_once(
        self,
        *,
        payload: dict[str, object],
        base_url: str,
        api_key: str | None,
        timeout_seconds: float,
    ) -> dict[str, object]:
        base = (base_url or "").rstrip("/")
        if not base:
            raise RuntimeError("llm base_url is empty")
        if not api_key:
            raise RuntimeError("llm api_key is empty")
        url = f"{base}/chat/completions"
        request = urllib.request.Request(
            url=url,
            data=json.dumps(payload).encode("utf-8"),
            method="POST",
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
                "Accept": "application/json",
                "User-Agent": self.config.user_agent,
            },
        )
        ssl_context = self._build_ssl_context()
        try:
            with urllib.request.urlopen(
                request,
                timeout=timeout_seconds,
                context=ssl_context,
            ) as response:
                body = response.read().decode("utf-8")
                return json.loads(body)
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="ignore")
            raise RuntimeError(f"llm http error {exc.code}: {detail[:300]}") from exc
        except urllib.error.URLError as exc:
            raise RuntimeError(f"llm network error: {exc.reason}") from exc

    def _is_retryable_message(self, message: str) -> bool:
        lower = (message or "").lower()
        retryable_codes = ("http error 408", "http error 409", "http error 425", "http error 429", "http error 500", "http error 502", "http error 503", "http error 504")
        if any(code in lower for code in retryable_codes):
            return True
        retryable_tokens = (
            "network error",
            "timed out",
            "timeout",
            "connection reset",
            "connection aborted",
            "temporarily unavailable",
        )
        return any(token in lower for token in retryable_tokens)

    def _build_vision_payload(
        self,
        *,
        prompt: str,
        image_bytes: bytes,
        max_tokens: int,
    ) -> dict[str, object]:
        image_b64 = base64.b64encode(image_bytes).decode("ascii")
        return {
            "model": self.config.model,
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": prompt},
                        {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{image_b64}"}},
                    ],
                }
            ],
            "thinking": {"type": "disabled"},
            "temperature": 0.0,
            "max_tokens": max_tokens,
        }

    def _thinking_payload(self) -> dict[str, object]:
        if bool(self.config.thinking_enabled):
            return {"thinking": {"type": "enabled"}}
        return {"thinking": {"type": "disabled"}}

    def _build_ssl_context(self) -> ssl.SSLContext:
        if self.config.insecure_skip_verify:
            return ssl._create_unverified_context()
        try:
            import certifi  # type: ignore
        except Exception:
            return ssl.create_default_context()
        return ssl.create_default_context(cafile=certifi.where())

    def _extract_content(self, response: dict[str, object]) -> str:
        choices = response.get("choices")
        if not isinstance(choices, list) or not choices:
            raise RuntimeError("llm response missing choices")
        first = choices[0]
        if not isinstance(first, dict):
            raise RuntimeError("llm response malformed choice")
        message = first.get("message")
        if not isinstance(message, dict):
            raise RuntimeError("llm response missing message")
        content = message.get("content")
        if isinstance(content, str) and content.strip():
            return content.strip()
        reasoning = message.get("reasoning_content")
        if isinstance(reasoning, str) and reasoning.strip():
            return reasoning.strip()
        raise RuntimeError("llm response has empty content")

    def _parse_roi_json(self, content: str) -> dict[str, int]:
        text = self._extract_json_object_text(content)
        try:
            payload = json.loads(text)
        except Exception as exc:
            raise RuntimeError(f"vision roi parse failed: {content[:160]}") from exc
        if not isinstance(payload, dict):
            raise RuntimeError("vision roi parse failed: json is not object")
        try:
            x = int(payload["x"])
            y = int(payload["y"])
            w = int(payload["w"])
            h = int(payload["h"])
        except Exception as exc:
            raise RuntimeError("vision roi parse failed: missing x/y/w/h") from exc
        if x < 0 or y < 0 or w <= 0 or h <= 0:
            raise RuntimeError("vision roi parse failed: invalid bounds")
        return {"x": x, "y": y, "w": w, "h": h}

    def _parse_latest_message_json(self, content: str) -> dict[str, object]:
        text = self._extract_json_object_text(content)
        try:
            payload = json.loads(text)
        except Exception as exc:
            raise RuntimeError(f"vision latest-message parse failed: {content[:160]}") from exc
        if not isinstance(payload, dict):
            raise RuntimeError("vision latest-message parse failed: json is not object")
        latest_text = str(payload.get("latest_text") or "").strip()
        speaker = str(payload.get("speaker") or "unknown").strip().lower()
        if speaker not in {"other", "self", "system", "unknown"}:
            speaker = "unknown"
        confidence_raw = payload.get("confidence")
        try:
            confidence = float(confidence_raw)
        except Exception:
            confidence = 0.0
        confidence = max(0.0, min(1.0, confidence))
        return {
            "latest_text": latest_text,
            "speaker": speaker,
            "confidence": confidence,
        }

    def _parse_chat_meta_json(self, content: str) -> dict[str, object]:
        text = self._extract_json_object_text(content)
        try:
            payload = json.loads(text)
        except Exception as exc:
            raise RuntimeError(f"vision chat-meta parse failed: {content[:160]}") from exc
        if not isinstance(payload, dict):
            raise RuntimeError("vision chat-meta parse failed: json is not object")
        contact_name = str(payload.get("contact_name") or "").strip()
        latest_text = str(payload.get("latest_text") or "").strip()
        speaker = str(payload.get("speaker") or "unknown").strip().lower()
        if speaker not in {"other", "self", "system", "unknown"}:
            speaker = "unknown"
        confidence_raw = payload.get("confidence")
        try:
            confidence = float(confidence_raw)
        except Exception:
            confidence = 0.0
        confidence = max(0.0, min(1.0, confidence))
        return {
            "contact_name": contact_name,
            "latest_text": latest_text,
            "speaker": speaker,
            "confidence": confidence,
        }

    def _extract_json_object_text(self, content: str) -> str:
        text = (content or "").strip()
        if "```" in text:
            text = re.sub(r"```(?:json)?", "", text, flags=re.IGNORECASE).replace("```", "").strip()
        start = text.find("{")
        end = text.rfind("}")
        if start >= 0 and end >= start:
            text = text[start : end + 1]
        return text
