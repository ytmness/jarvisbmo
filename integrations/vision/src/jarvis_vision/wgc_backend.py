"""Windows Graphics Capture backend using LearningModelDevice for D3D11."""

from __future__ import annotations

import asyncio
import base64
import threading
import time
from typing import Any

from jarvis_vision_contracts.errors import VisionError, VisionErrorCode
from jarvis_vision_contracts.models import CaptureResult, ProviderImage
from jarvis_windows_contracts.models import WindowRef

from jarvis_vision.imaging import sha256_bytes

_apartment_lock = threading.Lock()
_apartment_ready = False


def _ensure_apartment() -> None:
    global _apartment_ready
    with _apartment_lock:
        if _apartment_ready:
            return
        from winrt.runtime import ApartmentType, init_apartment

        init_apartment(ApartmentType.MULTI_THREADED)
        _apartment_ready = True


async def _read_stream_bytes(stream: Any, size: int) -> bytes:
    from winrt.windows.storage.streams import DataReader

    stream.seek(0)
    reader = DataReader(stream)
    await reader.load_async(size)
    buffer = reader.read_buffer(size)
    return bytes(bytearray(buffer))


class WindowsGraphicsCaptureBackend:
    BACKEND_ID = "windows_graphics_capture"

    def __init__(self) -> None:
        self._captures: dict[str, bytes] = {}
        _ensure_apartment()

    async def status(self) -> dict[str, Any]:
        try:
            _ensure_apartment()
            from winrt.windows.ai.machinelearning import (
                LearningModelDevice,
                LearningModelDeviceKind,
            )

            device = LearningModelDevice(
                LearningModelDeviceKind.DIRECTX_HIGH_PERFORMANCE
            ).direct3d11_device
            return {
                "available": device is not None,
                "backend_id": self.BACKEND_ID,
                "device_source": "learning_model_device",
                "degraded": False,
            }
        except Exception as exc:
            return {
                "available": False,
                "backend_id": self.BACKEND_ID,
                "device_source": "learning_model_device",
                "degraded": False,
                "error": str(exc),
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
                self._capture_hwnd(window.hwnd, max_dimension),
                timeout=10.0,
            )
        except asyncio.TimeoutError as exc:
            raise VisionError(
                VisionErrorCode.CAPTURE_BACKEND_UNSUPPORTED_FOR_WINDOW,
                "WGC frame timeout",
            ) from exc
        except VisionError:
            raise
        except Exception as exc:
            raise VisionError(
                VisionErrorCode.CAPTURE_BACKEND_UNSUPPORTED_FOR_WINDOW,
                str(exc),
            ) from exc

        if not png_bytes or len(png_bytes) < 100:
            raise VisionError(
                VisionErrorCode.CAPTURE_BACKEND_UNSUPPORTED_FOR_WINDOW,
                "WGC produced empty PNG",
            )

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
            degraded=False,
            latency_ms=latency_ms,
            image=ProviderImage(data_base64=b64, width=width, height=height),
        )
        self._captures[result.capture_id] = png_bytes
        return result

    async def _capture_hwnd(self, hwnd: int, max_dimension: int) -> tuple[bytes, int, int]:
        _ensure_apartment()
        import winrt.windows.graphics.capture as capture
        import winrt.windows.graphics.capture.interop as capture_interop
        import winrt.windows.graphics.directx as directx
        import winrt.windows.graphics.imaging as imaging
        from winrt.windows.ai.machinelearning import (
            LearningModelDevice,
            LearningModelDeviceKind,
        )
        from winrt.windows.graphics import SizeInt32
        from winrt.windows.storage.streams import InMemoryRandomAccessStream

        device = LearningModelDevice(
            LearningModelDeviceKind.DIRECTX_HIGH_PERFORMANCE
        ).direct3d11_device
        item = capture_interop.create_for_window(hwnd)
        size = item.size
        if size.width <= 0 or size.height <= 0:
            raise VisionError(
                VisionErrorCode.CAPTURE_BACKEND_UNSUPPORTED_FOR_WINDOW,
                "invalid capture item size",
            )

        pool = capture.Direct3D11CaptureFramePool.create_free_threaded(
            device,
            directx.DirectXPixelFormat.B8_G8_R8_A8_UINT_NORMALIZED,
            1,
            SizeInt32(size.width, size.height),
        )
        session = pool.create_capture_session(item)
        session.is_cursor_capture_enabled = False
        frames: list[Any] = []
        event = asyncio.Event()

        def on_frame(_sender: Any, _args: Any) -> None:
            frame = pool.try_get_next_frame()
            if frame is not None and not frames:
                frames.append(frame)
                event.set()

        token = pool.add_frame_arrived(on_frame)
        session.start_capture()
        try:
            await asyncio.wait_for(event.wait(), timeout=5.0)
        except asyncio.TimeoutError as exc:
            pool.remove_frame_arrived(token)
            session.close()
            pool.close()
            raise VisionError(
                VisionErrorCode.CAPTURE_BACKEND_UNSUPPORTED_FOR_WINDOW,
                "WGC frame timeout",
            ) from exc

        if not frames:
            pool.remove_frame_arrived(token)
            session.close()
            pool.close()
            raise VisionError(
                VisionErrorCode.CAPTURE_BACKEND_UNSUPPORTED_FOR_WINDOW,
                "WGC returned no frame",
            )

        frame = frames[0]
        surface = frame.surface
        bitmap = await imaging.SoftwareBitmap.create_copy_from_surface_async(surface)
        stream = InMemoryRandomAccessStream()
        encoder = await imaging.BitmapEncoder.create_async(
            imaging.BitmapEncoder.png_encoder_id,
            stream,
        )
        encoder.set_software_bitmap(bitmap)
        w, h = bitmap.pixel_width, bitmap.pixel_height
        scale = min(1.0, max_dimension / max(w, h))
        out_w, out_h = w, h
        if scale < 1.0:
            out_w = max(1, int(w * scale))
            out_h = max(1, int(h * scale))
            encoder.bitmap_transform.scaled_width = out_w
            encoder.bitmap_transform.scaled_height = out_h
            encoder.bitmap_transform.interpolation_mode = (
                imaging.BitmapInterpolationMode.FANT
            )
        await encoder.flush_async()
        png_size = int(stream.size)
        png_bytes = await _read_stream_bytes(stream, png_size)

        pool.remove_frame_arrived(token)
        session.close()
        pool.close()
        frame.close()
        bitmap.close()

        if not png_bytes or png_size < 100:
            raise VisionError(
                VisionErrorCode.CAPTURE_BACKEND_UNSUPPORTED_FOR_WINDOW,
                "WGC produced empty PNG",
            )
        return png_bytes, out_w, out_h

    async def dispose(self, capture_id: str) -> None:
        self._captures.pop(capture_id, None)
