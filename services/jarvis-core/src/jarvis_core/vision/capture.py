from __future__ import annotations

import base64
import secrets
import shutil
import time
from pathlib import Path
from typing import Any

from jarvis_vision_contracts.errors import VisionError, VisionErrorCode
from jarvis_vision_contracts.models import (
    CaptureResult,
    CaptureTarget,
    PerceptionRequest,
    ScreenCaptureBackend,
)
from jarvis_windows_contracts.errors import WindowsErrorCode
from jarvis_windows_contracts.models import WindowRef
from jarvis_windows_contracts.ports import WindowsAutomationBackend

from jarvis_core.vision.budget import VisualBudgetTracker
from jarvis_core.vision.change_detector import VisualChangeDetector, compute_exact_hash
from jarvis_core.vision.policy import ScreenCapturePolicy


class ScreenCaptureService:
    """Memory-first capture orchestration with TOCTOU revalidation."""

    def __init__(
        self,
        *,
        windows_backend: WindowsAutomationBackend,
        capture_backend: ScreenCaptureBackend,
        policy: ScreenCapturePolicy,
        budgets: VisualBudgetTracker,
        change_detector: VisualChangeDetector | None = None,
        repo_root: Path | str | None = None,
        tmp_root: str | None = None,
    ) -> None:
        self.windows_backend = windows_backend
        self.capture_backend = capture_backend
        self.policy = policy
        self.budgets = budgets
        self.change_detector = change_detector or VisualChangeDetector()
        self.repo_root = Path(repo_root) if repo_root else Path.cwd()
        self.tmp_root = Path(tmp_root or budgets.budgets.tmp_root)
        if not self.tmp_root.is_absolute():
            self.tmp_root = self.repo_root / self.tmp_root
        self._windows: dict[str, WindowRef] = {}
        self.cleanup_stale_tmp()

    def cleanup_stale_tmp(self, *, max_age_hours: float = 24.0) -> int:
        removed = 0
        if not self.tmp_root.is_dir():
            return removed
        cutoff = time.time() - max_age_hours * 3600.0
        for child in self.tmp_root.iterdir():
            try:
                if child.is_dir() and child.stat().st_mtime < cutoff:
                    shutil.rmtree(child, ignore_errors=True)
                    removed += 1
            except OSError:
                continue
        return removed

    def remember_window(self, window: WindowRef) -> None:
        self._windows[window.window_id] = window

    async def resolve_window(self, target: CaptureTarget) -> WindowRef:
        if target.window_id:
            cached = self._windows.get(target.window_id)
            if cached is not None:
                return cached
            windows = await self.windows_backend.list_windows(include_minimized=True)
            for w in windows:
                self._windows[w.window_id] = w
                if w.window_id == target.window_id:
                    return w
            raise VisionError(VisionErrorCode.INVALID_ARGUMENT, "window_id not found")

        if target.hwnd is not None:
            windows = await self.windows_backend.list_windows(include_minimized=True)
            for w in windows:
                self._windows[w.window_id] = w
                if w.hwnd == target.hwnd:
                    return w
            raise VisionError(VisionErrorCode.INVALID_ARGUMENT, "hwnd not found")

        if target.process_name:
            wanted = target.process_name.lower().removesuffix(".exe")
            windows = await self.windows_backend.list_windows(include_minimized=True)
            matches: list[WindowRef] = []
            for w in windows:
                self._windows[w.window_id] = w
                proc = (w.process_name or "").lower().removesuffix(".exe")
                title = (w.title_sanitized or "").lower()
                if wanted == proc or wanted in proc or wanted in title:
                    matches.append(w)
            if not matches:
                raise VisionError(
                    VisionErrorCode.INVALID_ARGUMENT,
                    f"no window for process_name={target.process_name}",
                )
            matches.sort(
                key=lambda w: (
                    0 if (w.class_name or "") == "ApplicationFrameWindow" else 1,
                    0 if w.foreground else 1,
                    0 if w.visible and not w.minimized else 1,
                )
            )
            return matches[0]

        active = await self.windows_backend.get_active_window()
        if active is None:
            raise VisionError(VisionErrorCode.INVALID_ARGUMENT, "no active window")
        self._windows[active.window_id] = active
        return active

    async def capture(
        self,
        request: PerceptionRequest,
        *,
        detect_change: bool = False,
        release_to_ai: bool = False,
    ) -> CaptureResult:
        self.budgets.check_request(request.session_id)
        window = await self.resolve_window(request.target)

        decision = self.policy.evaluate(window, release_to_ai=release_to_ai)
        if not decision.allow_capture:
            raise VisionError(
                decision.denial_code or VisionErrorCode.VISION_CAPTURE_DENIED,
                decision.reason or "capture denied",
            )

        self.budgets.check_image_size(0, max_dimension=request.max_image_dimension)

        try:
            window = await self.windows_backend.revalidate_window(window)
        except Exception as exc:
            code = getattr(exc, "code", None)
            if code == WindowsErrorCode.WINDOW_CHANGED:
                raise VisionError(
                    VisionErrorCode.CAPTURE_TARGET_CHANGED,
                    "capture target changed before capture",
                ) from exc
            if code == WindowsErrorCode.WINDOW_NOT_FOUND:
                raise VisionError(
                    VisionErrorCode.CAPTURE_TARGET_CHANGED,
                    "capture target no longer present",
                ) from exc
            raise

        self._windows[window.window_id] = window
        self.budgets.check_capture(request.session_id)

        started = time.perf_counter()
        result = await self.capture_backend.capture_window(
            window,
            max_dimension=min(request.max_image_dimension, decision.max_resolution),
            image_quality=request.image_quality,
        )
        latency_ms = (time.perf_counter() - started) * 1000.0

        if result.byte_count <= 0 and (result.image is None or not result.image.data_base64):
            raise VisionError(VisionErrorCode.INTERNAL_ERROR, "empty capture")

        image_b64 = result.image.data_base64 if result.image else ""
        raw = base64.b64decode(image_b64, validate=False) if image_b64 else b""
        if raw:
            self.budgets.check_image_size(len(raw))
            result = result.model_copy(
                update={
                    "byte_count": len(raw),
                    "image_hash": compute_exact_hash(raw),
                    "request_id": request.request_id,
                    "window_id": window.window_id,
                    "application_id": window.executable_id,
                    "latency_ms": latency_ms,
                }
            )

        if detect_change and raw:
            fp = self.change_detector.fingerprint(raw)
            key = f"{request.session_id}:{window.window_id}"
            if not self.change_detector.has_meaningful_change(key, fp, require_change=True):
                await self._dispose_capture(result)
                raise VisionError(
                    VisionErrorCode.NO_MEANINGFUL_VISUAL_CHANGE,
                    "no meaningful visual change since last capture",
                )

        return result

    async def dispose(self, capture: CaptureResult) -> None:
        await self._dispose_capture(capture)

    async def _dispose_capture(self, capture: CaptureResult) -> None:
        try:
            await self.capture_backend.dispose(capture.capture_id)
        except Exception:
            pass
        capture.image = None

    def session_tmp_dir(self, session_id: str) -> Path:
        path = self.tmp_root / session_id
        path.mkdir(parents=True, exist_ok=True)
        return path

    def write_ephemeral_tmp(self, session_id: str, data: bytes) -> Path:
        """Write transient bytes and return path; caller must delete immediately."""
        directory = self.session_tmp_dir(session_id)
        name = secrets.token_hex(8) + ".bin"
        target = directory / name
        target.write_bytes(data)
        return target

    @staticmethod
    def delete_immediately(path: Path) -> None:
        try:
            path.unlink(missing_ok=True)
        except OSError:
            pass

    async def backend_status(self) -> dict[str, Any]:
        return await self.capture_backend.status()
