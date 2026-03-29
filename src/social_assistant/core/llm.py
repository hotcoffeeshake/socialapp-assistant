from __future__ import annotations

from dataclasses import dataclass
import base64
import json
import ssl
import re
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


@dataclass(slots=True)
class LLMClient:
    config: LLMConfig

    def is_ready(self) -> bool:
        if not self.config.enabled:
            return False
        return bool(self.config.model and self.config.api_key)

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
        if not self.is_ready():
            raise RuntimeError("llm client is not configured")

        system_prompt = self._build_system_prompt(
            strategy_name=strategy_name,
            profile_id=profile_id,
            profile_guide_text=profile_guide_text,
            conv_state=conv_state,
        )
        user_prompt = self._build_user_prompt(
            visible_messages,
            latest_message=latest_message,
            latest_speaker=latest_speaker,
            profile_context_text=profile_context_text,
            rag_context=rag_context,
        )
        payload = {
            "model": self.config.model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "thinking": {"type": "disabled"},
            "temperature": 0.7,
            "max_tokens": 120,
        }
        response = self._post_chat_completions(payload)
        return self._extract_content(response)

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
        return (
            "You are a dating chat reply assistant. "
            f"Target profile id: {profile_id}. "
            f"Style rule: {style}{state_hint} "
            f"Approved-edit guide:\\n{guide_text}\\n"
            "Return exactly one Chinese reply sentence under 35 Chinese characters. "
            "Do not include analysis, labels, emojis, markdown, or quotes."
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
            "Write the next reply now."
            f"{latest_block}"
            f"{context_block}"
            f"{rag_block}"
        )

    def _post_chat_completions(self, payload: dict[str, object]) -> dict[str, object]:
        base = self.config.base_url.rstrip("/")
        url = f"{base}/chat/completions"
        request = urllib.request.Request(
            url=url,
            data=json.dumps(payload).encode("utf-8"),
            method="POST",
            headers={
                "Authorization": f"Bearer {self.config.api_key}",
                "Content-Type": "application/json",
                "Accept": "application/json",
                "User-Agent": self.config.user_agent,
            },
        )
        ssl_context = self._build_ssl_context()
        try:
            with urllib.request.urlopen(
                request,
                timeout=self.config.timeout_seconds,
                context=ssl_context,
            ) as response:
                body = response.read().decode("utf-8")
                return json.loads(body)
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="ignore")
            raise RuntimeError(f"llm http error {exc.code}: {detail[:300]}") from exc
        except urllib.error.URLError as exc:
            raise RuntimeError(f"llm network error: {exc.reason}") from exc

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

    def _extract_json_object_text(self, content: str) -> str:
        text = (content or "").strip()
        if "```" in text:
            text = re.sub(r"```(?:json)?", "", text, flags=re.IGNORECASE).replace("```", "").strip()
        start = text.find("{")
        end = text.rfind("}")
        if start >= 0 and end >= start:
            text = text[start : end + 1]
        return text
