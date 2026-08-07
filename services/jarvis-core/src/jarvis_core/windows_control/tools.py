from __future__ import annotations

from typing import Any

from jarvis_contracts.enums import RiskLevel
from jarvis_tool_sdk.registry import ToolRegistration, ToolRegistry
from jarvis_windows_contracts.errors import WindowsErrorCode


def build_windows_registry(service: Any) -> ToolRegistry:
    registry = ToolRegistry()

    async def _list_windows(args: dict[str, Any]) -> dict[str, Any]:
        args = _strip(args)
        return await service.list_windows(args)

    async def _active(args: dict[str, Any]) -> dict[str, Any]:
        _strip(args)
        return await service.active_window()

    async def _focus(args: dict[str, Any]) -> dict[str, Any]:
        action_id = str(args.pop("_action_id", "act_unknown"))
        try:
            body = await service.focus_window(args, action_id=action_id)
        except KeyError as exc:
            return {"error_code": WindowsErrorCode.WINDOW_NOT_FOUND.value, "detail": str(exc)}
        except Exception as exc:
            code = getattr(exc, "code", None)
            return {
                "error_code": getattr(code, "value", None) or WindowsErrorCode.INTERNAL_ERROR.value,
                "error_message": str(exc),
            }
        return body

    async def _open(args: dict[str, Any]) -> dict[str, Any]:
        action_id = str(args.pop("_action_id", "act_unknown"))
        return await service.open_app(args, action_id=action_id)

    async def _close(args: dict[str, Any]) -> dict[str, Any]:
        action_id = str(args.pop("_action_id", "act_unknown"))
        return await service.close_safe(args, action_id=action_id)

    async def _inspect(args: dict[str, Any]) -> dict[str, Any]:
        args = _strip(args)
        try:
            return await service.inspect(args)
        except KeyError:
            return {"error_code": WindowsErrorCode.WINDOW_NOT_FOUND.value}

    async def _find(args: dict[str, Any]) -> dict[str, Any]:
        args = _strip(args)
        return await service.find(args)

    async def _invoke(args: dict[str, Any]) -> dict[str, Any]:
        action_id = str(args.pop("_action_id", "act_unknown"))
        return await service.ui_action("ui.invoke", args, action_id=action_id)

    async def _set_value(args: dict[str, Any]) -> dict[str, Any]:
        action_id = str(args.pop("_action_id", "act_unknown"))
        return await service.ui_action("ui.set_value", args, action_id=action_id)

    async def _select(args: dict[str, Any]) -> dict[str, Any]:
        action_id = str(args.pop("_action_id", "act_unknown"))
        return await service.ui_action("ui.select", args, action_id=action_id)

    async def _toggle(args: dict[str, Any]) -> dict[str, Any]:
        action_id = str(args.pop("_action_id", "act_unknown"))
        return await service.ui_action("ui.toggle", args, action_id=action_id)

    async def _vol_get(args: dict[str, Any]) -> dict[str, Any]:
        _strip(args)
        return await service.volume_get()

    async def _vol_set(args: dict[str, Any]) -> dict[str, Any]:
        action_id = str(args.pop("_action_id", "act_unknown"))
        return await service.volume_set(args, action_id=action_id)

    registry.register(ToolRegistration("window.list", RiskLevel.L0, "List top-level windows", _list_windows))
    registry.register(ToolRegistration("window.active", RiskLevel.L0, "Get foreground window", _active))
    registry.register(ToolRegistration("window.focus", RiskLevel.L1, "Focus a window", _focus))
    registry.register(ToolRegistration("app.open", RiskLevel.L1, "Open registered application", _open))
    registry.register(ToolRegistration("app.close_safe", RiskLevel.L2, "Close app via WM_CLOSE", _close))
    registry.register(ToolRegistration("ui.inspect", RiskLevel.L0, "Inspect UIA subtree", _inspect))
    registry.register(ToolRegistration("ui.find", RiskLevel.L0, "Find UIA element", _find))
    registry.register(ToolRegistration("ui.invoke", RiskLevel.L2, "Invoke UIA control", _invoke))
    registry.register(ToolRegistration("ui.set_value", RiskLevel.L2, "Set UIA value", _set_value))
    registry.register(ToolRegistration("ui.select", RiskLevel.L2, "Select UIA item", _select))
    registry.register(ToolRegistration("ui.toggle", RiskLevel.L2, "Toggle UIA control", _toggle))
    registry.register(ToolRegistration("audio.volume.get", RiskLevel.L0, "Get master volume", _vol_get))
    registry.register(ToolRegistration("audio.volume.set", RiskLevel.L1, "Set master volume", _vol_set))
    return registry


def merge_registries(*regs: ToolRegistry) -> ToolRegistry:
    merged = ToolRegistry()
    for reg in regs:
        for tid in reg.list_ids():
            item = reg.get(tid)
            assert item is not None
            if merged.get(tid) is None:
                merged.register(item)
    return merged


def _strip(args: dict[str, Any]) -> dict[str, Any]:
    args.pop("_action_id", None)
    return args
