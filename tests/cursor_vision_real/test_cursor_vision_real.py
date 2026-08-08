"""Real Cursor multimodal vision tests — opt-in after credential rotation."""

from __future__ import annotations

import os

import pytest

from jarvis_contracts.config import Environment, JarvisRuntimeConfig
from jarvis_core.app import AppContext

pytestmark = pytest.mark.cursor_vision_real


def _allowed() -> bool:
    return bool(os.environ.get("CURSOR_API_KEY", "").strip()) and (
        os.environ.get("JARVIS_ALLOW_CURSOR_VISION_REAL") == "1"
    )


def test_cursor_vision_real_deferred() -> None:
    if not _allowed():
        pytest.skip(
            "cursor_vision_real deferred until Cursor credential rotation; "
            "set CURSOR_API_KEY and JARVIS_ALLOW_CURSOR_VISION_REAL=1 after rotation"
        )
    AppContext.create(config=JarvisRuntimeConfig(environment=Environment.TEST))
    pytest.skip("cursor_vision_real harness reserved; enable body after key rotation")
