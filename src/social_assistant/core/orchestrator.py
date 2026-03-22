from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime

from social_assistant.adapters.base import PlatformAdapter, UIState
from social_assistant.core.approval import ApprovalGate
from social_assistant.core.models import ConversationTurn
from social_assistant.core.strategy import StrategyEngine
from social_assistant.storage.session_store import SessionStore


@dataclass(slots=True)
class ReplyOrchestrator:
    adapter: PlatformAdapter
    strategy: StrategyEngine
    approvals: ApprovalGate
    sessions: SessionStore

    def run_once(self, *, approved: bool, auto_send: bool = False) -> dict[str, str | bool]:
        state = self.adapter.read_state()
        return self.run_once_from_state(state, approved=approved, auto_send=auto_send)

    def run_once_from_state(
        self,
        state: UIState,
        *,
        approved: bool,
        auto_send: bool = False,
    ) -> dict[str, str | bool]:
        contact_key = state.contact_id or state.contact_name or "unknown_contact"
        candidate = self.strategy.generate_candidate(state, profile_id=contact_key)
        should_send = auto_send and self.approvals.can_send(approved)

        self.adapter.fill_input(candidate.text)
        if should_send:
            self.adapter.send()

        self.sessions.append_turn(
            ConversationTurn(
                contact_key=contact_key,
                incoming_text=(state.raw_text or "").strip()
                or (state.visible_messages[-1] if state.visible_messages else ""),
                suggested_reply=candidate.text,
                strategy_tag=candidate.strategy_tag,
                generation_source=candidate.generation_source,
                llm_fallback_used=candidate.llm_fallback_used,
                llm_error=candidate.llm_error,
                approved=approved,
                sent=should_send,
                timestamp=datetime.now(UTC),
            )
        )

        return {
            "platform": state.platform,
            "contact": contact_key,
            "reply": candidate.text,
            "approved": approved,
            "sent": should_send,
            "strategy": candidate.strategy_tag,
            "generation_source": candidate.generation_source,
            "llm_fallback_used": candidate.llm_fallback_used,
        }
