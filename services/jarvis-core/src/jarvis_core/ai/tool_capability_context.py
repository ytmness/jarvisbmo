"""Build bounded tool capability context for Cursor prompts from the live registry."""

from __future__ import annotations

from typing import Any

from jarvis_core.diagnostics.capability_registry import (
    CapabilityRegistry,
    TOOL_ARGS_HINTS,
    _GENERAL_PRIORITY,
    build_capability_registry,
)


class ToolCapabilityContextBuilder:
    """Source of truth: runtime ToolRegistry / CapabilityRegistry (not a second catalog)."""

    def __init__(self, capability_registry: CapabilityRegistry | None = None) -> None:
        self.capability_registry = capability_registry

    @classmethod
    def from_app(cls, ctx: Any) -> ToolCapabilityContextBuilder:
        return cls(build_capability_registry(ctx))

    def build(self, *, profile_id: str = "general-assistant", max_tools: int = 40) -> dict[str, Any]:
        reg = self.capability_registry
        if reg is None:
            return {"tools": [], "text": ""}
        ids = reg.implemented_ids()
        ordered = [t for t in _GENERAL_PRIORITY if t in ids]
        ordered.extend(sorted(t for t in ids if t not in ordered))
        tools: list[dict[str, Any]] = []
        for tool_id in ordered:
            if profile_id in {"general-assistant", "conversation-fast"} and tool_id.startswith("developer."):
                continue
            rec = reg.get(tool_id)
            if rec is None or not rec.enabled:
                continue
            if tool_id.startswith("diagnostics."):
                continue
            hint = rec.args_hint or TOOL_ARGS_HINTS.get(tool_id, "")
            tools.append(
                {
                    "tool_id": tool_id,
                    "description": rec.description,
                    "args_hint": hint,
                    # Risk is not manipulable by the model — omitted intentionally.
                }
            )
            if len(tools) >= max_tools:
                break
        return {"tools": tools, "text": self.format_text(tools)}

    def build_text(self, *, profile_id: str = "conversation-fast", max_tools: int = 40) -> str:
        return str(self.build(profile_id=profile_id, max_tools=max_tools).get("text") or "")

    @staticmethod
    def format_text(tools: list[dict[str, Any]]) -> str:
        if not tools:
            return ""
        lines = [
            "Available Jarvis capabilities (propose ONLY via jarvis.propose_tool with exact tool_id).",
            "Jarvis Core authorizes via PolicyEngine + ToolBroker. You do not execute tools yourself.",
            "If a tool fails, explain the concrete cause (policy denied, app not registered, confirmation required, vision UNKNOWN).",
            "",
        ]
        for t in tools:
            hint = t.get("args_hint") or ""
            # Strip accidental risk markers from any legacy hint text.
            if "[" in hint and "]" in hint:
                import re

                hint = re.sub(r"\s*\[L[0-4]\]\s*", " ", hint).strip()
            desc = t.get("description") or ""
            lines.append(f"{t['tool_id']}")
            if desc:
                lines.append(f"  {desc}")
            if hint:
                lines.append(f"  args: {hint}")
        lines.append("")
        lines.append(
            "Registered apps for app.open: calculator, notepad, explorer, cursor. "
            "UIA mutations only where an ApplicationAutomationManifest exists."
        )
        return "\n".join(lines)
