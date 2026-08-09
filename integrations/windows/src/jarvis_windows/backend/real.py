from __future__ import annotations

import asyncio
import time
from typing import Any

from jarvis_windows_contracts.errors import WindowsErrorCode
from jarvis_windows_contracts.models import (
    ExecutableDescriptor,
    UIElementRef,
    UISelector,
    VolumeState,
    WindowRef,
)
from jarvis_windows.backend.core_audio import BackendError as AudioError
from jarvis_windows.backend.core_audio import WindowsCoreAudioAdapter
from jarvis_windows.backend.uia import BackendError as UiaError
from jarvis_windows.backend.uia import UiaBackend
from jarvis_windows.backend.win32_windows import BackendError as Win32Error
from jarvis_windows.backend.win32_windows import Win32WindowBackend


class BackendError(Exception):
    def __init__(self, code: WindowsErrorCode, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


class RealWindowsAutomationBackend:
    def __init__(self, process_resolver) -> None:
        self._win32 = Win32WindowBackend(process_resolver)
        self._uia = UiaBackend()
        self._audio = WindowsCoreAudioAdapter()
        self._id_by_hwnd: dict[int, str] = {}

    async def status(self) -> dict[str, Any]:
        return {"mode": "real", "available": True, "backend": "pywinauto+pywin32+pycaw"}

    async def list_applications(self) -> list[dict[str, Any]]:
        # Minimal — registry enriched by service layer
        return []

    async def list_windows(
        self, *, include_minimized: bool = False, name_contains: str | None = None
    ) -> list[WindowRef]:
        windows = await asyncio.to_thread(
            self._win32.list_windows, include_minimized=include_minimized, name_contains=name_contains
        )
        for w in windows:
            if w.hwnd in self._id_by_hwnd:
                w.window_id = self._id_by_hwnd[w.hwnd]
            else:
                self._id_by_hwnd[w.hwnd] = w.window_id
        return windows

    async def get_active_window(self) -> WindowRef | None:
        w = await asyncio.to_thread(self._win32.get_active_window)
        if w and w.hwnd in self._id_by_hwnd:
            w.window_id = self._id_by_hwnd[w.hwnd]
        elif w:
            self._id_by_hwnd[w.hwnd] = w.window_id
        return w

    async def revalidate_window(self, window: WindowRef) -> WindowRef:
        try:
            return await asyncio.to_thread(self._win32.revalidate, window)
        except Win32Error as exc:
            raise BackendError(exc.code, exc.message) from exc

    async def open_application(
        self, descriptor: ExecutableDescriptor, args: list[str] | None = None
    ) -> WindowRef:
        await asyncio.to_thread(self._win32.launch, descriptor, args)
        expected = {n.lower() for n in descriptor.expected_process_names}
        deadline = time.time() + 15
        while time.time() < deadline:
            windows = await self.list_windows(include_minimized=True)
            # Prefer ApplicationFrameWindow for UWP (Calculator) — CoreWindow HWNDs
            # have an empty UIA child tree and break ui.invoke.
            ranked = sorted(
                windows,
                key=lambda w: (
                    0 if (w.class_name or "") == "ApplicationFrameWindow" else 1,
                    0 if w.foreground else 1,
                ),
            )
            for w in ranked:
                if w.process_name.lower() in expected or w.executable_id == descriptor.executable_id:
                    w.executable_id = descriptor.executable_id
                    self._id_by_hwnd[w.hwnd] = w.window_id
                    return w
            await asyncio.sleep(0.25)
        raise BackendError(WindowsErrorCode.APP_NOT_FOUND, "window did not appear")

    async def focus_window(self, window: WindowRef) -> WindowRef:
        try:
            return await asyncio.to_thread(self._win32.focus, window)
        except Win32Error as exc:
            raise BackendError(exc.code, exc.message) from exc

    async def close_window_safe(self, window: WindowRef) -> dict[str, Any]:
        try:
            posted = await asyncio.to_thread(self._win32.close_safe, window)
        except Win32Error as exc:
            raise BackendError(exc.code, exc.message) from exc
        for _ in range(10):
            await asyncio.sleep(0.25)
            try:
                await self.revalidate_window(window)
            except BackendError as exc:
                if exc.code == WindowsErrorCode.WINDOW_NOT_FOUND:
                    return {"status": "closed", "window_id": window.window_id, **posted}
                raise
        # Still present — check for unsaved dialogue via UIA loosely
        try:
            nodes = await asyncio.to_thread(self._uia.inspect, window, max_depth=2, max_nodes=50)
            for n in nodes:
                nm = (n.name or "").lower()
                if any(x in nm for x in ("save", "don't save", "dont save", "cancel")):
                    return {
                        "status": "user_decision_required",
                        "error_code": WindowsErrorCode.USER_DECISION_REQUIRED.value,
                    }
        except Exception:
            pass
        # Calculator / Store apps may linger briefly; treat as still-present decision
        return {
            "status": "user_decision_required",
            "error_code": WindowsErrorCode.USER_DECISION_REQUIRED.value,
            "detail": "window still present after WM_CLOSE",
        }

    async def inspect_ui(
        self, window: WindowRef, *, max_depth: int = 4, max_nodes: int = 200
    ) -> list[UIElementRef]:
        try:
            return await asyncio.to_thread(self._uia.inspect, window, max_depth=max_depth, max_nodes=max_nodes)
        except UiaError as exc:
            raise BackendError(exc.code, exc.message) from exc

    async def find_ui(self, window: WindowRef, selector: UISelector) -> UIElementRef:
        try:
            return await asyncio.to_thread(self._uia.find, window, selector)
        except UiaError as exc:
            raise BackendError(exc.code, exc.message) from exc

    async def invoke_ui(self, window: WindowRef, element: UIElementRef) -> dict[str, Any]:
        try:
            return await asyncio.to_thread(self._uia.invoke, window, element)
        except UiaError as exc:
            raise BackendError(exc.code, exc.message) from exc

    async def set_value_ui(self, window: WindowRef, element: UIElementRef, value: str) -> dict[str, Any]:
        try:
            return await asyncio.to_thread(self._uia.set_value, window, element, value)
        except UiaError as exc:
            raise BackendError(exc.code, exc.message) from exc

    async def select_ui(self, window: WindowRef, element: UIElementRef) -> dict[str, Any]:
        try:
            return await asyncio.to_thread(self._uia.select, window, element)
        except UiaError as exc:
            raise BackendError(exc.code, exc.message) from exc

    async def toggle_ui(self, window: WindowRef, element: UIElementRef) -> dict[str, Any]:
        try:
            return await asyncio.to_thread(self._uia.toggle, window, element)
        except UiaError as exc:
            raise BackendError(exc.code, exc.message) from exc

    async def get_value_ui(self, window: WindowRef, element: UIElementRef) -> dict[str, Any]:
        try:
            return await asyncio.to_thread(self._uia.get_value, window, element)
        except UiaError as exc:
            raise BackendError(exc.code, exc.message) from exc

    async def is_selected_ui(self, window: WindowRef, element: UIElementRef) -> dict[str, Any]:
        try:
            return await asyncio.to_thread(self._uia.is_selected, window, element)
        except UiaError as exc:
            raise BackendError(exc.code, exc.message) from exc

    async def get_volume(self) -> VolumeState:
        try:
            return await asyncio.to_thread(self._audio.get)
        except AudioError as exc:
            raise BackendError(exc.code, exc.message) from exc

    async def set_volume(self, level: int, muted: bool | None = None) -> VolumeState:
        try:
            return await asyncio.to_thread(self._audio.set, level, muted)
        except AudioError as exc:
            raise BackendError(exc.code, exc.message) from exc
