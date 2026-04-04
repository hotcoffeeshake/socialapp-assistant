from __future__ import annotations

from dataclasses import dataclass


@dataclass(slots=True)
class ApprovalGate:
    """Default safe mode: require manual approval before sending."""

    require_manual_approval: bool = True

    def can_send(self, approved: bool) -> bool:
        if self.require_manual_approval:
            return approved
        return True
