from __future__ import annotations

from typing import Any

from jarvis_memory_contracts.models import MemoryCommitResult


class ActionRegistry:
    """Dispatches action.undo to the correct handler by action_id."""

    def __init__(self) -> None:
        self._memory: dict[str, MemoryCommitResult] = {}

    def register_memory(self, action_id: str, result: MemoryCommitResult) -> None:
        self._memory[action_id] = result

    def get_memory(self, action_id: str) -> MemoryCommitResult | None:
        return self._memory.get(action_id)

    async def undo(self, action_id: str, memory_service: Any) -> dict[str, Any]:
        if action_id in self._memory:
            return await memory_service.undo({"action_id": action_id})
        return {"error_code": "UNKNOWN_ACTION", "action_id": action_id}
