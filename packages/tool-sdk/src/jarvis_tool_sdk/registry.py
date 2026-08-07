from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any

from jarvis_contracts.enums import RiskLevel

ToolHandler = Callable[[dict[str, Any]], Awaitable[dict[str, Any]]]


@dataclass(frozen=True)
class ToolRegistration:
    tool_id: str
    risk: RiskLevel
    description: str
    handler: ToolHandler
    diagnostic: bool = False


@dataclass
class ToolRegistry:
    _tools: dict[str, ToolRegistration] = field(default_factory=dict)

    def register(self, registration: ToolRegistration) -> None:
        if registration.tool_id in self._tools:
            raise ValueError(f"Tool already registered: {registration.tool_id}")
        self._tools[registration.tool_id] = registration

    def get(self, tool_id: str) -> ToolRegistration | None:
        return self._tools.get(tool_id)

    def risk_map(self) -> dict[str, RiskLevel]:
        return {tid: reg.risk for tid, reg in self._tools.items()}

    def list_ids(self) -> list[str]:
        return sorted(self._tools)
