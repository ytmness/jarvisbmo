from __future__ import annotations

from pathlib import Path

from jarvis_windows.fakes import FakeWindowsAutomationBackend
from jarvis_windows.manifests import ManifestStore
from jarvis_windows.registry import ExecutableRegistry


def build_windows_stack(root: Path, *, mode: str = "fake"):
    registry = ExecutableRegistry.load(root)
    manifests = ManifestStore.load(root)
    if mode == "real":
        from jarvis_windows.backend.real import RealWindowsAutomationBackend

        backend = RealWindowsAutomationBackend(registry.resolve_by_process)
    else:
        backend = FakeWindowsAutomationBackend(apps=dict(registry._by_id))
    return registry, manifests, backend


__all__ = [
    "ExecutableRegistry",
    "ManifestStore",
    "FakeWindowsAutomationBackend",
    "build_windows_stack",
]
