from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime


@dataclass(slots=True)
class ReplyCandidate:
    text: str
    strategy_tag: str
    rationale: str
    generation_source: str = "rule"
    llm_fallback_used: bool = False
    llm_error: str | None = None


@dataclass(slots=True)
class ConversationTurn:
    contact_key: str
    incoming_text: str
    suggested_reply: str
    strategy_tag: str
    generation_source: str
    llm_fallback_used: bool
    llm_error: str | None
    approved: bool
    sent: bool
    timestamp: datetime
