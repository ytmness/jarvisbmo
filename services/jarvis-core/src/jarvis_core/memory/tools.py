from __future__ import annotations

from typing import Any

from jarvis_contracts.enums import RiskLevel
from jarvis_tool_sdk.registry import ToolRegistration, ToolRegistry


def build_memory_registry(service: Any, action_registry: Any) -> ToolRegistry:
    registry = ToolRegistry()

    async def _search(args: dict[str, Any]) -> dict[str, Any]:
        args.pop("_action_id", None)
        return await service.search(args)

    async def _propose(args: dict[str, Any]) -> dict[str, Any]:
        args.pop("_action_id", None)
        return await service.propose(args)

    async def _read(args: dict[str, Any]) -> dict[str, Any]:
        args.pop("_action_id", None)
        return await service.read(args)

    async def _open(args: dict[str, Any]) -> dict[str, Any]:
        args.pop("_action_id", None)
        return await service.open_note(args)

    async def _upsert(args: dict[str, Any]) -> dict[str, Any]:
        action_id = str(args.pop("_action_id", "act_unknown"))
        return await service.commit(args, action_id=action_id)

    async def _undo(args: dict[str, Any]) -> dict[str, Any]:
        args.pop("_action_id", None)
        return await action_registry.undo(args["action_id"], service)

    registry.register(ToolRegistration("obsidian.search", RiskLevel.L0, "Search human memory vault", _search))
    registry.register(ToolRegistration("obsidian.note.propose", RiskLevel.L0, "Propose memory write", _propose))
    registry.register(ToolRegistration("obsidian.note.read", RiskLevel.L0, "Read note locally", _read))
    registry.register(ToolRegistration("obsidian.note.open", RiskLevel.L1, "Open note in Obsidian", _open))
    registry.register(
        ToolRegistration("obsidian.note.upsert", RiskLevel.L2, "Commit confirmed memory proposal", _upsert)
    )
    registry.register(ToolRegistration("action.undo", RiskLevel.L2, "Undo prior Jarvis action", _undo))
    return registry
