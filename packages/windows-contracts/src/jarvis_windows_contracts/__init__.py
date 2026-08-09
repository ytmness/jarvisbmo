"""Windows automation contracts for Jarvis Phase 4."""

from jarvis_windows_contracts.errors import WindowsErrorCode
from jarvis_windows_contracts.models import (
    ActionReceipt,
    ActionResultSemantics,
    ApplicationAutomationManifest,
    DeclarativeUISelector,
    DesktopPlanLimits,
    ElementResolution,
    ElementResolutionState,
    ExecutableDescriptor,
    SelectorStabilityScore,
    UIElementRef,
    UISelector,
    VerificationStatus,
    VolumeState,
    WindowRef,
)
from jarvis_windows_contracts.ports import WindowsAutomationBackend

__all__ = [
    "ActionReceipt",
    "ActionResultSemantics",
    "ApplicationAutomationManifest",
    "DeclarativeUISelector",
    "DesktopPlanLimits",
    "ElementResolution",
    "ElementResolutionState",
    "ExecutableDescriptor",
    "SelectorStabilityScore",
    "UIElementRef",
    "UISelector",
    "VerificationStatus",
    "VolumeState",
    "WindowRef",
    "WindowsAutomationBackend",
    "WindowsErrorCode",
]
