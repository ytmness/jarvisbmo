from __future__ import annotations

from typing import Any

from jarvis_windows_contracts.errors import WindowsErrorCode
from jarvis_windows_contracts.models import UIElementRef, UISelector, WindowRef
from jarvis_windows.sanitize import is_sensitive_control, redact_element_name
from jarvis_windows.selectors import SelectorError, resolve_one


class BackendError(Exception):
    def __init__(self, code: WindowsErrorCode, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


class UiaBackend:
    """pywinauto UIA backend — no click_input / type_keys / send_keys."""

    def inspect(
        self, window: WindowRef, *, max_depth: int = 4, max_nodes: int = 200
    ) -> list[UIElementRef]:
        try:
            from pywinauto import Application
        except Exception as exc:
            raise BackendError(WindowsErrorCode.UIA_UNAVAILABLE, str(exc)) from exc
        try:
            app = Application(backend="uia").connect(handle=window.hwnd)
            top = app.window(handle=window.hwnd)
        except Exception as exc:
            msg = str(exc).lower()
            if "access" in msg or "denied" in msg:
                raise BackendError(WindowsErrorCode.ELEVATION_REQUIRED, str(exc)) from exc
            raise BackendError(WindowsErrorCode.UIA_UNAVAILABLE, str(exc)) from exc

        out: list[UIElementRef] = []

        def walk(ctrl: Any, depth: int) -> None:
            if len(out) >= max_nodes or depth > max_depth:
                return
            try:
                info = ctrl.element_info
                automation_id = getattr(info, "automation_id", None) or None
                control_type = getattr(info, "control_type", None) or None
                name = getattr(info, "name", None) or None
                class_name = getattr(info, "class_name", None) or None
                framework_id = getattr(info, "framework_id", None) or None
                is_password = bool(getattr(info, "is_password", False))
                sensitive = is_sensitive_control(
                    is_password=is_password,
                    name=name,
                    control_type=str(control_type) if control_type else None,
                    automation_id=automation_id,
                )
                patterns: list[str] = []
                for pat in ("Invoke", "Value", "SelectionItem", "Toggle"):
                    try:
                        iface = getattr(ctrl, f"{pat.lower() if pat != 'SelectionItem' else 'get_selection'}", None)
                        if iface is not None or hasattr(ctrl, "iface_invoke") and pat == "Invoke":
                            patterns.append(pat)
                    except Exception:
                        pass
                # Prefer explicit pattern probes via legacy helpers without input injection
                try:
                    if hasattr(ctrl, "invoke"):
                        patterns.append("Invoke")
                except Exception:
                    pass
                patterns = sorted(set(patterns))
                ref = UIElementRef(
                    window_ref=window.window_id,
                    automation_id=automation_id or None,
                    control_type=str(control_type) if control_type else None,
                    name=redact_element_name(name, sensitive),
                    class_name=class_name or None,
                    framework_id=framework_id or None,
                    is_enabled=bool(getattr(info, "enabled", True)),
                    is_offscreen=bool(getattr(info, "visible", True) is False),
                    supported_patterns=patterns,
                    selector=UISelector(
                        automation_id=automation_id or None,
                        control_type=str(control_type) if control_type else None,
                    ),
                    sensitive=sensitive,
                )
                ref = ref.model_copy(
                    update={
                        "runtime_identity": "|".join(
                            [
                                ref.automation_id or "",
                                ref.control_type or "",
                                ref.class_name or "",
                                ref.name or "",
                                ref.window_ref or "",
                            ]
                        )
                    }
                )
                out.append(ref)
                if depth < max_depth:
                    for child in ctrl.children():
                        walk(child, depth + 1)
            except Exception:
                return

        walk(top, 0)
        return out

    def find(self, window: WindowRef, selector: UISelector) -> UIElementRef:
        nodes = self.inspect(window, max_depth=8, max_nodes=500)
        try:
            return resolve_one(nodes, selector)
        except SelectorError as exc:
            raise BackendError(exc.code, exc.message) from exc

    def invoke(self, window: WindowRef, element: UIElementRef) -> dict[str, Any]:
        if element.sensitive:
            raise BackendError(WindowsErrorCode.UIA_SENSITIVE_ELEMENT, "sensitive")
        ctrl = self._resolve_control(window, element)
        try:
            # UIA InvokePattern only — never click_input
            ctrl.invoke()
        except Exception as exc:
            raise BackendError(WindowsErrorCode.UIA_PATTERN_UNSUPPORTED, str(exc)) from exc
        return {"invoked": True, "element_id": element.element_id}

    def set_value(self, window: WindowRef, element: UIElementRef, value: str) -> dict[str, Any]:
        if element.sensitive:
            raise BackendError(WindowsErrorCode.UIA_SENSITIVE_ELEMENT, "sensitive")
        ctrl = self._resolve_control(window, element)
        try:
            ctrl.set_value(value)
        except Exception as exc:
            raise BackendError(WindowsErrorCode.UIA_PATTERN_UNSUPPORTED, str(exc)) from exc
        return {"set": True, "chars": len(value)}

    def select(self, window: WindowRef, element: UIElementRef) -> dict[str, Any]:
        ctrl = self._resolve_control(window, element)
        try:
            ctrl.select()
        except Exception as exc:
            raise BackendError(WindowsErrorCode.UIA_PATTERN_UNSUPPORTED, str(exc)) from exc
        return {"selected": True}

    def toggle(self, window: WindowRef, element: UIElementRef) -> dict[str, Any]:
        ctrl = self._resolve_control(window, element)
        try:
            ctrl.toggle()
            state = None
            try:
                # Prefer TogglePattern state when available
                get_ts = getattr(ctrl, "get_toggle_state", None)
                if callable(get_ts):
                    raw = get_ts()
                    state = str(raw).lower()
            except Exception:
                state = None
        except Exception as exc:
            raise BackendError(WindowsErrorCode.UIA_PATTERN_UNSUPPORTED, str(exc)) from exc
        return {"toggled": True, "toggle_state": state}

    def get_value(self, window: WindowRef, element: UIElementRef) -> dict[str, Any]:
        """Read-back via ValuePattern when supported — never keyboard."""
        ctrl = self._resolve_control(window, element)
        try:
            if hasattr(ctrl, "get_value"):
                val = ctrl.get_value()
                return {"value": "" if val is None else str(val), "can_read_back": True}
            # Some wrappers expose .iface_value.CurrentValue
            iface = getattr(ctrl, "iface_value", None)
            if iface is not None:
                val = getattr(iface, "CurrentValue", None)
                return {"value": "" if val is None else str(val), "can_read_back": True}
        except Exception as exc:
            raise BackendError(WindowsErrorCode.UIA_PATTERN_UNSUPPORTED, str(exc)) from exc
        raise BackendError(WindowsErrorCode.UI_ACTION_UNSUPPORTED, "ValuePattern read-back unavailable")

    def is_selected(self, window: WindowRef, element: UIElementRef) -> dict[str, Any]:
        ctrl = self._resolve_control(window, element)
        try:
            if hasattr(ctrl, "is_selected"):
                return {"selected": bool(ctrl.is_selected())}
            iface = getattr(ctrl, "iface_selection_item", None)
            if iface is not None:
                return {"selected": bool(getattr(iface, "CurrentIsSelected", False))}
        except Exception:
            pass
        return {"selected": None}

    def _resolve_control(self, window: WindowRef, element: UIElementRef) -> Any:
        from pywinauto import Application

        app = Application(backend="uia").connect(handle=window.hwnd)
        top = app.window(handle=window.hwnd)
        kwargs: dict[str, Any] = {}
        if element.automation_id:
            kwargs["auto_id"] = element.automation_id
        if element.control_type:
            kwargs["control_type"] = element.control_type
        if element.name and not element.sensitive:
            kwargs["title"] = element.name
        try:
            return top.child_window(**kwargs).wrapper_object()
        except Exception as exc:
            raise BackendError(WindowsErrorCode.UIA_ELEMENT_NOT_FOUND, str(exc)) from exc
