from __future__ import annotations

import pytest

from jarvis_vision_contracts.errors import VisionError, VisionErrorCode
from jarvis_vision_contracts.models import CaptureTarget, PerceptionRequest
from jarvis_core.vision.change_detector import VisualChangeDetector, compute_exact_hash
from jarvis_core.vision.capture import ScreenCaptureService
from jarvis_core.vision.budget import VisualBudgetTracker, VisualBudgets
from jarvis_core.vision.policy import ScreenCapturePolicy
from jarvis_vision.fakes import FakeScreenCaptureBackend
from jarvis_windows.fakes import FakeWindowsAutomationBackend
from jarvis_windows_contracts.models import WindowRef, utc_now


def test_duplicate_fingerprint_not_meaningful_change() -> None:
    detector = VisualChangeDetector()
    payload = b"same-frame-bytes-for-test"
    fp = detector.fingerprint(payload)
    key = "ses_1:win_1"
    assert detector.has_meaningful_change(key, fp, require_change=False) is True
    assert detector.has_meaningful_change(key, fp, require_change=True) is False


@pytest.mark.asyncio
async def test_capture_service_raises_no_meaningful_visual_change() -> None:
    windows = FakeWindowsAutomationBackend()
    capture_backend = FakeScreenCaptureBackend()
    window = WindowRef(
        hwnd=501,
        pid=601,
        process_name="notepad.exe",
        executable_id="notepad",
        title_sanitized="Notes",
        title_hash="h1",
        class_name="Notepad",
        foreground=True,
        visible=True,
        resolved_at=utc_now(),
    )
    windows.windows[window.window_id] = window
    capture_backend.register_window(window)

    service = ScreenCaptureService(
        windows_backend=windows,
        capture_backend=capture_backend,
        policy=ScreenCapturePolicy(),
        budgets=VisualBudgetTracker(
            VisualBudgets(min_visual_request_interval_ms=0, max_visual_requests_per_session=10)
        ),
        change_detector=VisualChangeDetector(),
    )
    request = PerceptionRequest(
        session_id="ses_change",
        target=CaptureTarget(window_id=window.window_id),
        purpose="watch for updates",
    )

    first = await service.capture(request, detect_change=False)
    assert first.image_hash

    with pytest.raises(VisionError) as exc:
        await service.capture(request, detect_change=True)
    assert exc.value.code == VisionErrorCode.NO_MEANINGFUL_VISUAL_CHANGE

    capture_backend.next_hash(window.window_id)
    second = await service.capture(request, detect_change=True)
    assert second.image_hash != first.image_hash
