"""Degraded Win32 PrintWindow capture backend (target HWND only)."""

from __future__ import annotations

import asyncio
import base64
import time
from typing import Any

from jarvis_vision_contracts.errors import VisionError, VisionErrorCode
from jarvis_vision_contracts.models import CaptureResult, ProviderImage
from jarvis_windows_contracts.models import WindowRef

from jarvis_vision.imaging import encode_png_rgba, is_mostly_black, resize_rgba_nearest, sha256_bytes

PW_RENDERFULLCONTENT = 2


class Win32PrintWindowCaptureBackend:
    BACKEND_ID = "win32_printwindow"

    def __init__(self) -> None:
        self._captures: dict[str, bytes] = {}

    async def status(self) -> dict[str, Any]:
        return {
            "available": True,
            "backend_id": self.BACKEND_ID,
            "degraded": True,
        }

    async def capture_window(
        self,
        window: WindowRef,
        *,
        max_dimension: int = 1280,
        image_quality: int = 85,
    ) -> CaptureResult:
        del image_quality
        started = time.perf_counter()
        try:
            png_bytes, width, height = await asyncio.wait_for(
                asyncio.to_thread(self._capture_sync, window.hwnd, max_dimension),
                timeout=10.0,
            )
        except asyncio.TimeoutError as exc:
            raise VisionError(
                VisionErrorCode.CAPTURE_BACKEND_UNSUPPORTED_FOR_WINDOW,
                "PrintWindow timeout",
            ) from exc
        except VisionError:
            raise
        except Exception as exc:
            raise VisionError(
                VisionErrorCode.CAPTURE_BACKEND_UNSUPPORTED_FOR_WINDOW,
                str(exc),
            ) from exc

        image_hash = sha256_bytes(png_bytes)
        b64 = base64.b64encode(png_bytes).decode("ascii")
        latency_ms = (time.perf_counter() - started) * 1000.0
        result = CaptureResult(
            window_id=window.window_id,
            width=width,
            height=height,
            image_hash=image_hash,
            byte_count=len(png_bytes),
            backend_id=self.BACKEND_ID,
            degraded=True,
            latency_ms=latency_ms,
            image=ProviderImage(data_base64=b64, width=width, height=height),
        )
        self._captures[result.capture_id] = png_bytes
        return result

    def _capture_sync(self, hwnd: int, max_dimension: int) -> tuple[bytes, int, int]:
        import ctypes
        from ctypes import wintypes

        import win32gui
        import win32ui

        if not win32gui.IsWindow(hwnd):
            raise VisionError(
                VisionErrorCode.CAPTURE_BACKEND_UNSUPPORTED_FOR_WINDOW,
                "invalid hwnd",
            )

        left, top, right, bottom = win32gui.GetWindowRect(hwnd)
        width = right - left
        height = bottom - top
        if width <= 0 or height <= 0:
            raise VisionError(
                VisionErrorCode.CAPTURE_BACKEND_UNSUPPORTED_FOR_WINDOW,
                "empty window rect",
            )

        # win32gui.PrintWindow is missing in some pywin32 builds — use user32 via ctypes.
        print_window = ctypes.windll.user32.PrintWindow
        print_window.argtypes = [wintypes.HWND, wintypes.HDC, wintypes.UINT]
        print_window.restype = wintypes.BOOL

        hwnd_dc = win32gui.GetWindowDC(hwnd)
        mfc_dc = None
        save_dc = None
        bitmap = None
        try:
            mfc_dc = win32ui.CreateDCFromHandle(hwnd_dc)
            save_dc = mfc_dc.CreateCompatibleDC()
            bitmap = win32ui.CreateBitmap()
            bitmap.CreateCompatibleBitmap(mfc_dc, width, height)
            save_dc.SelectObject(bitmap)
            hdc = save_dc.GetSafeHdc()
            ok = print_window(int(hwnd), int(hdc), PW_RENDERFULLCONTENT)
            if not ok:
                # Flag 2 unsupported on some DWM paths — retry classic PrintWindow.
                ok = print_window(int(hwnd), int(hdc), 0)
            if not ok:
                raise VisionError(
                    VisionErrorCode.CAPTURE_BACKEND_UNSUPPORTED_FOR_WINDOW,
                    "PrintWindow failed",
                )

            bmpstr = bitmap.GetBitmapBits(True)
        finally:
            try:
                if bitmap is not None:
                    win32gui.DeleteObject(bitmap.GetHandle())
            except Exception:
                pass
            try:
                if save_dc is not None:
                    save_dc.DeleteDC()
            except Exception:
                pass
            try:
                if mfc_dc is not None:
                    mfc_dc.DeleteDC()
            except Exception:
                pass
            win32gui.ReleaseDC(hwnd, hwnd_dc)

        rgba = bytearray(len(bmpstr))
        for i in range(0, len(bmpstr), 4):
            b, g, r = bmpstr[i], bmpstr[i + 1], bmpstr[i + 2]
            rgba[i] = r
            rgba[i + 1] = g
            rgba[i + 2] = b
            rgba[i + 3] = 255

        out_w, out_h = width, height
        if max(width, height) > max_dimension:
            scale = max_dimension / max(width, height)
            out_w = max(1, int(width * scale))
            out_h = max(1, int(height * scale))
            rgba = bytearray(resize_rgba_nearest(bytes(rgba), width, height, out_w, out_h))

        if is_mostly_black(bytes(rgba), width=out_w, height=out_h):
            raise VisionError(
                VisionErrorCode.CAPTURE_BACKEND_UNSUPPORTED_FOR_WINDOW,
                "PrintWindow produced mostly black frame",
            )

        png_bytes = encode_png_rgba(out_w, out_h, bytes(rgba))
        return png_bytes, out_w, out_h

    async def dispose(self, capture_id: str) -> None:
        self._captures.pop(capture_id, None)
