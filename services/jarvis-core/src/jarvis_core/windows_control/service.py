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
        el = await self.backend.find_ui(window, selector)
        return {"element": el.model_dump(mode="json")}

    async def ui_action(self, tool_id: str, args: dict[str, Any], *, action_id: str) -> dict[str, Any]:
        requested = _now()
        window = await self.backend.revalidate_window(self._require_window(args["window_id"]))
        selector = UISelector(**(args.get("selector") or {}))
        element = await self.backend.find_ui(window, selector)
        if element.sensitive and tool_id == "ui.set_value":
            return _err(WindowsErrorCode.UIA_SENSITIVE_ELEMENT, action_id, tool_id)
        if tool_id == "ui.invoke":
            result = await self.backend.invoke_ui(window, element)
        elif tool_id == "ui.set_value":
            result = await self.backend.set_value_ui(window, element, str(args.get("value") or ""))
        elif tool_id == "ui.select":
            result = await self.backend.select_ui(window, element)
        elif tool_id == "ui.toggle":
            result = await self.backend.toggle_ui(window, element)
        else:
            return _err(WindowsErrorCode.ACTION_NOT_ALLOWED, action_id, tool_id)
        status = VerificationStatus.VERIFIED if result else VerificationStatus.UNVERIFIED
        receipt = ActionReceipt(
            action_id=action_id,
            tool_id=tool_id,
            target_type="ui_element",
            target_identity=element.element_id,
            requested_at=requested,
            authorized_at=requested,
            executed_at=_now(),
            verification_status=status,
            duration_ms=int((_now() - requested).total_seconds() * 1000),
            result_code="ok",
            reversible=False,
            details={"patterns": element.supported_patterns},
        )
        return {**result, "verification": status.value, "receipt": receipt.model_dump(mode="json")}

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
