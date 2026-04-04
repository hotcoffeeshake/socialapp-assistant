from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

from social_assistant.core.models import ConversationTurn


@dataclass(slots=True)
class SessionStore:
    """In-memory store; replace with SQLite/Postgres in next step."""

    turns_by_contact: dict[str, list[ConversationTurn]] = field(default_factory=dict)

    def append_turn(self, turn: ConversationTurn) -> None:
        self.turns_by_contact.setdefault(turn.contact_key, []).append(turn)

    def recent_history(self, contact_key: str, limit: int = 20) -> list[ConversationTurn]:
        items = self.turns_by_contact.get(contact_key, [])
        return items[-limit:]

    def mark_feedback(
        self,
        contact_key: str,
        feedback: str,
        timestamp: datetime | None = None,
    ) -> None:
        # Placeholder for strategy evaluation labels.
        _ = (contact_key, feedback, timestamp)
