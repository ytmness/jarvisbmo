"""Windows Graphics Capture backend smoke — opt-in with marker wgc_real."""

from __future__ import annotations

import pytest

from jarvis_vision import build_vision_stack
from jarvis_vision_contracts.errors import VisionError

pytestmark = pytest.mark.wgc_real


def test_wgc_backend_id_when_available() -> None:
    try:
        resolver = build_vision_stack(mode="wgc")
    except VisionError:
        pytest.skip("WGC backend unavailable on this host")
    backend = resolver.backend
    status = __import__("asyncio").run(backend.status())
    if not status.get("available"):
        pytest.skip("WGC backend reported unavailable")
    assert status.get("backend_id") == "windows_graphics_capture"
