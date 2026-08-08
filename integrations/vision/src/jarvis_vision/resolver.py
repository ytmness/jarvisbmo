"""Select and hold a sticky screen capture backend."""

from __future__ import annotations

import asyncio
import os
from typing import Literal

from jarvis_vision_contracts.errors import VisionError, VisionErrorCode
from jarvis_vision_contracts.models import BackendAvailability, ScreenCaptureBackend

from jarvis_vision.fakes import FakeScreenCaptureBackend
from jarvis_vision.printwindow_backend import Win32PrintWindowCaptureBackend
from jarvis_vision.wgc_backend import WindowsGraphicsCaptureBackend

CaptureMode = Literal["wgc", "printwindow", "fake", "auto"]


def _run_probe(coro):
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(coro)
    else:
        if loop.is_running():
            import concurrent.futures

            with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
                return pool.submit(asyncio.run, coro).result()
        return loop.run_until_complete(coro)


class ScreenCaptureBackendResolver:
    """Resolve one capture backend at construction time; no mid-capture fallback."""

    def __init__(self, *, mode: str | None = None) -> None:
        env_mode = os.environ.get("JARVIS_VISION_CAPTURE_MODE", "auto")
        self._requested_mode: CaptureMode = (mode or env_mode).lower()  # type: ignore[assignment]
        self._backend: ScreenCaptureBackend | None = None
        self._availability: BackendAvailability = BackendAvailability.NO_REAL_CAPTURE_BACKEND
        self._degraded = False
        self._select_backend()

    @property
    def backend(self) -> ScreenCaptureBackend:
        if self._backend is None:
            raise VisionError(
                VisionErrorCode.NO_REAL_CAPTURE_BACKEND,
                "no capture backend selected",
            )
        return self._backend

    @property
    def availability(self) -> BackendAvailability:
        return self._availability

    @property
    def degraded(self) -> bool:
        return self._degraded

    def _select_backend(self) -> None:
        mode = self._requested_mode
        if mode == "fake":
            self._backend = FakeScreenCaptureBackend()
            self._availability = BackendAvailability.WGC_UNAVAILABLE
            self._degraded = False
            return

        if mode == "wgc":
            backend = self._try_wgc()
            if backend is None:
                raise VisionError(
                    VisionErrorCode.NO_REAL_CAPTURE_BACKEND,
                    "WGC backend unavailable",
                )
            self._backend = backend
            self._availability = BackendAvailability.WGC_AVAILABLE
            self._degraded = False
            return

        if mode == "printwindow":
            backend = self._try_printwindow()
            if backend is None:
                raise VisionError(
                    VisionErrorCode.NO_REAL_CAPTURE_BACKEND,
                    "PrintWindow backend unavailable",
                )
            self._backend = backend
            self._availability = BackendAvailability.WIN32_FALLBACK_AVAILABLE
            self._degraded = True
            return

        if mode == "auto":
            wgc = self._try_wgc()
            if wgc is not None:
                self._backend = wgc
                self._availability = BackendAvailability.WGC_AVAILABLE
                self._degraded = False
                return
            pw = self._try_printwindow()
            if pw is not None:
                self._backend = pw
                self._availability = BackendAvailability.WIN32_FALLBACK_AVAILABLE
                self._degraded = True
                return
            raise VisionError(
                VisionErrorCode.NO_REAL_CAPTURE_BACKEND,
                "no real capture backend available",
            )

        raise VisionError(
            VisionErrorCode.INVALID_ARGUMENT,
            f"unknown capture mode: {mode}",
        )

    def _try_wgc(self) -> WindowsGraphicsCaptureBackend | None:
        try:
            backend = WindowsGraphicsCaptureBackend()
            status = _run_probe(backend.status())
            if status.get("available"):
                return backend
        except Exception:
            return None
        return None

    def _try_printwindow(self) -> Win32PrintWindowCaptureBackend | None:
        try:
            backend = Win32PrintWindowCaptureBackend()
            status = _run_probe(backend.status())
            if status.get("available"):
                return backend
        except Exception:
            return None
        return None
