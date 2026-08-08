"""Optional real-window vision smoke tests (Calculator / Notepad)."""

from __future__ import annotations

import asyncio
import subprocess
import time
from pathlib import Path

import ctypes

import pytest
import win32con
import win32gui

from jarvis_vision import build_vision_stack
from jarvis_vision.fakes import FakeScreenCaptureBackend
from jarvis_windows_contracts.models import WindowRef
from jarvis_vision_contracts.errors import VisionError

pytestmark = pytest.mark.vision_real

JARVIS_ROOT = Path(__file__).resolve().parents[2]
VISION_TMP = JARVIS_ROOT / "data" / "runtime" / "vision"


def _find_hwnd(title_substrs: tuple[str, ...]) -> int | None:
    found: list[int] = []

    def _enum(hwnd: int, _: object) -> bool:
        if win32gui.IsWindowVisible(hwnd):
            title = (win32gui.GetWindowText(hwnd) or "").lower()
            if any(s in title for s in title_substrs):
                found.append(hwnd)
        return True

    win32gui.EnumWindows(_enum, None)
    return found[0] if found else None


def _open_target() -> tuple[str, int]:
    # Prefer Notepad (reliable for PrintWindow and WGC)
    subprocess.Popen(["notepad.exe"], shell=False)
    for _ in range(50):
        time.sleep(0.1)
        hwnd = _find_hwnd(("untitled", "notepad", "bloc de notas", "sin título"))
        if hwnd:
            return "notepad", hwnd
    # Fallback Calculator
    for cmd in (["calc.exe"], ["calculator.exe"]):
        try:
            subprocess.Popen(cmd, shell=False)
            break
        except OSError:
            continue
    for _ in range(50):
        time.sleep(0.1)
        hwnd = _find_hwnd(("calculator", "calculadora"))
        if hwnd:
            return "calculator", hwnd
    raise RuntimeError("could not open notepad or calculator")


@pytest.mark.asyncio
async def test_real_capture_notepad_or_calculator() -> None:
    try:
        resolver = build_vision_stack(mode="auto")
    except VisionError as exc:
        pytest.skip(f"no real capture backend: {exc}")

    backend = resolver.backend
    if isinstance(backend, FakeScreenCaptureBackend):
        pytest.skip("no real capture backend available in this environment")

    app_name, hwnd = _open_target()
    try:
        pid = ctypes.c_ulong()
        ctypes.windll.user32.GetWindowThreadProcessId(
            ctypes.c_void_p(hwnd), ctypes.byref(pid)
        )
        window = WindowRef(
            hwnd=hwnd,
            pid=int(pid.value),
            process_name=f"{app_name}.exe",
            title_sanitized=app_name,
            class_name=win32gui.GetClassName(hwnd) or "",
        )
        result = await asyncio.wait_for(
            backend.capture_window(window, max_dimension=1280),
            timeout=15.0,
        )
        assert result.width > 0
        assert result.height > 0
        assert result.image_hash
        assert result.byte_count > 0
        assert result.image is not None
        assert result.backend_id in {"windows_graphics_capture", "win32_printwindow"}
        await backend.dispose(result.capture_id)
        assert result.capture_id not in getattr(backend, "_captures", {})

        if VISION_TMP.is_dir():
            png_paths = list(VISION_TMP.rglob("*.png"))
            persistent = [
                p
                for p in png_paths
                if "tmp" not in p.parts or p.parent.name == "test"
            ]
            # Allow empty; any leftover test artifacts under tmp/test only
            assert all("tmp" in p.parts for p in png_paths) or not png_paths
    finally:
        try:
            win32gui.PostMessage(hwnd, win32con.WM_CLOSE, 0, 0)
        except Exception:
            pass
