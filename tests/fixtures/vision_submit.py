"""Helpers for vision tool submissions via AppContext broker."""

from __future__ import annotations

from typing import Any

from jarvis_contracts.enums import RiskLevel
from jarvis_core.app import AppContext


async def vision_inspect(
    ctx: AppContext,
    session_id: str,
    *,
    purpose: str,
    window_id: str | None = None,
    **extra: Any,
) -> dict[str, Any]:
    args: dict[str, Any] = {
        "session_id": session_id,
        "purpose": purpose,
        **extra,
    }
    if window_id is not None:
        args["window_id"] = window_id
    result = await ctx.submit_tool(
        session_id,
        tool_id="vision.inspect",
        arguments=args,
        expected_risk=RiskLevel.L1,
    )
    return result.result or {}
