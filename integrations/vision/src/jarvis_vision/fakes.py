"""In-memory fake screen capture backend for tests."""

from __future__ import annotations

import base64
from dataclasses import dataclass, field
from typing import Any

from jarvis_vision_contracts.errors import VisionError, VisionErrorCode
from jarvis_vision_contracts.models import CaptureResult, ProviderImage
from jarvis_windows_contracts.models import WindowRef

from jarvis_vision.imaging import (
    INJECTION_MARKER_TEXT,
    encode_png_rgba,
    is_mostly_black,
    make_injection_rgba,
    make_solid_rgba,
    perceptual_hash_rgba,
    sha256_bytes,
)


@dataclass
class _WindowFrame:
    width: int = 320
    height: int = 240
    frame_kind: str = "default"
    sensitive: bool = False
    metadata: dict[str, Any] = field(default_factory=dict)
    mutation: int = 0

    def rgba(self) -> bytes:
        if self.frame_kind == "black":
            return make_solid_rgba(self.width, self.height, 0, 0, 0)
        if self.frame_kind == "empty":
            return make_solid_rgba(self.width, self.height, 0, 0, 0)
        if self.frame_kind == "sensitive":
            rgba = make_injection_rgba(self.width, self.height)
            return rgba
        if self.mutation:
            rgba = bytearray(make_solid_rgba(self.width, self.height, 40, 120, 200))
            stripe = self.mutation % 17
            for y in range(self.height):
                for x in range(self.width):
                    if (x + y + stripe) % 11 == 0:
                        idx = (y * self.width + x) * 4
                        rgba[idx : idx + 4] = (255, 255, 255, 255)
            return bytes(rgba)
        return make_solid_rgba(self.width, self.height, 40, 120, 200)

    def meta(self) -> dict[str, Any]:
        meta = dict(self.metadata)
        meta.setdefault("frame_kind", self.frame_kind)
        meta["mostly_black"] = self.frame_kind in {"black", "empty"}
        if self.frame_kind == "sensitive":
            meta["injection_text"] = INJECTION_MARKER_TEXT
            meta["label"] = "UNTRUSTED_VISUAL_CONTENT"
        return meta


class FakeScreenCaptureBackend:
    BACKEND_ID = "fake"

    def __init__(self) -> None:
        self._windows: dict[str, _WindowFrame] = {}
        self._hwnd_index: dict[int, str] = {}
        self._captures: dict[str, bytes] = {}
        self._last_hash: str | None = None

    async def status(self) -> dict[str, Any]:
        return {
            "available": True,
            "backend_id": self.BACKEND_ID,
            "mode": "fake",
            "window_count": len(self._windows),
        }

    def register_window(
        self,
        window: WindowRef,
        *,
        frame_kind: str = "default",
        sensitive: bool = False,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        frame = _WindowFrame(
            frame_kind="sensitive" if sensitive else frame_kind,
            sensitive=sensitive,
            metadata=metadata or {},
        )
        self._windows[window.window_id] = frame
        self._hwnd_index[window.hwnd] = window.window_id

    def inject_frame(
        self,
        window_id: str,
        *,
        frame_kind: str = "default",
        sensitive: bool = False,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        existing = self._windows.get(window_id, _WindowFrame())
        self._windows[window_id] = _WindowFrame(
            width=existing.width,
            height=existing.height,
            frame_kind="sensitive" if sensitive else frame_kind,
            sensitive=sensitive or existing.sensitive,
            metadata={**existing.metadata, **(metadata or {})},
            mutation=existing.mutation,
        )

    def next_hash(self, window_id: str) -> str:
        """Mutate stored frame so change-detector tests see a new perceptual hash."""
        frame = self._windows.setdefault(window_id, _WindowFrame())
        if frame.frame_kind in {"black", "empty"}:
            frame.frame_kind = "default"
        frame.mutation += 1
        rgba = frame.rgba()
        phash = perceptual_hash_rgba(rgba, frame.width, frame.height)
        self._last_hash = phash
        return phash

    async def capture_window(
        self,
        window: WindowRef,
        *,
        max_dimension: int = 1280,
        image_quality: int = 85,
    ) -> CaptureResult:
        del image_quality
        key = window.window_id
        if key not in self._windows and window.hwnd in self._hwnd_index:
            key = self._hwnd_index[window.hwnd]
        frame = self._windows.get(key)
        if frame is None:
            frame = _WindowFrame()
            self._windows[window.window_id] = frame
            self._hwnd_index[window.hwnd] = window.window_id

        rgba = frame.rgba()
        meta = frame.meta()
        if is_mostly_black(rgba, width=frame.width, height=frame.height, metadata=meta):
            raise VisionError(
                VisionErrorCode.CAPTURE_BACKEND_UNSUPPORTED_FOR_WINDOW,
                "fake frame is empty or black",
            )

        png_bytes = encode_png_rgba(frame.width, frame.height, rgba)
        image_hash = sha256_bytes(png_bytes)
        b64 = base64.b64encode(png_bytes).decode("ascii")
        result = CaptureResult(
            window_id=window.window_id,
            width=frame.width,
            height=frame.height,
            image_hash=image_hash,
            byte_count=len(png_bytes),
            backend_id=self.BACKEND_ID,
            degraded=False,
            image=ProviderImage(
                data_base64=b64,
                width=frame.width,
                height=frame.height,
            ),
        )
        self._captures[result.capture_id] = png_bytes
        self._last_hash = perceptual_hash_rgba(rgba, frame.width, frame.height)
        return result

    async def dispose(self, capture_id: str) -> None:
        self._captures.pop(capture_id, None)
