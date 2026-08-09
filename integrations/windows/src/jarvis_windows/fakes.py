from __future__ import annotations

import asyncio
from copy import deepcopy
from dataclasses import dataclass, field
from typing import Any

from jarvis_windows_contracts.errors import WindowsErrorCode
from jarvis_windows_contracts.models import (
    ExecutableDescriptor,
    UIElementRef,
    UISelector,
    VolumeState,
    WindowRef,
    utc_now,
)
from jarvis_windows.sanitize import is_sensitive_control, redact_element_name, sanitize_title, title_hash
from jarvis_windows.selectors import SelectorError, resolve_one


class BackendError(Exception):
    def __init__(self, code: WindowsErrorCode, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass
class FakeWindowsAutomationBackend:
    """Deterministic in-memory backend for default tests (no Win32)."""

    apps: dict[str, ExecutableDescriptor] = field(default_factory=dict)
    windows: dict[str, WindowRef] = field(default_factory=dict)
    elements: dict[str, list[UIElementRef]] = field(default_factory=dict)
    volume: VolumeState = field(default_factory=lambda: VolumeState(level=50, muted=False))
    running: set[str] = field(default_factory=set)
    close_dialogs: set[str] = field(default_factory=set)  # window_ids requiring user decision
    fail_elevation: set[str] = field(default_factory=set)
    mutate_on_revalidate: bool = False
    invoke_log: list[str] = field(default_factory=list)

    async def status(self) -> dict[str, Any]:
        return {
            "mode": "fake",
            "available": True,
            "window_count": len(self.windows),
            "apps_registered": len(self.apps),
        }

    async def list_applications(self) -> list[dict[str, Any]]:
        out = []
        for d in self.apps.values():
            out.append(
                {
                    "executable_id": d.executable_id,
                    "display_name": d.display_name,
                    "running": d.executable_id in self.running,
                    "window_count": sum(1 for w in self.windows.values() if w.executable_id == d.executable_id),
                }
            )
        return out

    async def list_windows(
        self, *, include_minimized: bool = False, name_contains: str | None = None
    ) -> list[WindowRef]:
        items = list(self.windows.values())
        if not include_minimized:
            items = [w for w in items if not w.minimized]
        if name_contains:
            items = [w for w in items if name_contains.lower() in (w.title_sanitized or "").lower()]
        return [deepcopy(w) for w in items]

    async def get_active_window(self) -> WindowRef | None:
        for w in self.windows.values():
            if w.foreground:
                return deepcopy(w)
        return None

    async def revalidate_window(self, window: WindowRef) -> WindowRef:
        current = self.windows.get(window.window_id)
        if current is None:
            raise BackendError(WindowsErrorCode.WINDOW_NOT_FOUND, "window gone")
        if self.mutate_on_revalidate:
            raise BackendError(WindowsErrorCode.WINDOW_CHANGED, "target changed")
        if (
            current.hwnd != window.hwnd
            or current.pid != window.pid
            or current.process_name != window.process_name
            or current.class_name != window.class_name
        ):
            raise BackendError(WindowsErrorCode.WINDOW_CHANGED, "identity mismatch")
        return deepcopy(current)

    async def open_application(
        self, descriptor: ExecutableDescriptor, args: list[str] | None = None
    ) -> WindowRef:
        await asyncio.sleep(0)
        if descriptor.executable_id in self.fail_elevation:
            raise BackendError(WindowsErrorCode.ELEVATION_REQUIRED, "elevated")
        hwnd = 1000 + len(self.windows)
        ref = WindowRef(
            hwnd=hwnd,
            pid=2000 + len(self.windows),
            process_name=descriptor.expected_process_names[0]
            if descriptor.expected_process_names
            else f"{descriptor.executable_id}.exe",
            executable_id=descriptor.executable_id,
            title_sanitized=sanitize_title(descriptor.display_name),
            title_hash=title_hash(descriptor.display_name),
            class_name=f"{descriptor.executable_id}Class",
            foreground=True,
            resolved_at=utc_now(),
        )
        for w in self.windows.values():
            w.foreground = False
        self.windows[ref.window_id] = ref
        self.running.add(descriptor.executable_id)
        if descriptor.executable_id == "calculator":
            self.elements[ref.window_id] = [
                UIElementRef(
                    window_ref=ref.window_id,
                    automation_id="num7Button",
                    control_type="Button",
                    name="Seven",
                    supported_patterns=["Invoke"],
                    selector=UISelector(automation_id="num7Button", control_type="Button"),
                ),
                UIElementRef(
                    window_ref=ref.window_id,
                    automation_id="PasswordBox",
                    control_type="Edit",
                    name="Password",
                    sensitive=True,
                    supported_patterns=["Value"],
                ),
            ]
        elif descriptor.executable_id == "notepad":
            self.elements[ref.window_id] = [
                UIElementRef(
                    window_ref=ref.window_id,
                    automation_id="15",
                    control_type="Document",
                    name="Text Editor",
                    supported_patterns=["Value"],
                    selector=UISelector(automation_id="15", control_type="Document"),
                )
            ]
        else:
            self.elements[ref.window_id] = []
        return deepcopy(ref)

    async def focus_window(self, window: WindowRef) -> WindowRef:
        await self.revalidate_window(window)
        for w in self.windows.values():
            w.foreground = w.window_id == window.window_id
        return deepcopy(self.windows[window.window_id])

    async def close_window_safe(self, window: WindowRef) -> dict[str, Any]:
        await self.revalidate_window(window)
        if window.window_id in self.close_dialogs:
            return {"status": "user_decision_required", "error_code": WindowsErrorCode.USER_DECISION_REQUIRED.value}
        self.windows.pop(window.window_id, None)
        self.elements.pop(window.window_id, None)
        if window.executable_id:
            still = any(w.executable_id == window.executable_id for w in self.windows.values())
            if not still:
                self.running.discard(window.executable_id)
        return {"status": "closed", "window_id": window.window_id}

    async def inspect_ui(
        self, window: WindowRef, *, max_depth: int = 4, max_nodes: int = 200
    ) -> list[UIElementRef]:
        await self.revalidate_window(window)
        els = self.elements.get(window.window_id, [])[:max_nodes]
        out: list[UIElementRef] = []
        for el in els:
            sensitive = el.sensitive or is_sensitive_control(
                is_password="password" in (el.automation_id or "").lower(),
                name=el.name,
                control_type=el.control_type,
                automation_id=el.automation_id,
            )
            out.append(
                UIElementRef(
                    element_id=el.element_id,
                    window_ref=el.window_ref,
                    automation_id=el.automation_id,
                    control_type=el.control_type,
                    name=redact_element_name(el.name, sensitive),
                    class_name=el.class_name,
                    framework_id=el.framework_id,
                    is_enabled=el.is_enabled,
                    is_offscreen=el.is_offscreen,
                    supported_patterns=list(el.supported_patterns),
                    selector=el.selector,
                    sensitive=sensitive,
                )
            )
        return out

    async def find_ui(self, window: WindowRef, selector: UISelector) -> UIElementRef:
        nodes = await self.inspect_ui(window)
        try:
            return resolve_one(nodes, selector)
        except SelectorError as exc:
            raise BackendError(exc.code, exc.message) from exc

    async def invoke_ui(self, window: WindowRef, element: UIElementRef) -> dict[str, Any]:
        await self.revalidate_window(window)
        if element.sensitive:
            raise BackendError(WindowsErrorCode.UIA_SENSITIVE_ELEMENT, "sensitive")
        if "Invoke" not in element.supported_patterns:
            raise BackendError(WindowsErrorCode.UIA_PATTERN_UNSUPPORTED, "no Invoke")
        self.invoke_log.append(element.automation_id or element.element_id)
        return {"invoked": True, "element_id": element.element_id}

    async def set_value_ui(self, window: WindowRef, element: UIElementRef, value: str) -> dict[str, Any]:
        await self.revalidate_window(window)
        if element.sensitive:
            raise BackendError(WindowsErrorCode.UIA_SENSITIVE_ELEMENT, "sensitive")
        if not hasattr(self, "_values"):
            self._values = {}
        key = element.automation_id or element.element_id
        self._values[key] = value
        return {"set": True, "chars": len(value)}

    async def select_ui(self, window: WindowRef, element: UIElementRef) -> dict[str, Any]:
        await self.revalidate_window(window)
        return {"selected": True}

    async def toggle_ui(self, window: WindowRef, element: UIElementRef) -> dict[str, Any]:
        await self.revalidate_window(window)
        return {"toggled": True, "toggle_state": "on"}

    async def get_value_ui(self, window: WindowRef, element: UIElementRef) -> dict[str, Any]:
        await self.revalidate_window(window)
        # Fake stores last set values by automation_id
        key = element.automation_id or element.element_id
        stored = getattr(self, "_values", {}).get(key)
        if stored is None:
            return {"value": "", "can_read_back": True}
        return {"value": stored, "can_read_back": True}

    async def is_selected_ui(self, window: WindowRef, element: UIElementRef) -> dict[str, Any]:
        await self.revalidate_window(window)
        return {"selected": True}

    async def get_volume(self) -> VolumeState:
        return deepcopy(self.volume)

    async def set_volume(self, level: int, muted: bool | None = None) -> VolumeState:
        level = max(0, min(100, int(level)))
        self.volume = VolumeState(level=level, muted=self.volume.muted if muted is None else bool(muted))
        return deepcopy(self.volume)
