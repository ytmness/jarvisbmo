"""Opt-in Obsidian app tests — skip when not installed."""

from __future__ import annotations

import pytest

from jarvis_obsidian.ux.status import detect_obsidian_status

pytestmark = pytest.mark.obsidian_real


def test_obsidian_status_detection() -> None:
    status = detect_obsidian_status(None)
    if not status.get("installed"):
        pytest.skip("Obsidian not installed")
    assert status["installed"] is True
