from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from jarvis_windows_contracts.errors import WindowsErrorCode
from jarvis_windows_contracts.models import (
    ActionReceipt,
    ExecutableDescriptor,
    UISelector,
    VerificationStatus,
    utc_now,
)
from jarvis_windows.verification import ActionVerifier


def _now() -> datetime:
    return datetime.now(timezone.utc)


class WindowsControlService:
    def __init__(self, *, backend: Any, registry: Any, manifests: Any, bus: Any | None = None) -> None:
        self.backend = backend
        self.registry = registry
        self.manifests = manifests
        self.bus = bus
        self._windows: dict[str, Any] = {}
        self.verifier = ActionVerifier()

    async def status(self) -> dict[str, Any]:
        st = await self.backend.status()
        st["apps"] = len(self.registry.list_public())
        return st

    async def list_apps(self) -> dict[str, Any]:
        base = self.registry.list_public()
        running = await self.backend.list_applications()
        by_id = {r["executable_id"]: r for r in running}
        for item in base:
            extra = by_id.get(item["executable_id"], {})
            item["running"] = bool(extra.get("running"))
            item["window_count"] = int(extra.get("window_count") or 0)
        return {"apps": base}

    async def list_windows(self, args: dict[str, Any]) -> dict[str, Any]:
        windows = await self.backend.list_windows(
            include_minimized=bool(args.get("include_minimized", False)),
            name_contains=args.get("name_contains"),
        )
        for w in windows:
            self._windows[w.window_id] = w
        return {
            "windows": [
                {
                    "window_id": w.window_id,
                    "title": w.title_sanitized,
                    "process_name": w.process_name,
                    "pid": w.pid,
                    "executable_id": w.executable_id,
                    "foreground": w.foreground,
                    "minimized": w.minimized,
                }
                for w in windows
            ]
        }

    async def active_window(self) -> dict[str, Any]:
        w = await self.backend.get_active_window()
        if w is None:
            return {"window": None}
        self._windows[w.window_id] = w
        return {
            "window": {
                "window_id": w.window_id,
                "title": w.title_sanitized,
                "process_name": w.process_name,
                "pid": w.pid,
                "executable_id": w.executable_id,
                "foreground": True,
            }
        }

    def lookup_executable_for_window(self, window_id: str) -> str | None:
        w = self._windows.get(window_id)
        return w.executable_id if w else None

    async def open_app(self, args: dict[str, Any], *, action_id: str) -> dict[str, Any]:
        requested = _now()
        executable_id = args.get("executable_id")
        desc: ExecutableDescriptor | None = self.registry.get(executable_id)
        if desc is None:
            return _err(WindowsErrorCode.APP_NOT_REGISTERED, action_id, "app.open")
        raw_args = list(args.get("args") or [])
        if raw_args:
            if not desc.allowed_arguments or any(a not in desc.allowed_arguments for a in raw_args):
                return _err(WindowsErrorCode.ACTION_NOT_ALLOWED, action_id, "app.open")
        window = await self.backend.open_application(desc, raw_args or None)
        self._windows[window.window_id] = window
        status = self.verifier.verify_open(window, desc.executable_id)
        receipt = ActionReceipt(
            action_id=action_id,
            tool_id="app.open",
            target_type="application",
            target_identity=desc.executable_id,
            requested_at=requested,
            authorized_at=requested,
            executed_at=_now(),
            verification_status=status,
            duration_ms=int((_now() - requested).total_seconds() * 1000),
            result_code="ok" if status == VerificationStatus.VERIFIED else WindowsErrorCode.ACTION_UNVERIFIED.value,
            reversible=False,
        )
        body = {
            "window_id": window.window_id,
            "executable_id": desc.executable_id,
            "verification": status.value,
            "receipt": receipt.model_dump(mode="json"),
        }
        if status != VerificationStatus.VERIFIED:
            body["error_code"] = WindowsErrorCode.ACTION_UNVERIFIED.value
        return body

    async def focus_window(self, args: dict[str, Any], *, action_id: str) -> dict[str, Any]:
        requested = _now()
        window = self._require_window(args["window_id"])
        if args.get("expected_title"):
            if sanitize_match(args["expected_title"], window.title_sanitized) is False:
                return _err(WindowsErrorCode.CONTEXT_STALE, action_id, "window.focus")
        window = await self.backend.revalidate_window(window)
        focused = await self.backend.focus_window(window)
        self._windows[focused.window_id] = focused
        status = self.verifier.verify_focus(focused)
        receipt = ActionReceipt(
            action_id=action_id,
            tool_id="window.focus",
            target_type="window",
            target_identity=focused.window_id,
            requested_at=requested,
            authorized_at=requested,
            executed_at=_now(),
            verification_status=status,
            duration_ms=int((_now() - requested).total_seconds() * 1000),
            result_code="ok" if status == VerificationStatus.VERIFIED else WindowsErrorCode.WINDOW_NOT_FOREGROUND.value,
            reversible=True,
        )
        return {
            "window_id": focused.window_id,
            "foreground": focused.foreground,
            "verification": status.value,
            "receipt": receipt.model_dump(mode="json"),
            **(
                {"error_code": WindowsErrorCode.WINDOW_NOT_FOREGROUND.value}
                if status != VerificationStatus.VERIFIED
                else {}
            ),
        }

    async def close_safe(self, args: dict[str, Any], *, action_id: str) -> dict[str, Any]:
        requested = _now()
        target = args.get("target") or {}
        if target.get("kind") == "window_id":
            window = self._require_window(target["window_id"])
        elif target.get("kind") == "executable_id":
            windows = await self.backend.list_windows(include_minimized=True)
            matches = [w for w in windows if w.executable_id == target.get("executable_id")]
            if not matches:
                return _err(WindowsErrorCode.WINDOW_NOT_FOUND, action_id, "app.close_safe")
            if len(matches) > 1:
                return _err(WindowsErrorCode.WINDOW_AMBIGUOUS, action_id, "app.close_safe")
            window = matches[0]
            self._windows[window.window_id] = window
        else:
            return _err(WindowsErrorCode.ACTION_NOT_ALLOWED, action_id, "app.close_safe")
        window = await self.backend.revalidate_window(window)
        result = await self.backend.close_window_safe(window)
        if result.get("error_code") == WindowsErrorCode.USER_DECISION_REQUIRED.value:
            status, code = VerificationStatus.UNVERIFIED, WindowsErrorCode.USER_DECISION_REQUIRED.value
        else:
            still = False
            try:
                await self.backend.revalidate_window(window)
                still = True
            except Exception:
                still = False
            status, code = self.verifier.verify_closed(still, False)
        receipt = ActionReceipt(
            action_id=action_id,
            tool_id="app.close_safe",
            target_type="window",
            target_identity=window.window_id,
            requested_at=requested,
            authorized_at=requested,
            executed_at=_now(),
            verification_status=status,
            duration_ms=int((_now() - requested).total_seconds() * 1000),
            result_code=code or "ok",
            reversible=False,
        )
        body = {**result, "verification": status.value, "receipt": receipt.model_dump(mode="json")}
        if code:
            body["error_code"] = code
        return body

    async def inspect(self, args: dict[str, Any]) -> dict[str, Any]:
        window = await self.backend.revalidate_window(self._require_window(args["window_id"]))
        max_depth = min(int(args.get("max_depth", 4)), 8)
        max_nodes = min(int(args.get("max_nodes", 200)), 500)
        nodes = await self.backend.inspect_ui(window, max_depth=max_depth, max_nodes=max_nodes)
        return {
            "window_id": window.window_id,
            "nodes": [n.model_dump(mode="json") for n in nodes],
            "count": len(nodes),
        }

    async def find(self, args: dict[str, Any]) -> dict[str, Any]:
        window = await self.backend.revalidate_window(self._require_window(args["window_id"]))
        selector = UISelector(**(args.get("selector") or {}))
        from jarvis_core.windows_control.element_resolver import UIElementResolver

        resolution = await UIElementResolver(self.backend).resolve(window, selector)
        if resolution.state.value != "RESOLVED" or resolution.element is None:
            return {
                "error_code": resolution.reason_code or WindowsErrorCode.UIA_ELEMENT_NOT_FOUND.value,
                "state": resolution.state.value,
                "candidates": [c.model_dump(mode="json") for c in resolution.candidates],
            }
        return {"element": resolution.element.model_dump(mode="json"), "state": resolution.state.value}

    async def ui_action(self, tool_id: str, args: dict[str, Any], *, action_id: str) -> dict[str, Any]:
        from jarvis_core.windows_control.dialog_guard import DialogGuard
        from jarvis_core.windows_control.element_resolver import (
            UIElementResolver,
            is_sensitive_for_set_value,
        )
        from jarvis_windows_contracts.models import ActionResultSemantics, map_verification_to_semantics

        requested = _now()
        window = await self.backend.revalidate_window(self._require_window(args["window_id"]))

        # Unexpected dialog before mutation
        dialog = await DialogGuard.check_window(self.backend, window)
        if dialog is not None:
            return {
                **dialog,
                "action_id": action_id,
                "tool_id": tool_id,
                "verification": VerificationStatus.FAILED.value,
                "action_result": ActionResultSemantics.ACTION_FAILED.value,
            }

        selector = UISelector(**(args.get("selector") or {}))
        resolver = UIElementResolver(self.backend)
        prior = args.get("_prior_element")
        if prior is not None:
            from jarvis_windows_contracts.models import UIElementRef as _UIE

            if isinstance(prior, dict):
                prior = _UIE.model_validate(prior)
            resolution = await resolver.revalidate(window, prior)
        else:
            resolution = await resolver.resolve(window, selector)

        if resolution.state.value == "STALE":
            return _err(WindowsErrorCode.UI_ELEMENT_STALE, action_id, tool_id)
        if resolution.state.value == "AMBIGUOUS":
            return {
                "error_code": WindowsErrorCode.UIA_ELEMENT_AMBIGUOUS.value,
                "action_id": action_id,
                "tool_id": tool_id,
                "state": resolution.state.value,
                "candidates": [c.model_dump(mode="json") for c in resolution.candidates],
                "verification": VerificationStatus.FAILED.value,
            }
        if resolution.state.value != "RESOLVED" or resolution.element is None:
            code = WindowsErrorCode.UIA_ELEMENT_NOT_FOUND
            if resolution.reason_code == WindowsErrorCode.UIA_UNAVAILABLE.value:
                code = WindowsErrorCode.UIA_UNAVAILABLE
            elif resolution.reason_code == WindowsErrorCode.UIA_TARGET_CHANGED.value:
                code = WindowsErrorCode.UIA_TARGET_CHANGED
            return _err(code, action_id, tool_id)

        element = resolution.element
        if tool_id == "ui.set_value" and is_sensitive_for_set_value(element):
            return {
                "error_code": WindowsErrorCode.SENSITIVE_INPUT_DENIED.value,
                "action_id": action_id,
                "tool_id": tool_id,
                "verification": VerificationStatus.FAILED.value,
                "action_result": ActionResultSemantics.ACTION_FAILED.value,
            }

        # Resolve postconditions from manifest if present
        postconditions: list[str] = []
        control_id = args.get("control_id")
        if window.executable_id and hasattr(self.manifests, "get"):
            man = self.manifests.get(window.executable_id)
            if man and control_id and control_id in man.controls:
                act = (man.controls[control_id].actions or {}).get(tool_id.replace("ui.", ""))
                if act is None:
                    # map ui.invoke -> invoke
                    act = (man.controls[control_id].actions or {}).get(tool_id.split(".", 1)[-1])
                if act is not None:
                    postconditions = list(act.postconditions or [])

        try:
            if tool_id == "ui.invoke":
                result = await self.backend.invoke_ui(window, element)
                status, semantics = self.verifier.verify_invoke(
                    executed=bool(result.get("invoked")),
                    postconditions=postconditions or None,
                    postcondition_ok=None if postconditions else True,
                )
            elif tool_id == "ui.set_value":
                value = str(args.get("value") or "")
                result = await self.backend.set_value_ui(window, element, value)
                actual = None
                can_read = False
                if hasattr(self.backend, "get_value_ui"):
                    try:
                        read = await self.backend.get_value_ui(window, element)
                        actual = read.get("value")
                        can_read = bool(read.get("can_read_back"))
                    except Exception:
                        can_read = False
                status, semantics = self.verifier.verify_set_value(
                    executed=bool(result.get("set")),
                    expected=value,
                    actual=actual,
                    can_read_back=can_read,
                )
                if can_read:
                    result["read_back"] = actual
            elif tool_id == "ui.select":
                result = await self.backend.select_ui(window, element)
                selected = None
                if hasattr(self.backend, "is_selected_ui"):
                    try:
                        sel = await self.backend.is_selected_ui(window, element)
                        selected = sel.get("selected")
                    except Exception:
                        selected = None
                status, semantics = self.verifier.verify_select(
                    executed=bool(result.get("selected")),
                    selected=selected,
                )
            elif tool_id == "ui.toggle":
                result = await self.backend.toggle_ui(window, element)
                status, semantics = self.verifier.verify_toggle(
                    executed=bool(result.get("toggled")),
                    toggle_state=result.get("toggle_state"),
                )
            else:
                return _err(WindowsErrorCode.ACTION_NOT_ALLOWED, action_id, tool_id)
        except Exception as exc:  # BackendError codes
            code = getattr(exc, "code", None)
            if code == WindowsErrorCode.UIA_PATTERN_UNSUPPORTED:
                return {
                    "error_code": WindowsErrorCode.UI_ACTION_UNSUPPORTED.value,
                    "action_id": action_id,
                    "tool_id": tool_id,
                    "verification": VerificationStatus.FAILED.value,
                    "action_result": ActionResultSemantics.ACTION_FAILED.value,
                    "message": str(getattr(exc, "message", exc)),
                }
            if code == WindowsErrorCode.UIA_SENSITIVE_ELEMENT:
                return {
                    "error_code": WindowsErrorCode.SENSITIVE_INPUT_DENIED.value,
                    "action_id": action_id,
                    "tool_id": tool_id,
                    "verification": VerificationStatus.FAILED.value,
                    "action_result": ActionResultSemantics.ACTION_FAILED.value,
                }
            raise

        # Dialog after mutation
        dialog_after = await DialogGuard.check_window(self.backend, window)
        if dialog_after is not None:
            return {
                **dialog_after,
                "action_id": action_id,
                "tool_id": tool_id,
                "partial_result": result,
                "verification": VerificationStatus.UNVERIFIED.value,
                "action_result": ActionResultSemantics.ACTION_EXECUTED_UNVERIFIED.value,
            }

        result_code = "ok"
        if semantics == ActionResultSemantics.ACTION_EXECUTED_UNVERIFIED:
            result_code = WindowsErrorCode.ACTION_EXECUTED_UNVERIFIED.value
        elif semantics == ActionResultSemantics.ACTION_FAILED:
            result_code = WindowsErrorCode.ACTION_FAILED.value
        elif semantics == ActionResultSemantics.ACTION_VERIFIED:
            result_code = WindowsErrorCode.ACTION_VERIFIED.value

        receipt = ActionReceipt(
            action_id=action_id,
            tool_id=tool_id,
            target_type="ui_element",
            target_identity=element.element_id,
            requested_at=requested,
            authorized_at=requested,
            executed_at=_now(),
            verification_status=status,
            action_result=semantics,
            duration_ms=int((_now() - requested).total_seconds() * 1000),
            result_code=result_code,
            reversible=False,
            details={
                "patterns": element.supported_patterns,
                "selector": selector.model_dump(mode="json"),
                "runtime_identity": element.runtime_identity,
                "postconditions": postconditions,
            },
        )
        body = {
            **result,
            "verification": status.value,
            "action_result": semantics.value,
            "receipt": receipt.model_dump(mode="json"),
            "element_id": element.element_id,
        }
        if semantics != ActionResultSemantics.ACTION_VERIFIED:
            body["error_code"] = result_code
        return body

    async def volume_get(self) -> dict[str, Any]:
        v = await self.backend.get_volume()
        return v.model_dump(mode="json")

    async def volume_set(self, args: dict[str, Any], *, action_id: str) -> dict[str, Any]:
        requested = _now()
        level = int(args["level"])
        if level < 0 or level > 100:
            return _err(WindowsErrorCode.ACTION_NOT_ALLOWED, action_id, "audio.volume.set")
        previous = await self.backend.get_volume()
        actual = await self.backend.set_volume(level, args.get("muted"))
        status = self.verifier.verify_volume(level, actual)
        receipt = ActionReceipt(
            action_id=action_id,
            tool_id="audio.volume.set",
            target_type="audio",
            target_identity="master",
            requested_at=requested,
            authorized_at=requested,
            executed_at=_now(),
            verification_status=status,
            duration_ms=int((_now() - requested).total_seconds() * 1000),
            result_code="ok" if status == VerificationStatus.VERIFIED else WindowsErrorCode.VERIFICATION_FAILED.value,
            reversible=True,
            details={"previous_level": previous.level},
        )
        body = {
            **actual.model_dump(mode="json"),
            "previous_level": previous.level,
            "verification": status.value,
            "receipt": receipt.model_dump(mode="json"),
        }
        if status != VerificationStatus.VERIFIED:
            body["error_code"] = WindowsErrorCode.VERIFICATION_FAILED.value
        return body

    def _require_window(self, window_id: str):
        w = self._windows.get(window_id)
        if w is None:
            raise KeyError(window_id)
        return w


def sanitize_match(expected: str, actual: str) -> bool:
    return expected.strip().lower() in (actual or "").lower() or (actual or "").lower() in expected.strip().lower()


def _err(code: WindowsErrorCode, action_id: str, tool_id: str) -> dict[str, Any]:
    return {
        "error_code": code.value,
        "action_id": action_id,
        "tool_id": tool_id,
        "verification": VerificationStatus.FAILED.value,
    }
