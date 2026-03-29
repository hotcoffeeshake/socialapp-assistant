from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol


@dataclass(slots=True)
class UIState:
    platform: str
    contact_id: str | None
    contact_name: str | None
    visible_messages: list[str]
    raw_text: str
    latest_message: str | None = None
    latest_speaker: str | None = None


class PlatformAdapter(Protocol):
    """Platform capability boundary.

    Each platform (Tinder/Soul/Bumble/others) can decide whether it is
    implemented by web session automation or screen OCR automation.
    """

    def platform_name(self) -> str:
        ...

    def read_state(self) -> UIState:
        """Read the currently visible chat state from screen/web."""
        ...

    def fill_input(self, text: str) -> None:
        """Fill draft into the input box but do not send."""
        ...

    def send(self) -> None:
        """Send already filled content (used only when auto-send enabled)."""
        ...
