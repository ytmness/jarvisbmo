"""Jarvis vision capture backends (Phase 9)."""

from __future__ import annotations

import os

from jarvis_vision.d3d11_interop import D3D11InteropBridge
from jarvis_vision.fakes import FakeScreenCaptureBackend
from jarvis_vision.printwindow_backend import Win32PrintWindowCaptureBackend
from jarvis_vision.resolver import ScreenCaptureBackendResolver
from jarvis_vision.wgc_backend import WindowsGraphicsCaptureBackend


def build_vision_stack(*, mode: str | None = None) -> ScreenCaptureBackendResolver:
    selected = mode or os.environ.get("JARVIS_VISION_CAPTURE_MODE", "auto")
    return ScreenCaptureBackendResolver(mode=selected)


__all__ = [
    "D3D11InteropBridge",
    "FakeScreenCaptureBackend",
    "ScreenCaptureBackendResolver",
    "Win32PrintWindowCaptureBackend",
    "WindowsGraphicsCaptureBackend",
    "build_vision_stack",
]
