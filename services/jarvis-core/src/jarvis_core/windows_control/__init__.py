"""Windows control plane orchestration for Phase 4."""

from jarvis_core.windows_control.service import WindowsControlService
from jarvis_core.windows_control.tools import build_windows_registry, merge_registries

__all__ = ["WindowsControlService", "build_windows_registry", "merge_registries"]
