from __future__ import annotations

import os
import subprocess
from typing import Any

from jarvis_windows_contracts.errors import WindowsErrorCode
from jarvis_windows_contracts.models import ExecutableDescriptor, WindowRef, utc_now
from jarvis_windows.sanitize import sanitize_title, title_hash


def _integrity_label(rid: int) -> str:
    if rid >= 0x4000:
        return "system"
    if rid >= 0x3000:
        return "high"
    if rid >= 0x2000:
        return "medium"
    if rid >= 0x1000:
        return "low"
    return "low"


def get_process_integrity_level(pid: int) -> str | None:
    try:
        import win32api
        import win32con
        import win32security

        handle = win32api.OpenProcess(
            win32con.PROCESS_QUERY_LIMITED_INFORMATION, False, pid
        )
        try:
            token = win32security.OpenProcessToken(handle, win32con.TOKEN_QUERY)
            try:
                il = win32security.GetTokenInformation(
                    token, win32security.TokenIntegrityLevel
                )
                sid = il[0] if isinstance(il, tuple) else il[2]
                rid = sid.GetSubAuthority(sid.GetSubAuthorityCount() - 1)
                return _integrity_label(int(rid))
            finally:
                win32api.CloseHandle(token)
        finally:
            win32api.CloseHandle(handle)
    except Exception:
        return None


def get_self_integrity_level() -> str | None:
    return get_process_integrity_level(os.getpid())


class BackendError(Exception):
    def __init__(self, code: WindowsErrorCode, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


class Win32WindowBackend:
    """HWND / PID / foreground / WM_CLOSE via pywin32."""

    def __init__(self, process_resolver) -> None:
        self._resolve_exe = process_resolver

    def list_windows(self, *, include_minimized: bool = False, name_contains: str | None = None) -> list[WindowRef]:
        import win32con
        import win32gui
        import win32process

        out: list[WindowRef] = []
        foreground = win32gui.GetForegroundWindow()

        def _enum(hwnd: int, _param: Any) -> None:
            if not win32gui.IsWindowVisible(hwnd):
                return
            title = win32gui.GetWindowText(hwnd) or ""
            if not title.strip():
                return
            placement = win32gui.GetWindowPlacement(hwnd)
            minimized = placement[1] == win32con.SW_SHOWMINIMIZED
            if minimized and not include_minimized:
                return
            if name_contains and name_contains.lower() not in title.lower():
                return
            try:
                _tid, pid = win32process.GetWindowThreadProcessId(hwnd)
            except Exception:
                return
            process_name = _process_name(pid)
            class_name = win32gui.GetClassName(hwnd)
            out.append(
                WindowRef(
                    hwnd=int(hwnd),
                    pid=int(pid),
                    process_name=process_name,
                    executable_id=self._resolve_exe(process_name),
                    title_sanitized=sanitize_title(title),
                    title_hash=title_hash(title),
                    class_name=class_name,
                    visible=True,
                    minimized=minimized,
                    foreground=hwnd == foreground,
                    integrity_level=get_process_integrity_level(int(pid)),
                    resolved_at=utc_now(),
                )
            )

        win32gui.EnumWindows(_enum, None)
        return out

    def get_active_window(self) -> WindowRef | None:
        import win32gui

        hwnd = win32gui.GetForegroundWindow()
        if not hwnd:
            return None
        for w in self.list_windows(include_minimized=True):
            if w.hwnd == hwnd:
                return w
        return None

    def revalidate(self, window: WindowRef) -> WindowRef:
        import win32gui
        import win32process

        if not win32gui.IsWindow(window.hwnd):
            raise BackendError(WindowsErrorCode.WINDOW_NOT_FOUND, "hwnd invalid")
        try:
            _tid, pid = win32process.GetWindowThreadProcessId(window.hwnd)
        except Exception as exc:
            raise BackendError(WindowsErrorCode.WINDOW_CHANGED, "pid unavailable") from exc
        process_name = _process_name(pid)
        class_name = win32gui.GetClassName(window.hwnd)
        if pid != window.pid or process_name.lower() != window.process_name.lower() or class_name != window.class_name:
            raise BackendError(WindowsErrorCode.WINDOW_CHANGED, "identity mismatch")
        title = win32gui.GetWindowText(window.hwnd) or ""
        return WindowRef(
            window_id=window.window_id,
            hwnd=window.hwnd,
            pid=pid,
            process_name=process_name,
            executable_id=window.executable_id or self._resolve_exe(process_name),
            title_sanitized=sanitize_title(title),
            title_hash=title_hash(title),
            class_name=class_name,
            visible=bool(win32gui.IsWindowVisible(window.hwnd)),
            minimized=False,
            foreground=win32gui.GetForegroundWindow() == window.hwnd,
            integrity_level=get_process_integrity_level(pid),
            resolved_at=utc_now(),
        )

    def focus(self, window: WindowRef) -> WindowRef:
        import win32con
        import win32gui

        current = self.revalidate(window)
        try:
            win32gui.ShowWindow(current.hwnd, win32con.SW_RESTORE)
            win32gui.SetForegroundWindow(current.hwnd)
        except Exception as exc:
            raise BackendError(WindowsErrorCode.WINDOW_NOT_FOREGROUND, str(exc)) from exc
        return self.revalidate(current)

    def close_safe(self, window: WindowRef) -> dict[str, Any]:
        import win32con
        import win32gui

        current = self.revalidate(window)
        win32gui.PostMessage(current.hwnd, win32con.WM_CLOSE, 0, 0)
        return {"status": "close_posted", "window_id": current.window_id, "hwnd": current.hwnd}

    def launch(self, descriptor: ExecutableDescriptor, args: list[str] | None = None) -> None:
        target = os.path.expandvars(descriptor.launch_target)
        args = args or []
        try:
            if descriptor.launch_type.value == "path":
                subprocess.Popen([target, *args], shell=False)  # noqa: S603 — fixed registry target
            elif descriptor.launch_type.value == "app_uri":
                os.startfile(target)  # type: ignore[attr-defined]
            else:
                # shell_app: start via shell association name
                subprocess.Popen(["cmd", "/c", "start", "", target, *args], shell=False)  # noqa: S603
        except Exception as exc:
            raise BackendError(WindowsErrorCode.LAUNCH_FAILED, str(exc)) from exc


def _process_name(pid: int) -> str:
    try:
        import win32api
        import win32con
        import win32process

        handle = win32api.OpenProcess(win32con.PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
        try:
            return win32process.GetModuleFileNameEx(handle, 0).split("\\")[-1]
        finally:
            win32api.CloseHandle(handle)
    except Exception:
        return f"pid_{pid}"
