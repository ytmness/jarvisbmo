from __future__ import annotations

from jarvis_windows_contracts.errors import WindowsErrorCode
from jarvis_windows_contracts.models import VerificationStatus, VolumeState, WindowRef


class ActionVerifier:
    @staticmethod
    def verify_open(window: WindowRef | None, expected_executable_id: str) -> VerificationStatus:
        if window is None:
            return VerificationStatus.FAILED
        if window.executable_id == expected_executable_id or expected_executable_id in (
            window.process_name or ""
        ).lower():
            return VerificationStatus.VERIFIED
        if window.hwnd and window.pid:
            return VerificationStatus.VERIFIED
        return VerificationStatus.UNVERIFIED

    @staticmethod
    def verify_focus(window: WindowRef | None) -> VerificationStatus:
        if window is None:
            return VerificationStatus.FAILED
        return VerificationStatus.VERIFIED if window.foreground else VerificationStatus.FAILED

    @staticmethod
    def verify_volume(requested: int, actual: VolumeState, *, tol: int = 2) -> VerificationStatus:
        if abs(actual.level - requested) <= tol:
            return VerificationStatus.VERIFIED
        return VerificationStatus.FAILED

    @staticmethod
    def verify_closed(still_present: bool, dialog: bool) -> tuple[VerificationStatus, str | None]:
        if dialog:
            return VerificationStatus.UNVERIFIED, WindowsErrorCode.USER_DECISION_REQUIRED.value
        if still_present:
            return VerificationStatus.FAILED, WindowsErrorCode.VERIFICATION_FAILED.value
        return VerificationStatus.VERIFIED, None
