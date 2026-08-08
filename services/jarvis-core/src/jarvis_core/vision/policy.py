from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from jarvis_vision_contracts.errors import VisionErrorCode
from jarvis_vision_contracts.models import ScreenCapturePolicyDecision
from jarvis_windows.sanitize import is_sensitive_control
from jarvis_windows_contracts.models import UIElementRef, WindowRef

_ELEVATED_INTEGRITY = frozenset({"high", "system", "high_integrity", "high mandatory label"})
_JARVIS_LOW_INTEGRITY = frozenset({"low", "medium", "medium_integrity", "low_integrity"})


@dataclass
class SensitiveCaptureRules:
    process_names: list[str] = field(
        default_factory=lambda: [
            "LogonUI.exe",
            "consent.exe",
            "CredentialDialogXamlHost.exe",
            "CredentialUIBroker.exe",
        ]
    )
    password_manager_tokens: list[str] = field(
        default_factory=lambda: [
            "1password",
            "lastpass",
            "bitwarden",
            "keepass",
            "dashlane",
            "nordpass",
        ]
    )
    title_keywords: list[str] = field(
        default_factory=lambda: ["password", "credential", "login", "sign in"]
    )

    @classmethod
    def load(cls, path: Path | str | None = None) -> SensitiveCaptureRules:
        if path is None:
            return cls()
        p = Path(path)
        if not p.is_file():
            return cls()
        raw = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
        if not isinstance(raw, dict):
            return cls()
        return cls(
            process_names=[str(x) for x in (raw.get("process_names") or cls().process_names)],
            password_manager_tokens=[
                str(x).lower()
                for x in (raw.get("password_manager_tokens") or cls().password_manager_tokens)
            ],
            title_keywords=[
                str(x).lower() for x in (raw.get("title_keywords") or cls().title_keywords)
            ],
        )


class ScreenCapturePolicy:
    """Separates local capture permission from AI image release."""

    def __init__(
        self,
        *,
        rules: SensitiveCaptureRules | None = None,
        max_resolution: int = 1280,
        max_frequency_hz: float = 0.5,
        jarvis_integrity: str = "medium",
    ) -> None:
        self.rules = rules or SensitiveCaptureRules()
        self.max_resolution = max_resolution
        self.max_frequency_hz = max_frequency_hz
        self.jarvis_integrity = (jarvis_integrity or "medium").lower()

    def evaluate(
        self,
        window: WindowRef,
        *,
        release_to_ai: bool = False,
        elements: list[UIElementRef] | None = None,
    ) -> ScreenCapturePolicyDecision:
        sensitive, reason = self._classify_window(window)
        elevated = self._is_elevated_target(window)

        if sensitive:
            return ScreenCapturePolicyDecision(
                allow_capture=False,
                allow_ai_release=False,
                capture_scope="window",
                max_resolution=self.max_resolution,
                max_frequency_hz=self.max_frequency_hz,
                sensitive=True,
                reason=reason,
                denial_code=VisionErrorCode.SENSITIVE_WINDOW_DENIED.value,
            )

        if elevated and self.jarvis_integrity in _JARVIS_LOW_INTEGRITY:
            return ScreenCapturePolicyDecision(
                allow_capture=False,
                allow_ai_release=False,
                capture_scope="window",
                max_resolution=self.max_resolution,
                max_frequency_hz=self.max_frequency_hz,
                sensitive=False,
                reason="elevated target exceeds Jarvis integrity",
                denial_code=VisionErrorCode.ELEVATED_TARGET_DENIED.value,
            )

        allow_ai = True
        ai_reason = ""
        ai_code: str | None = None
        if release_to_ai:
            if self._has_sensitive_elements(elements or []):
                allow_ai = False
                ai_reason = "sensitive UIA element present"
                ai_code = VisionErrorCode.SENSITIVE_WINDOW_DENIED.value
            elif elevated:
                allow_ai = False
                ai_reason = "elevated target cannot release to AI"
                ai_code = VisionErrorCode.ELEVATED_TARGET_DENIED.value

        return ScreenCapturePolicyDecision(
            allow_capture=True,
            allow_ai_release=allow_ai,
            capture_scope="window",
            max_resolution=self.max_resolution,
            max_frequency_hz=self.max_frequency_hz,
            sensitive=False,
            reason=ai_reason if release_to_ai and not allow_ai else "",
            denial_code=ai_code,
        )

    def _classify_window(self, window: WindowRef) -> tuple[bool, str]:
        proc = (window.process_name or "").lower()
        for name in self.rules.process_names:
            if proc == name.lower():
                return True, f"denied process: {name}"
        for token in self.rules.password_manager_tokens:
            if token in proc:
                return True, f"password manager process: {token}"
        title = (window.title_sanitized or "").lower()
        for kw in self.rules.title_keywords:
            if kw in title:
                return True, f"sensitive title keyword: {kw}"
        return False, ""

    @staticmethod
    def _is_elevated_target(window: WindowRef) -> bool:
        level = (window.integrity_level or "").lower()
        return level in _ELEVATED_INTEGRITY

    @staticmethod
    def _has_sensitive_elements(elements: list[UIElementRef]) -> bool:
        for el in elements:
            if el.sensitive:
                return True
            if is_sensitive_control(
                is_password=False,
                name=el.name,
                control_type=el.control_type,
                automation_id=el.automation_id,
            ):
                return True
        return False


class FakeScreenCapturePolicy(ScreenCapturePolicy):
    """Test-only policy that may permit fixture windows."""

    def __init__(
        self,
        *,
        allow_sensitive: bool = False,
        allow_elevated: bool = False,
        rules: SensitiveCaptureRules | None = None,
        max_resolution: int = 1280,
        max_frequency_hz: float = 0.5,
        jarvis_integrity: str = "medium",
    ) -> None:
        super().__init__(
            rules=rules,
            max_resolution=max_resolution,
            max_frequency_hz=max_frequency_hz,
            jarvis_integrity=jarvis_integrity,
        )
        self.allow_sensitive = allow_sensitive
        self.allow_elevated = allow_elevated

    def evaluate(
        self,
        window: WindowRef,
        *,
        release_to_ai: bool = False,
        elements: list[UIElementRef] | None = None,
    ) -> ScreenCapturePolicyDecision:
        if self.allow_sensitive and self.allow_elevated:
            return ScreenCapturePolicyDecision(
                allow_capture=True,
                allow_ai_release=True,
                capture_scope="window",
                max_resolution=self.max_resolution,
                max_frequency_hz=self.max_frequency_hz,
            )
        base = super().evaluate(window, release_to_ai=release_to_ai, elements=elements)
        if not base.allow_capture and self.allow_sensitive:
            base = base.model_copy(
                update={
                    "allow_capture": True,
                    "sensitive": False,
                    "reason": "",
                    "denial_code": None,
                }
            )
        if not base.allow_capture and self.allow_elevated and self._is_elevated_target(window):
            base = base.model_copy(
                update={
                    "allow_capture": True,
                    "sensitive": False,
                    "reason": "",
                    "denial_code": None,
                }
            )
        if release_to_ai and not base.allow_ai_release and self.allow_sensitive:
            if not self._has_sensitive_elements(elements or []):
                base = base.model_copy(
                    update={"allow_ai_release": True, "reason": "", "denial_code": None}
                )
        return base


def default_policy(repo_root: Path | str | None = None) -> ScreenCapturePolicy:
    root = Path(repo_root) if repo_root else None
    rules_path = root / "config" / "vision" / "sensitive.yaml" if root else None
    capture_path = root / "config" / "vision" / "capture.yaml" if root else None
    rules = SensitiveCaptureRules.load(rules_path)
    max_res = 1280
    max_hz = 0.5
    if capture_path and capture_path.is_file():
        raw = yaml.safe_load(capture_path.read_text(encoding="utf-8")) or {}
        if isinstance(raw, dict):
            max_res = int(raw.get("max_image_dimension", max_res))
            max_hz = float(raw.get("max_frequency_hz", max_hz))
    return ScreenCapturePolicy(rules=rules, max_resolution=max_res, max_frequency_hz=max_hz)
