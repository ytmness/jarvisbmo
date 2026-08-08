from __future__ import annotations

from jarvis_vision_contracts.errors import VisionErrorCode
from jarvis_windows_contracts.models import UIElementRef, WindowRef, utc_now
from jarvis_core.vision.policy import ScreenCapturePolicy, SensitiveCaptureRules


def _window(
    *,
    process_name: str = "notepad.exe",
    title: str = "Untitled",
    integrity_level: str | None = None,
) -> WindowRef:
    return WindowRef(
        hwnd=100,
        pid=200,
        process_name=process_name,
        executable_id="notepad",
        title_sanitized=title,
        title_hash="abc",
        class_name="Notepad",
        integrity_level=integrity_level,
        visible=True,
        resolved_at=utc_now(),
    )


def test_sensitive_window_denies_capture() -> None:
    policy = ScreenCapturePolicy()
    decision = policy.evaluate(_window(process_name="LogonUI.exe"))
    assert decision.allow_capture is False
    assert decision.allow_ai_release is False
    assert decision.denial_code == VisionErrorCode.SENSITIVE_WINDOW_DENIED.value


def test_elevated_target_denies_capture_for_low_integrity_jarvis() -> None:
    policy = ScreenCapturePolicy(jarvis_integrity="medium")
    decision = policy.evaluate(_window(integrity_level="high"))
    assert decision.allow_capture is False
    assert decision.denial_code == VisionErrorCode.ELEVATED_TARGET_DENIED.value


def test_allow_capture_without_ai_release_on_sensitive_uia() -> None:
    policy = ScreenCapturePolicy(
        rules=SensitiveCaptureRules(title_keywords=[]),
    )
    window = _window(title="Editor")
    elements = [
        UIElementRef(
            window_ref=window.window_id,
            automation_id="PasswordBox",
            control_type="Edit",
            name="Password",
            sensitive=True,
        )
    ]
    local = policy.evaluate(window, release_to_ai=False, elements=elements)
    assert local.allow_capture is True
    assert local.allow_ai_release is True

    ai = policy.evaluate(window, release_to_ai=True, elements=elements)
    assert ai.allow_capture is True
    assert ai.allow_ai_release is False
    assert ai.denial_code == VisionErrorCode.SENSITIVE_WINDOW_DENIED.value


def test_password_manager_process_denied() -> None:
    policy = ScreenCapturePolicy()
    decision = policy.evaluate(_window(process_name="1Password.exe"))
    assert decision.allow_capture is False
    assert decision.sensitive is True
