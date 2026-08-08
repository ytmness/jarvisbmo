"""Real model vision capability probe — 4-digit challenge outline."""

from __future__ import annotations

import os
import random

import pytest

from jarvis_vision.imaging import encode_png_rgba, make_solid_rgba

pytestmark = pytest.mark.cursor_vision_capability_real


def _allowed() -> bool:
    return bool(os.environ.get("CURSOR_API_KEY", "").strip()) and (
        os.environ.get("JARVIS_ALLOW_CURSOR_VISION_REAL") == "1"
    )


def _render_challenge_png(code: str, *, width: int = 160, height: int = 80) -> bytes:
    """Render a simple RGBA challenge tile; real probe sends PNG to Cursor SDK."""
    buf = bytearray(make_solid_rgba(width, height, 24, 24, 24))
    for idx, digit in enumerate(code[:4]):
        shade = 40 + int(digit) * 20
        x0 = 8 + idx * 36
        for y in range(8, height - 8):
            for x in range(x0, min(x0 + 28, width)):
                i = (y * width + x) * 4
                buf[i : i + 4] = (shade, shade, 255, 255)
    return encode_png_rgba(width, height, bytes(buf))


def test_capability_probe_outline_generates_four_digit_challenge() -> None:
    code = "".join(str(random.randint(0, 9)) for _ in range(4))
    png = _render_challenge_png(code)
    assert png.startswith(b"\x89PNG")
    assert len(png) > 256


def test_cursor_vision_capability_real_deferred() -> None:
    if not _allowed():
        pytest.skip(
            "cursor_vision_capability_real deferred until credential rotation; "
            "set CURSOR_API_KEY and JARVIS_ALLOW_CURSOR_VISION_REAL=1"
        )
    code = "1234"
    png = _render_challenge_png(code)
    assert png
    pytest.skip("capability probe body reserved until Cursor vision key is rotated")
