from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path
from typing import Callable

from social_assistant.adapters.base import UIState
from social_assistant.core.llm import LLMClient
from social_assistant.core.models import ReplyCandidate


@dataclass(slots=True)
class StrategyRouter:
    """Route strategy by profile_id (profile_id == display name in current phase)."""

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

    def choose(self, profile_id: str | None) -> str:
        if profile_id and self.strategy_by_profile_id and profile_id in self.strategy_by_profile_id:
            return self.strategy_by_profile_id[profile_id]
        return self.default_strategy


@dataclass(slots=True)
class StrategyEngine:
    """Rule-based starter engine before plugging in LLM + experiments."""

    router: StrategyRouter | None = None
    llm_client: LLMClient | None = None
    guide_lookup: Callable[[str], str | None] | None = None
    context_lookup: Callable[[str], str | None] | None = None

    def generate_candidate(self, state: UIState, profile_id: str | None = None) -> ReplyCandidate:
        strategy_name = self._pick_strategy(profile_id)
        profile_key = profile_id or "unknown_profile"
        llm_candidate, llm_error = self._try_generate_with_llm(
            strategy_name=strategy_name,
            profile_id=profile_key,
            visible_messages=state.visible_messages,
            profile_guide_text=self._load_guide_text(profile_key),
            profile_context_text=self._load_context_text(profile_key),
        )
        if llm_candidate is not None:
            return llm_candidate
        if not state.visible_messages:
            return ReplyCandidate(
                text="嗨，刚看到你，今天过得怎么样？",
                strategy_tag="warm_open",
                rationale="No visible context, use neutral opener.",
                generation_source="rule",
                llm_fallback_used=llm_error is not None,
                llm_error=llm_error,
            )

        last_line = state.visible_messages[-1]
        clipped = last_line[:24]
        if strategy_name == "concise_direct":
            return ReplyCandidate(
                text=f"看到你说“{clipped}”，你更倾向怎么安排？",
                strategy_tag="concise_direct",
                rationale="Short and direct follow-up for fast progression.",
                generation_source="rule",
                llm_fallback_used=llm_error is not None,
                llm_error=llm_error,
            )
        if strategy_name == "playful_light":
            return ReplyCandidate(
                text=f"你这句“{clipped}”有点意思，我给你三秒解释下细节？",
                strategy_tag="playful_light",
                rationale="Light playful tone to keep chat momentum.",
                generation_source="rule",
                llm_fallback_used=llm_error is not None,
                llm_error=llm_error,
            )
        if strategy_name == "gentle_supportive":
            return ReplyCandidate(
                text=f"你提到“{clipped}”，听起来挺真实的，你现在最在意哪一点？",
                strategy_tag="gentle_supportive",
                rationale="Empathetic style for emotionally sensitive exchanges.",
                generation_source="rule",
                llm_fallback_used=llm_error is not None,
                llm_error=llm_error,
            )
        return ReplyCandidate(
            text=f"你刚刚提到‘{clipped}’，我挺好奇你怎么看？",
            strategy_tag="reflective_probe",
            rationale="Mirror last user message and ask open question.",
            generation_source="rule",
            llm_fallback_used=llm_error is not None,
            llm_error=llm_error,
        )

    def _pick_strategy(self, profile_id: str | None) -> str:
        if self.router is None:
            return "reflective_probe"
        return self.router.choose(profile_id)

    def _try_generate_with_llm(
        self,
        *,
        strategy_name: str,
        profile_id: str,
        visible_messages: list[str],
        profile_guide_text: str | None,
        profile_context_text: str | None,
    ) -> tuple[ReplyCandidate | None, str | None]:
        if self.llm_client is None or not self.llm_client.is_ready():
            return None, None
        try:
            text = self.llm_client.generate_reply(
                strategy_name=strategy_name,
                profile_id=profile_id,
                visible_messages=visible_messages,
                profile_guide_text=profile_guide_text,
                profile_context_text=profile_context_text,
            )
        except Exception as exc:
            return None, str(exc)[:240]
        return (
            ReplyCandidate(
                text=text,
                strategy_tag=f"{strategy_name}_llm",
                rationale="Generated by LLM with profile-routed style constraints.",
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
