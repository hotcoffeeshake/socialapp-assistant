from __future__ import annotations

from dataclasses import dataclass
import json
import os
from pathlib import Path
from typing import Callable

from social_assistant.adapters.base import UIState
from social_assistant.core.llm import LLMClient
from social_assistant.core.models import ReplyCandidate


# ── 策略与对话阶段的映射关系 ──────────────────────────────────────────────────
# open       → 刚开始，用暖场/破冰策略
# small_talk → 已建立联系，用轻松玩笑或反射探问
# advance    → 有进展信号，用简洁直接推进
# stall      → 陷入停滞，用温和支持或换话题
_STATE_STRATEGY_MAP: dict[str, str] = {
    "open":       "reflective_probe",
    "small_talk": "playful_light",
    "advance":    "concise_direct",
    "stall":      "gentle_supportive",
}

# 每种策略的中文描述，用于 LLM system prompt
STRATEGY_STYLE_MAP: dict[str, str] = {
    "reflective_probe":  "Use reflective questions and continue the topic naturally.",
    "playful_light":     "Use light playful humor, short lines, no cringe.",
    "concise_direct":    "Be concise and direct, prioritize clarity and momentum.",
    "gentle_supportive": "Be warm and supportive, validate feelings before asking.",
}


@dataclass(slots=True)
class StrategyRouter:
    """Route strategy dynamically based on conversation state and learning history."""

    default_strategy: str = "reflective_probe"
    strategy_by_profile_id: dict[str, str] | None = None

    @classmethod
    def from_json_file(cls, path: Path | None) -> "StrategyRouter":
        if path is None or not path.exists():
            return cls()
        payload = json.loads(path.read_text(encoding="utf-8"))
        default_strategy = str(payload.get("default_strategy", "reflective_probe"))
        raw_routes = payload.get("strategy_by_profile_id", {})
        routes: dict[str, str] = {}
        if isinstance(raw_routes, dict):
            for key, value in raw_routes.items():
                if not isinstance(key, str) or not isinstance(value, str):
                    continue
                k = key.strip()
                v = value.strip()
                if k and v:
                    routes[k] = v
        return cls(default_strategy=default_strategy, strategy_by_profile_id=routes)

    def choose(
        self,
        profile_id: str | None,
        *,
        conv_state: str | None = None,
        approval_rate: float | None = None,
        consecutive_rejects: int = 0,
        profile_suggested_strategy: str | None = None,
    ) -> str:
        """
        动态策略选择优先级：
        1. profile 画像中 LLM 建议的策略（最高优先级，来自结构化分析）
        2. 手动配置的 strategy_by_profile_id（静态覆盖）
        3. 对话状态机推断的策略
        4. 学习历史：连续拒绝 >= 3 次则降级到 gentle_supportive
        5. 默认策略
        """
        # 1. profile 画像建议策略
        if profile_suggested_strategy and profile_suggested_strategy.strip() in STRATEGY_STYLE_MAP:
            return profile_suggested_strategy.strip()

        # 2. 手动静态配置
        if profile_id and self.strategy_by_profile_id and profile_id in self.strategy_by_profile_id:
            return self.strategy_by_profile_id[profile_id]

        # 3. 对话状态机
        if conv_state and conv_state in _STATE_STRATEGY_MAP:
            state_strategy = _STATE_STRATEGY_MAP[conv_state]
            # 4. 学习历史修正：连续拒绝太多说明当前策略不对，降级
            if consecutive_rejects >= 3:
                return "gentle_supportive"
            return state_strategy

        # 4. 兜底：连续拒绝降级
        if consecutive_rejects >= 3:
            return "gentle_supportive"

        return self.default_strategy


@dataclass(slots=True)
class StrategyEngine:
    """Rule-based starter engine before plugging in LLM + experiments."""

    router: StrategyRouter | None = None
    llm_client: LLMClient | None = None
    guide_lookup: Callable[[str], str | None] | None = None
    context_lookup: Callable[[str], str | None] | None = None
    # 新增：用于获取 profile 结构化画像的回调
    dossier_lookup: Callable[[str], dict | None] | None = None
    # 新增：用于获取审批统计的回调（返回 {"approved": int, "rejected": int, "consecutive_rejects": int}）
    approval_stats_lookup: Callable[[str], dict | None] | None = None
    # RAG 检索用的 OpenAI API Key（可选，不传则跳过 RAG）
    rag_api_key: str | None = None
    rag_base_url: str | None = None

    def generate_candidate(self, state: UIState, profile_id: str | None = None) -> ReplyCandidate:
        profile_key = profile_id or "unknown_profile"

        # ── 动态策略选择 ──────────────────────────────────────────────────────
        conv_state, approval_rate, consecutive_rejects, suggested_strategy = \
            self._gather_routing_signals(state, profile_key)

        strategy_name = self._pick_strategy(
            profile_id=profile_key,
            conv_state=conv_state,
            approval_rate=approval_rate,
            consecutive_rejects=consecutive_rejects,
            profile_suggested_strategy=suggested_strategy,
        )

        # ── RAG 知识检索 ──────────────────────────────────────────────────────
        rag_result = self._retrieve_rag_context(state, profile_key)
        rag_context = str(rag_result.get("context") or "").strip() or None

        llm_candidate, llm_error = self._try_generate_with_llm(
            strategy_name=strategy_name,
            profile_id=profile_key,
            visible_messages=state.visible_messages,
            latest_message=(state.latest_message or "").strip() or None,
            latest_speaker=(state.latest_speaker or "").strip() or None,
            profile_guide_text=self._load_guide_text(profile_key),
            profile_context_text=self._load_context_text(profile_key),
            rag_context=rag_context,
            conv_state=conv_state,
        )
        if llm_candidate is not None:
            llm_candidate.rag_used = bool(rag_result.get("hit_count", 0))
            llm_candidate.rag_hit_count = int(rag_result.get("hit_count", 0))
            llm_candidate.rag_top_score = float(rag_result.get("top_score", 0.0))
            llm_candidate.rag_sources = list(rag_result.get("sources") or [])
            return llm_candidate
        if not state.visible_messages:
            text = "嗨，刚看到你，今天过得怎么样？"
            return ReplyCandidate(
                text=text,
                strategy_tag="warm_open",
                rationale="No visible context, use neutral opener.",
                suggestion_items=self._rule_suggestion_items(text=text, strategy_name="warm_open"),
                generation_source="rule",
                llm_fallback_used=llm_error is not None,
                llm_error=llm_error,
                rag_used=bool(rag_result.get("hit_count", 0)),
                rag_hit_count=int(rag_result.get("hit_count", 0)),
                rag_top_score=float(rag_result.get("top_score", 0.0)),
                rag_sources=list(rag_result.get("sources") or []),
            )

        last_line = (state.latest_message or "").strip()
        if not last_line and state.visible_messages:
            last_line = state.visible_messages[-1]
        clipped = last_line[:24]
        if strategy_name == "concise_direct":
            text = f'看到你说“{clipped}”，你更倾向怎么安排？'
            return ReplyCandidate(
                text=text,
                strategy_tag="concise_direct",
                rationale="Short and direct follow-up for fast progression.",
                suggestion_items=self._rule_suggestion_items(text=text, strategy_name="concise_direct"),
                generation_source="rule",
                llm_fallback_used=llm_error is not None,
                llm_error=llm_error,
                rag_used=bool(rag_result.get("hit_count", 0)),
                rag_hit_count=int(rag_result.get("hit_count", 0)),
                rag_top_score=float(rag_result.get("top_score", 0.0)),
                rag_sources=list(rag_result.get("sources") or []),
            )
        if strategy_name == "playful_light":
            text = f'你这句“{clipped}”有点意思，我给你三秒解释下细节？'
            return ReplyCandidate(
                text=text,
                strategy_tag="playful_light",
                rationale="Light playful tone to keep chat momentum.",
                suggestion_items=self._rule_suggestion_items(text=text, strategy_name="playful_light"),
                generation_source="rule",
                llm_fallback_used=llm_error is not None,
                llm_error=llm_error,
                rag_used=bool(rag_result.get("hit_count", 0)),
                rag_hit_count=int(rag_result.get("hit_count", 0)),
                rag_top_score=float(rag_result.get("top_score", 0.0)),
                rag_sources=list(rag_result.get("sources") or []),
            )
        if strategy_name == "gentle_supportive":
            text = f'你提到“{clipped}”，听起来挺真实的，你现在最在意哪一点？'
            return ReplyCandidate(
                text=text,
                strategy_tag="gentle_supportive",
                rationale="Empathetic style for emotionally sensitive exchanges.",
                suggestion_items=self._rule_suggestion_items(text=text, strategy_name="gentle_supportive"),
                generation_source="rule",
                llm_fallback_used=llm_error is not None,
                llm_error=llm_error,
            )
        text = f"你刚刚提到'{clipped}'，我挺好奇你怎么看？"
        return ReplyCandidate(
            text=text,
            strategy_tag="reflective_probe",
            rationale="Mirror last user message and ask open question.",
            suggestion_items=self._rule_suggestion_items(text=text, strategy_name="reflective_probe"),
            generation_source="rule",
            llm_fallback_used=llm_error is not None,
            llm_error=llm_error,
            rag_used=bool(rag_result.get("hit_count", 0)),
            rag_hit_count=int(rag_result.get("hit_count", 0)),
            rag_top_score=float(rag_result.get("top_score", 0.0)),
            rag_sources=list(rag_result.get("sources") or []),
        )

    def _gather_routing_signals(
        self,
        state: UIState,
        profile_key: str,
    ) -> tuple[str | None, float | None, int, str | None]:
        """收集动态路由所需的信号：对话状态、审批率、连续拒绝次数、画像建议策略"""
        conv_state: str | None = None
        approval_rate: float | None = None
        consecutive_rejects: int = 0
        suggested_strategy: str | None = None

        # 对话状态机推断
        try:
            from social_assistant.core.conversation_state import state_machine
            conv_state = state_machine.infer(
                visible_messages=state.visible_messages,
                turn_count=0,  # 在 server 层会传入真实值，此处兜底
                approval_rate=None,
                consecutive_rejects=0,
            ).value
        except Exception:
            pass

        # 审批统计
        if self.approval_stats_lookup is not None:
            try:
                stats = self.approval_stats_lookup(profile_key)
                if stats:
                    approved = int(stats.get("approved", 0))
                    rejected = int(stats.get("rejected", 0))
                    if approved + rejected > 0:
                        approval_rate = approved / (approved + rejected)
                    consecutive_rejects = int(stats.get("consecutive_rejects", 0))
            except Exception:
                pass

        # profile 画像建议策略
        if self.dossier_lookup is not None:
            try:
                dossier = self.dossier_lookup(profile_key)
                if dossier:
                    suggested_strategy = str(dossier.get("suggested_strategy") or "").strip() or None
            except Exception:
                pass

        return conv_state, approval_rate, consecutive_rejects, suggested_strategy

    def _retrieve_rag_context(self, state: UIState, profile_key: str) -> dict[str, object]:
        """从 RAG 知识库检索与当前对话相关的书籍片段"""
        _ = profile_key
        try:
            from social_assistant.rag.retriever import RAGRetriever
            db_path = Path("data/rag.db")
            if not db_path.exists():
                return {"context": "", "hit_count": 0, "top_score": 0.0, "sources": []}
            # 优先使用传入的 rag_api_key，否则尝试从运行时配置读取
            api_key = self._resolve_rag_api_key()
            if not api_key:
                return {"context": "", "hit_count": 0, "top_score": 0.0, "sources": []}
            retriever = RAGRetriever.build(
                db_path=db_path,
                api_key=api_key,
                base_url=self._resolve_rag_base_url(),
                top_k=4,
                max_chars=2000,
            )
            query = (state.latest_message or "").strip()
            if not query and state.visible_messages:
                query = " ".join(state.visible_messages[-3:])
            if not query:
                return {"context": "", "hit_count": 0, "top_score": 0.0, "sources": []}
            return retriever.retrieve_with_meta(query)
        except Exception:
            return {"context": "", "hit_count": 0, "top_score": 0.0, "sources": []}

    def _resolve_rag_api_key(self) -> str | None:
        # 1) 显式注入
        value = (self.rag_api_key or "").strip()
        if value:
            return value
        # 2) 运行时配置 + provider secret 兜底
        try:
            from social_assistant.api.server import _load_runtime_llm_config, _load_provider_secret  # type: ignore

            cfg = _load_runtime_llm_config()
            direct = str(cfg.get("llm_api_key") or "").strip()
            if direct:
                return direct
            provider = str(cfg.get("llm_provider") or "").strip().lower()
            if provider:
                secret = _load_provider_secret(provider)
                key = str(secret.get("api_key") or "").strip()
                if key:
                    return key
        except Exception:
            pass
        # 3) 环境变量
        env_key = (os.getenv("LLM_API_KEY") or "").strip()
        return env_key or None

    def _resolve_rag_base_url(self) -> str | None:
        value = (self.rag_base_url or "").strip()
        if value:
            return value
        try:
            from social_assistant.api.server import _load_runtime_llm_config, _load_provider_secret  # type: ignore

            cfg = _load_runtime_llm_config()
            direct = str(cfg.get("llm_base_url") or "").strip()
            if direct:
                return direct
            provider = str(cfg.get("llm_provider") or "").strip().lower()
            if provider:
                secret = _load_provider_secret(provider)
                base = str(secret.get("base_url") or "").strip()
                if base:
                    return base
        except Exception:
            pass
        return (os.getenv("LLM_BASE_URL") or "").strip() or None

    def _pick_strategy(
        self,
        profile_id: str | None,
        *,
        conv_state: str | None = None,
        approval_rate: float | None = None,
        consecutive_rejects: int = 0,
        profile_suggested_strategy: str | None = None,
    ) -> str:
        if self.router is None:
            return "reflective_probe"
        return self.router.choose(
            profile_id,
            conv_state=conv_state,
            approval_rate=approval_rate,
            consecutive_rejects=consecutive_rejects,
            profile_suggested_strategy=profile_suggested_strategy,
        )

    def _try_generate_with_llm(
        self,
        *,
        strategy_name: str,
        profile_id: str,
        visible_messages: list[str],
        latest_message: str | None,
        latest_speaker: str | None,
        profile_guide_text: str | None,
        profile_context_text: str | None,
        rag_context: str | None = None,
        conv_state: str | None = None,
    ) -> tuple[ReplyCandidate | None, str | None]:
        if self.llm_client is None or not self.llm_client.is_ready():
            return None, None
        try:
            items = self.llm_client.generate_reply_suggestions(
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
                return None, "llm returned empty suggestion_items"
            text = str(items[0].get("reply") or "").strip()
            if not text:
                return None, "llm first suggestion reply is empty"
        except Exception as exc:
            return None, str(exc)[:240]
        return (
            ReplyCandidate(
                text=text,
                strategy_tag=f"{strategy_name}_llm",
                rationale="Generated by LLM with profile-routed style constraints.",
                suggestion_items=items,
                generation_source="llm",
                llm_fallback_used=False,
                llm_error=None,
            ),
            None,
        )

    def _load_guide_text(self, profile_id: str) -> str | None:
        if self.guide_lookup is None:
            return None
        try:
            return self.guide_lookup(profile_id)
        except Exception:
            return None

    def _load_context_text(self, profile_id: str) -> str | None:
        if self.context_lookup is None:
            return None
        try:
            return self.context_lookup(profile_id)
        except Exception:
            return None

    @staticmethod
    def _rule_suggestion_items(*, text: str, strategy_name: str) -> list[dict[str, str]]:
        base = (text or "").strip()
        if not base:
            return []
        reason_map = {
            "concise_direct": "直接推进，减少来回试探。",
            "playful_light": "轻松调侃，提升互动感。",
            "gentle_supportive": "先共情再追问，更稳。",
            "reflective_probe": "反射式提问，利于展开细节。",
            "warm_open": "破冰友好，降低陌生感。",
        }
        base_reason = reason_map.get(strategy_name, "贴合当前对话节奏。")
        variants = [
            (base, base_reason),
            (f"{base} 你呢？", "补一层追问，鼓励对方继续表达。"),
            (f"哈哈 {base}", "语气更松弛，适合陌生人场景。"),
        ]
        out: list[dict[str, str]] = []
        for reply, reason in variants:
            r = reply.strip()
            if not r or any(x.get("reply") == r for x in out):
                continue
            out.append({"reply": r, "reason": reason})
            if len(out) >= 3:
                break
        return out
