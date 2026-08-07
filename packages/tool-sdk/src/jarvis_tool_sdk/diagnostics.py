from __future__ import annotations

import asyncio
from typing import Any

from jarvis_contracts.config import Environment, JarvisRuntimeConfig, load_runtime_config
from jarvis_contracts.enums import RiskLevel
from jarvis_tool_sdk.registry import ToolRegistration, ToolRegistry


async def _get_status(_args: dict[str, Any]) -> dict[str, Any]:
    return {
        "status": "ok",
        "components": {
            "core": "up",
            "broker": "up",
            "policy": "up",
            "sqlite": "unknown",
            "cursor_adapter": "simulated",
            "audio": "optional",
        },
    }


async def _audio_stop(_args: dict[str, Any]) -> dict[str, Any]:
    return {"stopped": True}


async def _echo(args: dict[str, Any]) -> dict[str, Any]:
    return {"echo": args.get("message", "")}


async def _wait(args: dict[str, Any]) -> dict[str, Any]:
    ms = int(args.get("ms", 50))
    await asyncio.sleep(ms / 1000.0)
    return {"waited_ms": ms}


async def _fail(args: dict[str, Any]) -> dict[str, Any]:
    raise RuntimeError(str(args.get("message", "diagnostic failure")))


async def _require_confirmation(args: dict[str, Any]) -> dict[str, Any]:
    return {"applied": True, "payload": args.get("payload")}


def build_diagnostic_registry(config: JarvisRuntimeConfig | None = None) -> ToolRegistry:
    """Build tool registry. Diagnostic tools are omitted in production."""
    cfg = config or load_runtime_config()
    registry = ToolRegistry()
    registry.register(
        ToolRegistration(
            tool_id="system.get_status",
            risk=RiskLevel.L0,
            description="Health of core components",
            handler=_get_status,
        )
    )
    registry.register(
        ToolRegistration(
            tool_id="audio.stop",
            risk=RiskLevel.L1,
            description="Stop speech output / cancel pending audio",
            handler=_audio_stop,
        )
    )
    if not cfg.diagnostics_enabled:
        return registry

    registry.register(
        ToolRegistration(
            tool_id="diagnostics.echo",
            risk=RiskLevel.L0,
            description="Echo diagnostic payload",
            handler=_echo,
            diagnostic=True,
        )
    )
    registry.register(
        ToolRegistration(
            tool_id="diagnostics.wait",
            risk=RiskLevel.L0,
            description="Wait N milliseconds",
            handler=_wait,
            diagnostic=True,
        )
    )
    registry.register(
        ToolRegistration(
            tool_id="diagnostics.fail",
            risk=RiskLevel.L0,
            description="Always raise an internal error",
            handler=_fail,
            diagnostic=True,
        )
    )
    registry.register(
        ToolRegistration(
            tool_id="diagnostics.require_confirmation",
            risk=RiskLevel.L2,
            description="L2 diagnostic tool requiring confirmation",
            handler=_require_confirmation,
            diagnostic=True,
        )
    )
    return registry


def build_registry_for_environment(environment: Environment | str) -> ToolRegistry:
    env = Environment(environment) if isinstance(environment, str) else environment
    return build_diagnostic_registry(JarvisRuntimeConfig(environment=env))
