from __future__ import annotations

from dataclasses import dataclass
import base64
import json
import ssl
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
        profile_guide_text: str | None = None,
        profile_context_text: str | None = None,
    ) -> str:
        if not self.is_ready():
            raise RuntimeError("llm client is not configured")

        system_prompt = self._build_system_prompt(
            strategy_name=strategy_name,
            profile_id=profile_id,
            profile_guide_text=profile_guide_text,
        )
        user_prompt = self._build_user_prompt(visible_messages, profile_context_text=profile_context_text)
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
            "你是OCR引擎。请从图片中提取可见文字，按阅读顺序逐行输出。"
            "不要解释，不要补充，不要加序号。"
            f"语言提示: {language_hint}。"
        )
        payload = self._build_vision_payload(prompt=prompt, image_bytes=image_bytes, max_tokens=600)
        response = self._post_chat_completions(payload)
        text = self._extract_content(response).strip()
        return text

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
    ) -> str:
        style_map = {
            "reflective_probe": "Use reflective questions and continue the topic naturally.",
            "playful_light": "Use light playful humor, short lines, no cringe.",
            "concise_direct": "Be concise and direct, prioritize clarity and momentum.",
            "gentle_supportive": "Be warm and supportive, validate feelings before asking.",
        }
        style = style_map.get(strategy_name, style_map["reflective_probe"])
        guide_text = profile_guide_text.strip() if profile_guide_text else "No approved-edit guide yet."
        return (
            "You are a dating chat reply assistant. "
            f"Target profile id: {profile_id}. "
            f"Style rule: {style} "
            f"Approved-edit guide:\\n{guide_text}\\n"
            "Return exactly one Chinese reply sentence under 35 Chinese characters. "
            "Do not include analysis, labels, emojis, markdown, or quotes."
            + (f" Additional system constraint:\\n{self.config.system_prompt}" if self.config.system_prompt else "")
        )

    def _build_user_prompt(self, visible_messages: list[str], profile_context_text: str | None = None) -> str:
        last_lines = visible_messages[-8:] if visible_messages else []
        joined = "\\n".join(last_lines)
        context_block = ""
        if profile_context_text and profile_context_text.strip():
            context_block = f"\n\nPersistent profile context:\n{profile_context_text.strip()[:12000]}"
        return (
            "Below is the recent visible chat text from screen OCR:\n"
            f"{joined}\n\n"
            "Write the next reply now."
            f"{context_block}"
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
        text = content.strip()
        if "```" in text:
            text = text.replace("```json", "").replace("```", "").strip()
        start = text.find("{")
        end = text.rfind("}")
        if start >= 0 and end >= start:
            text = text[start : end + 1]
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
