"""conversation_cursor_real — deferred until credential rotation."""

from __future__ import annotations

import os

import pytest

pytestmark = pytest.mark.conversation_cursor_real


def test_conversation_cursor_real_deferred() -> None:
    if os.environ.get("JARVIS_ALLOW_CURSOR_REAL") != "1":
        pytest.skip(
            "conversation_cursor_real deferred until Cursor credential rotation; "
            "set JARVIS_ALLOW_CURSOR_REAL=1 after rotating the key."
        )
    pytest.skip("conversation_cursor_real harness reserved; enable body after key rotation")
