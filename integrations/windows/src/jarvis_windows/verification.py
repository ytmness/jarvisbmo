"""Action verification — open/focus/volume plus F12 UI mutation read-back."""

from __future__ import annotations

from typing import Any

from jarvis_windows_contracts.errors import WindowsErrorCode
from jarvis_windows_contracts.models import (
    ActionResultSemantics,
    UIElementRef,
    VerificationStatus,
    VolumeState,
    WindowRef,
    map_verification_to_semantics,
)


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

    @staticmethod
    def verify_invoke(
        *,
        executed: bool,
        postconditions: list[str] | None = None,
        postcondition_ok: bool | None = None,
    ) -> tuple[VerificationStatus, ActionResultSemantics]:
        if not executed:
            return VerificationStatus.FAILED, ActionResultSemantics.ACTION_FAILED
        if postconditions:
            if postcondition_ok is True:
                return VerificationStatus.VERIFIED, ActionResultSemantics.ACTION_VERIFIED
            if postcondition_ok is False:
                return VerificationStatus.FAILED, ActionResultSemantics.ACTION_FAILED
            # Postconditions declared but not observable → executed unverified
            return VerificationStatus.UNVERIFIED, ActionResultSemantics.ACTION_EXECUTED_UNVERIFIED
        return VerificationStatus.VERIFIED, ActionResultSemantics.ACTION_VERIFIED

    @staticmethod
    def verify_set_value(
        *,
        executed: bool,
        expected: str,
        actual: str | None,
        can_read_back: bool,
    ) -> tuple[VerificationStatus, ActionResultSemantics]:
        if not executed:
            return VerificationStatus.FAILED, ActionResultSemantics.ACTION_FAILED
        if can_read_back and actual is not None:
            if actual == expected:
                return VerificationStatus.VERIFIED, ActionResultSemantics.ACTION_VERIFIED
            return VerificationStatus.FAILED, ActionResultSemantics.ACTION_FAILED
        return VerificationStatus.UNVERIFIED, ActionResultSemantics.ACTION_EXECUTED_UNVERIFIED

    @staticmethod
    def verify_select(*, executed: bool, selected: bool | None) -> tuple[VerificationStatus, ActionResultSemantics]:
        if not executed:
            return VerificationStatus.FAILED, ActionResultSemantics.ACTION_FAILED
        if selected is True:
            return VerificationStatus.VERIFIED, ActionResultSemantics.ACTION_VERIFIED
        if selected is False:
            return VerificationStatus.FAILED, ActionResultSemantics.ACTION_FAILED
        return VerificationStatus.UNVERIFIED, ActionResultSemantics.ACTION_EXECUTED_UNVERIFIED

    @staticmethod
    def verify_toggle(
        *,
        executed: bool,
        toggle_state: str | None,
    ) -> tuple[VerificationStatus, ActionResultSemantics]:
        if not executed:
            return VerificationStatus.FAILED, ActionResultSemantics.ACTION_FAILED
        if toggle_state in {"on", "off", "indeterminate"}:
            return VerificationStatus.VERIFIED, ActionResultSemantics.ACTION_VERIFIED
        return VerificationStatus.UNVERIFIED, ActionResultSemantics.ACTION_EXECUTED_UNVERIFIED

    @staticmethod
    def to_semantics(status: VerificationStatus) -> ActionResultSemantics:
        return map_verification_to_semantics(status)
