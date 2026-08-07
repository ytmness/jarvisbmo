from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

from jarvis_contracts.hashing import argument_hash
from jarvis_contracts.ids import new_id
from jarvis_contracts.models import ToolRequest


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


@dataclass
class ConfirmationRecord:
    confirmation_id: str
    action_id: str
    session_id: str
    tool_id: str
    argument_hash: str
    challenge: str
    expires_at: datetime
    used: bool = False
    rejected: bool = False


@dataclass
class ConfirmationStore:
    default_ttl_seconds: int = 60
    _items: dict[str, ConfirmationRecord] = field(default_factory=dict)

    def create(self, request: ToolRequest, *, challenge: str, ttl_seconds: int | None = None) -> ConfirmationRecord:
        ttl = ttl_seconds if ttl_seconds is not None else self.default_ttl_seconds
        record = ConfirmationRecord(
            confirmation_id=new_id("cnf"),
            action_id=request.action_id,
            session_id=request.session_id,
            tool_id=request.tool_id,
            argument_hash=argument_hash(request.arguments),
            challenge=challenge,
            expires_at=utc_now() + timedelta(seconds=ttl),
        )
        self._items[record.confirmation_id] = record
        return record

    def get(self, confirmation_id: str) -> ConfirmationRecord | None:
        return self._items.get(confirmation_id)

    def accept(self, confirmation_id: str, request: ToolRequest, challenge: str) -> tuple[bool, str]:
        record = self._items.get(confirmation_id)
        if record is None:
            return False, "confirmation_not_found"
        if record.used:
            return False, "confirmation_already_used"
        if record.rejected:
            return False, "confirmation_rejected"
        if utc_now() >= record.expires_at:
            return False, "confirmation_expired"
        if record.action_id != request.action_id or record.tool_id != request.tool_id:
            return False, "confirmation_mismatch"
        if record.argument_hash != argument_hash(request.arguments):
            return False, "argument_hash_mismatch"
        expected = " ".join(record.challenge.lower().split())
        provided = " ".join(challenge.lower().split())
        if expected != provided:
            return False, "challenge_mismatch"
        record.used = True
        return True, "accepted"

    def reject(self, confirmation_id: str) -> bool:
        record = self._items.get(confirmation_id)
        if record is None:
            return False
        record.rejected = True
        return True
