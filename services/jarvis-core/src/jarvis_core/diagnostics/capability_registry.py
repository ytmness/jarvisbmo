"""Runtime capability registry — what is registered, implemented, enabled, backend mode."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any

from jarvis_contracts.enums import CapabilityStatus, RiskLevel


class ImplementationStatus(StrEnum):
    IMPLEMENTED = "IMPLEMENTED"
    REGISTERED_NOT_IMPLEMENTED = "REGISTERED_NOT_IMPLEMENTED"
    DISABLED = "DISABLED"
    DEFERRED = "DEFERRED"


DEFERRED_TOOLS: dict[str, str] = {
    "file.search": "Catalogued in F0; not registered in broker (use obsidian.search for vault).",
    "file.open": "Catalogued in F0; not registered in broker.",
    "task.run_registered": "SafeCommandRunner exists for Developer Mode only; not a conversational tool.",
}

# Public arg hints lived next to registry records so we do not maintain a
# second diverging catalog for Cursor prompts.
TOOL_ARGS_HINTS: dict[str, str] = {
    "app.open": "{application_id|executable_id} — registered: calculator, notepad, explorer, cursor",
    "app.close_safe": "{executable_id} — L2 verbal confirmation via PolicyEngine",
    "window.focus": "{hwnd} or {title_contains}",
    "window.list": "{} — top-level windows",
    "window.active": "{} — foreground WindowRef",
    "audio.volume.get": "{}",
    "audio.volume.set": "{level} 0-100 or relative {delta, relative: up|down}",
    "ui.inspect": "{hwnd}",
    "ui.find": "{hwnd, selector}",
    "ui.invoke": "manifest required — calculator: digit_7,digit_1,plus,equals",
    "ui.set_value": "manifest required — notepad: editor",
    "ui.select": "manifest required",
    "ui.toggle": "manifest required",
    "obsidian.search": "{query}",
    "obsidian.note.propose": "{relative_path, summary_seed, sensitivity?}",
    "obsidian.note.upsert": "only after propose + confirmation",
    "obsidian.note.read": "{note_id, include_body?}",
    "obsidian.note.open": "{note_id}",
    "browser.search": "{query}",
    "browser.read": "{url}",
    "browser.find": "{query}",
    "browser.open": "{url}",
    "vision.inspect": "{hwnd?} — read-only; model vision gate may block AI release",
    "graphify.query": "{project_id, query}",
    "developer.plan.request": "Developer Mode only",
    "developer.session.approve": "Developer Mode confirmation",
    "action.undo": "undo last reversible memory action",
    "audio.stop": "stop current TTS",
    "system.get_status": "session/runtime status",
}

_GENERAL_PRIORITY = [
    "window.list",
    "window.active",
    "window.focus",
    "app.open",
    "app.close_safe",
    "audio.volume.get",
    "audio.volume.set",
    "ui.inspect",
    "ui.find",
    "ui.invoke",
    "ui.set_value",
    "ui.select",
    "ui.toggle",
    "obsidian.search",
    "obsidian.note.propose",
    "obsidian.note.read",
    "obsidian.note.open",
    "obsidian.note.upsert",
    "browser.search",
    "browser.read",
    "browser.find",
    "browser.open",
    "vision.inspect",
    "graphify.query",
    "audio.stop",
    "system.get_status",
    "action.undo",
]


@dataclass
class CapabilityRecord:
    tool_id: str
    registered: bool
    implementation: ImplementationStatus
    backend_mode: str  # real | fake | n/a | unavailable
    enabled: bool
    risk: str | None
    description: str
    status: CapabilityStatus
    note: str = ""
    args_hint: str = ""
    has_handler: bool = False

    def to_public(self) -> dict[str, Any]:
        return {
            "tool_id": self.tool_id,
            "registered": self.registered,
            "implementation": self.implementation.value,
            "backend_mode": self.backend_mode,
            "enabled": self.enabled,
            "risk": self.risk,
            "description": self.description,
            "status": self.status.value,
            "note": self.note,
            "args_hint": self.args_hint,
        }


@dataclass
class CapabilityRegistry:
    records: dict[str, CapabilityRecord] = field(default_factory=dict)
    modes: dict[str, str] = field(default_factory=dict)
    desktop_by_app: dict[str, dict[str, Any]] = field(default_factory=dict)

    def get(self, tool_id: str) -> CapabilityRecord | None:
        return self.records.get(tool_id)

    def list_public(self) -> list[dict[str, Any]]:
        return [r.to_public() for r in sorted(self.records.values(), key=lambda x: x.tool_id)]

    def desktop_capabilities(self) -> dict[str, Any]:
        return {"applications": self.desktop_by_app}

    def implemented_ids(self) -> list[str]:
        return [
            r.tool_id
            for r in self.records.values()
            if r.registered
            and r.implementation == ImplementationStatus.IMPLEMENTED
            and r.enabled
            and r.has_handler
        ]

    def has_fake_backends(self) -> bool:
        for key in ("browser", "graph", "memory", "windows", "audio", "vision", "cursor"):
            if self.modes.get(key) in {"fake", "simulated"}:
                return True
        return False

    def warning_code(self) -> str | None:
        if self.has_fake_backends():
            return "INTERACTIVE_RUNTIME_HAS_FAKE_BACKENDS"
        return None

    def priority_ids(self) -> list[str]:
        return list(_GENERAL_PRIORITY)


def build_capability_registry(ctx: Any) -> CapabilityRegistry:
    modes = dict(getattr(ctx, "effective_modes", {}) or {})
    registry = getattr(ctx, "registry", None)
    registered_ids: list[str] = []
    if registry is not None:
        try:
            registered_ids = list(registry.list_ids())
        except Exception:
            registered_ids = []

    plane_mode = {
        "window.": modes.get("windows", "n/a"),
        "app.": modes.get("windows", "n/a"),
        "ui.": modes.get("windows", "n/a"),
        "audio.volume": modes.get("windows", "n/a"),
        "obsidian.": modes.get("memory", "n/a"),
        "action.undo": modes.get("memory", "n/a"),
        "browser.": modes.get("browser", "n/a"),
        "vision.": modes.get("vision", "n/a"),
        "graphify.": modes.get("graph", "n/a"),
        "developer.": "n/a",
        "diagnostics.": "n/a",
        "audio.stop": modes.get("audio", "n/a"),
        "system.": "n/a",
    }

    def _backend_for(tool_id: str) -> str:
        for prefix, mode in plane_mode.items():
            if tool_id.startswith(prefix) or tool_id == prefix.rstrip("."):
                return mode or "n/a"
        return "n/a"

    def _enabled_for(tool_id: str, backend: str) -> bool:
        if backend in {"unavailable", "disabled"}:
            return False
        # Planes marked explicitly disabled via env.
        for plane, prefix in (
            ("browser", "browser."),
            ("graph", "graphify."),
            ("vision", "vision."),
            ("memory", "obsidian."),
        ):
            if tool_id.startswith(prefix) and modes.get(plane) in {"disabled", "off"}:
                return False
        return True

    records: dict[str, CapabilityRecord] = {}
    for tool_id in registered_ids:
        reg = registry.get(tool_id) if registry else None
        risk = getattr(reg, "risk", None)
        risk_s = (
            risk.value
            if isinstance(risk, RiskLevel)
            else (risk.value if hasattr(risk, "value") else str(risk) if risk else None)
        )
        handler = getattr(reg, "handler", None) if reg else None
        has_handler = callable(handler)
        backend = _backend_for(tool_id)
        enabled = _enabled_for(tool_id, backend) and has_handler
        if not has_handler:
            impl = ImplementationStatus.REGISTERED_NOT_IMPLEMENTED
            status = CapabilityStatus.REGISTERED_NOT_IMPLEMENTED
        elif backend in {"unavailable"}:
            impl = ImplementationStatus.IMPLEMENTED
            status = CapabilityStatus.BACKEND_UNAVAILABLE
            enabled = False
        elif not enabled:
            impl = ImplementationStatus.DISABLED
            status = CapabilityStatus.DISABLED
        else:
            impl = ImplementationStatus.IMPLEMENTED
            status = CapabilityStatus.SUPPORTED
        desc = (getattr(reg, "description", "") if reg else "") or ""
        # Prefer args_hint from ToolRegistration metadata when present.
        meta_hint = ""
        if reg is not None:
            meta = getattr(reg, "metadata", None) or getattr(reg, "meta", None) or {}
            if isinstance(meta, dict):
                meta_hint = str(meta.get("args_hint") or "")
            elif hasattr(reg, "args_hint"):
                meta_hint = str(getattr(reg, "args_hint") or "")
        records[tool_id] = CapabilityRecord(
            tool_id=tool_id,
            registered=True,
            implementation=impl,
            backend_mode=backend,
            enabled=enabled,
            risk=risk_s,
            description=desc,
            status=status,
            args_hint=meta_hint or TOOL_ARGS_HINTS.get(tool_id, ""),
            has_handler=has_handler,
        )

    for tool_id, note in DEFERRED_TOOLS.items():
        if tool_id in records:
            continue
        records[tool_id] = CapabilityRecord(
            tool_id=tool_id,
            registered=False,
            implementation=ImplementationStatus.DEFERRED,
            backend_mode="n/a",
            enabled=False,
            risk=None,
            description=note,
            status=CapabilityStatus.DEFERRED,
            note=note,
            args_hint="",
            has_handler=False,
        )

    desktop_by_app = _build_desktop_by_app(ctx)
    return CapabilityRegistry(records=records, modes=modes, desktop_by_app=desktop_by_app)


def _build_desktop_by_app(ctx: Any) -> dict[str, dict[str, Any]]:
    """Per-application UIA control enrollment surface for F12 diagnostics."""
    out: dict[str, dict[str, Any]] = {}
    windows = getattr(ctx, "windows", None)
    manifests = getattr(windows, "manifests", None) if windows is not None else None
    if manifests is None:
        return out
    try:
        items = getattr(manifests, "all", None)
        if callable(items):
            mans = items()
        elif hasattr(manifests, "_by_id"):
            mans = list(getattr(manifests, "_by_id").values())
        else:
            mans = []
    except Exception:
        mans = []
    for man in mans:
        exe = getattr(man, "executable_id", None)
        if not exe:
            continue
        controls: dict[str, Any] = {}
        for cid, ctrl in (getattr(man, "controls", None) or {}).items():
            actions = getattr(ctrl, "actions", {}) or {}
            for act_name, act in actions.items():
                allowed = bool(getattr(act, "allowed", False))
                key = f"{act_name}:{cid}"
                controls[key] = "enrolled" if allowed else "not_enrolled"
        out[exe] = {
            "open": "supported",
            "focus": "supported",
            "inspect": "supported" if getattr(man, "allow_inspect", False) else "not_enrolled",
            "controls": controls,
        }
    return out

