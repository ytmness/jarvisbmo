"""Windows control plane orchestration for Phase 4+12."""

from jarvis_core.windows_control.action_planner import WindowsActionPlanner
from jarvis_core.windows_control.element_resolver import UIElementResolver
from jarvis_core.windows_control.reference_context import DesktopReferenceContext
from jarvis_core.windows_control.service import WindowsControlService
from jarvis_core.windows_control.tools import build_windows_registry, merge_registries

__all__ = [
    "DesktopReferenceContext",
    "UIElementResolver",
    "WindowsActionPlanner",
    "WindowsControlService",
    "build_windows_registry",
    "merge_registries",
]
