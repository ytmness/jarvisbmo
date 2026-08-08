"""Capability status matrix for diagnostics (clear UX over vague denials)."""

from __future__ import annotations

from typing import Any

from jarvis_contracts.enums import CapabilityStatus
from jarvis_core.diagnostics.capability_registry import DEFERRED_TOOLS, build_capability_registry


# Catalogued in TOOL_CATALOG.md since F0 but never registered in the broker.
DEFERRED_CATALOG_TOOLS = dict(DEFERRED_TOOLS)


def build_capability_matrix(ctx: Any) -> dict[str, Any]:
    caps = build_capability_registry(ctx)
    details = [r.to_public() for r in sorted(caps.records.values(), key=lambda x: x.tool_id)]

    apps: list[dict[str, Any]] = []
    for exe in ("calculator", "notepad", "explorer", "cursor"):
        apps.append({"executable_id": exe, "status": CapabilityStatus.SUPPORTED.value})

    vision_gate = "UNKNOWN"
    vision = getattr(ctx, "vision", None)
    if vision is not None:
        try:
            status_attr = getattr(vision, "status", None)
            if callable(status_attr):
                vision_gate = "UNKNOWN"
            elif isinstance(status_attr, dict):
                vision_gate = status_attr.get("model_capability") or vision_gate
        except Exception:
            pass

    return {
        "modes": getattr(ctx, "effective_modes", {}),
        "tools": details,
        "apps": apps,
        "vision_model_capability": vision_gate,
        "taxonomy": [s.value for s in CapabilityStatus],
        "warning": caps.warning_code(),
        "notes": [
            "POLICY_DENIED and APP_NOT_REGISTERED are returned by ToolBroker/Windows plane at runtime.",
            "ACTION_REQUIRES_CONFIRMATION maps to ToolResultStatus.confirmation_required.",
            "NOT_IMPLEMENTED / DEFERRED / REGISTERED_NOT_IMPLEMENTED distinguish catalog gaps.",
            "INTERACTIVE_RUNTIME_HAS_FAKE_BACKENDS is set when any plane is fake/simulated.",
        ],
    }
