from __future__ import annotations

from typing import Any

from jarvis_contracts.enums import RiskLevel
from jarvis_tool_sdk.registry import ToolRegistration, ToolRegistry
from jarvis_vision_contracts.errors import VisionErrorCode

from jarvis_core.vision.service import PerceptionService

_BANNED_KEYS = frozenset(
    {
        "executable_path",
        "js",
        "headers",
        "proxy",
        "coordinates",
        "click",
        "keyboard",
        "mouse",
        "hwnd",
        "pid",
        "region",
        "monitor",
        "screen",
        "x",
        "y",
    }
)


def _strip_and_validate(args: dict[str, Any]) -> dict[str, Any]:
    cleaned = dict(args)
    cleaned.pop("_action_id", None)
    for key in _BANNED_KEYS:
        if key in cleaned:
            return {
                "ok": False,
                "error": VisionErrorCode.INVALID_ARGUMENT.value,
                "message": f"{key} is not allowed",
            }
    return cleaned


def build_vision_registry(service: PerceptionService) -> ToolRegistry:
    registry = ToolRegistry()

    async def _inspect(args: dict[str, Any]) -> dict[str, Any]:
        cleaned = _strip_and_validate(args)
        if cleaned.get("ok") is False:
            return cleaned
        return await service.inspect_from_args(cleaned)

    registry.register(
        ToolRegistration(
            "vision.inspect",
            RiskLevel.L1,
            "Capture an authorized window and build a VisualContextPack under ScreenCapturePolicy",
            _inspect,
        )
    )
    return registry
