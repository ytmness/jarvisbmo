"""Build a capability block for Cursor prompts from the live ToolRegistry.

Delegates to ToolCapabilityContextBuilder so there is a single source of truth.
Risk levels and executable paths are never injected into model-facing text.
"""

from __future__ import annotations

from typing import Any

# Re-export for transitional imports; prefer CapabilityRegistry.TOOL_ARGS_HINTS.
from jarvis_core.diagnostics.capability_registry import TOOL_ARGS_HINTS as _TOOL_HINTS  # noqa: F401
from jarvis_core.diagnostics.capability_registry import _GENERAL_PRIORITY  # noqa: F401


def build_capability_manifest(
    registry: Any,
    *,
    profile_id: str = "general-assistant",
    include_diagnostics: bool = False,
    max_tools: int = 40,
    app_context: Any | None = None,
) -> str:
    """Return a capability block for prompt injection (no risk levels)."""
    from jarvis_core.ai.tool_capability_context import ToolCapabilityContextBuilder
    from jarvis_core.diagnostics.capability_registry import CapabilityRegistry, build_capability_registry

    _ = include_diagnostics  # diagnostics tools filtered inside the builder
    caps: CapabilityRegistry | None = None
    if app_context is not None:
        caps = build_capability_registry(app_context)
    elif isinstance(registry, CapabilityRegistry):
        caps = registry
    elif registry is not None:
        # Minimal adapter around a live ToolRegistry without AppContext modes.
        class _Shim:
            effective_modes = {}
            registry = None

        shim = _Shim()
        shim.registry = registry
        caps = build_capability_registry(shim)
    builder = ToolCapabilityContextBuilder(caps)
    return builder.build_text(profile_id=profile_id, max_tools=max_tools)
