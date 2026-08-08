"""Real Cursor Developer Mode — deferred until credential rotation."""

from __future__ import annotations

import os

import pytest

pytestmark = pytest.mark.cursor_developer_real


def test_cursor_developer_real_deferred() -> None:
    if os.environ.get("JARVIS_ALLOW_CURSOR_DEVELOPER_REAL") != "1":
        pytest.skip(
            "cursor_developer_real deferred until Cursor credential rotation; "
            "set JARVIS_ALLOW_CURSOR_DEVELOPER_REAL=1 after rotation to enable"
        )
    if not os.environ.get("CURSOR_API_KEY", "").strip():
        pytest.skip("CURSOR_API_KEY not set")
    pytest.skip(
        "cursor_developer_real harness reserved; full Cursor SDK developer smoke "
        "is deferred until credential rotation completes"
    )
