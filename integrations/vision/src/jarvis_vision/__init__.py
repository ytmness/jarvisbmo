"""Jarvis vision capture backends (Phase 9)."""

from __future__ import annotations

import os
from typing import Any

from jarvis_vision.fakes import FakeScreenCaptureBackend
from jarvis_vision.resolver import ScreenCaptureBackendResolver

# Windows-only capture backends — import lazily so Linux/fake tests can load the package.
D3D11InteropBridge: Any = None
Win32PrintWindowCaptureBackend: Any = None
WindowsGraphicsCaptureBackend: Any = None


def _load_windows_backends() -> None:
    global D3D11InteropBridge, Win32PrintWindowCaptureBackend, WindowsGraphicsCaptureBackend
    if D3D11InteropBridge is not None:
        return
    from jarvis_vision.d3d11_interop import D3D11InteropBridge as _D3D
    from jarvis_vision.printwindow_backend import Win32PrintWindowCaptureBackend as _PW
    from jarvis_vision.wgc_backend import WindowsGraphicsCaptureBackend as _WGC

    D3D11InteropBridge = _D3D
    Win32PrintWindowCaptureBackend = _PW
    WindowsGraphicsCaptureBackend = _WGC


def build_vision_stack(*, mode: str | None = None) -> ScreenCaptureBackendResolver:
    selected = mode or os.environ.get("JARVIS_VISION_CAPTURE_MODE", "auto")
    if selected != "fake":
        try:
            _load_windows_backends()
        except ImportError:
            # Non-Windows hosts fall back to fake capture stack.
            selected = "fake"
    return ScreenCaptureBackendResolver(mode=selected)


def __getattr__(name: str) -> Any:
    if name in {
        "D3D11InteropBridge",
        "Win32PrintWindowCaptureBackend",
        "WindowsGraphicsCaptureBackend",
    }:
        _load_windows_backends()
        return globals()[name]
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


__all__ = [
    "D3D11InteropBridge",
    "FakeScreenCaptureBackend",
    "ScreenCaptureBackendResolver",
    "Win32PrintWindowCaptureBackend",
    "WindowsGraphicsCaptureBackend",
    "build_vision_stack",
]
