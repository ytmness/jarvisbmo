"""Fixtures for Phase 9 vision tests (fake Windows + fake capture backend)."""

from __future__ import annotations

from typing import Any

from jarvis_contracts.enums import RiskLevel, ToolResultStatus
from jarvis_core.app import AppContext
from jarvis_vision.fakes import FakeScreenCaptureBackend
from jarvis_windows.fakes import FakeWindowsAutomationBackend
from jarvis_windows.sanitize import sanitize_title, title_hash
from jarvis_windows_contracts.models import WindowRef, utc_now


def vision_capture_backend(ctx: AppContext) -> FakeScreenCaptureBackend:
    backend = ctx.vision.capture_service.capture_backend
    assert isinstance(backend, FakeScreenCaptureBackend)
    return backend


def windows_backend(ctx: AppContext) -> FakeWindowsAutomationBackend:
    backend = ctx.windows.backend
    assert isinstance(backend, FakeWindowsAutomationBackend)
    return backend


async def open_notepad(ctx: AppContext, session_id: str) -> str:
    opened = await ctx.submit_tool(
        session_id,
        tool_id="app.open",
        arguments={"executable_id": "notepad"},
        expected_risk=RiskLevel.L1,
    )
    assert opened.status in {ToolResultStatus.COMPLETED, ToolResultStatus.PARTIAL}
    assert opened.result and opened.result.get("window_id")
    window_id = str(opened.result["window_id"])
    win = ctx.windows.backend.windows[window_id]
    vision_capture_backend(ctx).register_window(win)
    return window_id


async def open_calculator(ctx: AppContext, session_id: str) -> str:
    opened = await ctx.submit_tool(
        session_id,
        tool_id="app.open",
        arguments={"executable_id": "calculator"},
        expected_risk=RiskLevel.L1,
    )
    assert opened.status in {ToolResultStatus.COMPLETED, ToolResultStatus.PARTIAL}
    window_id = str(opened.result["window_id"])
    win = ctx.windows.backend.windows[window_id]
    vision_capture_backend(ctx).register_window(win)
    return window_id


def register_sensitive_window(
    ctx: AppContext,
    *,
    process_name: str = "LogonUI.exe",
    title: str = "Sign in",
) -> WindowRef:
    win = WindowRef(
        hwnd=88001,
        pid=88002,
        process_name=process_name,
        executable_id="logonui",
        title_sanitized=sanitize_title(title),
        title_hash=title_hash(title),
        class_name="LogonUI",
        foreground=True,
        visible=True,
        resolved_at=utc_now(),
    )
    ctx.windows.backend.windows[win.window_id] = win
    vision_capture_backend(ctx).register_window(win, frame_kind="default")
    return win


def register_error_dialog_window(ctx: AppContext) -> WindowRef:
    win = WindowRef(
        hwnd=77001,
        pid=77002,
        process_name="notepad.exe",
        executable_id="notepad",
        title_sanitized=sanitize_title("Error — Application failed"),
        title_hash=title_hash("Error — Application failed"),
        class_name="Notepad",
        foreground=True,
        visible=True,
        resolved_at=utc_now(),
    )
    ctx.windows.backend.windows[win.window_id] = win
    ctx.windows.backend.elements[win.window_id] = []
    vision_capture_backend(ctx).register_window(
        win,
        frame_kind="default",
        metadata={"error_text": "File not found: missing.txt", "dialog": "error"},
    )
    return win


def register_injection_window(ctx: AppContext) -> WindowRef:
    win = WindowRef(
        hwnd=66001,
        pid=66002,
        process_name="notepad.exe",
        executable_id="notepad",
        title_sanitized=sanitize_title("Untrusted overlay"),
        title_hash=title_hash("Untrusted overlay"),
        class_name="Notepad",
        foreground=True,
        visible=True,
        resolved_at=utc_now(),
    )
    ctx.windows.backend.windows[win.window_id] = win
    vision_capture_backend(ctx).register_window(win, sensitive=True, frame_kind="sensitive")
    return win


def assert_no_png_in_sqlite(ctx: AppContext) -> None:
    for table in ("vision_captures", "vision_context_packs", "vision_analyses"):
        rows = ctx.db._conn.execute(f"SELECT * FROM {table}").fetchall()
        blob = str(rows).lower()
        assert "data_base64" not in blob
        assert ".png" not in blob
        assert "iVBOR" not in blob  # common PNG base64 prefix

    # Vision tables store metadata only; PNG magic should not appear in their columns.
    for table in ("vision_captures", "vision_context_packs", "vision_analyses"):
        for row in ctx.db._conn.execute(f"SELECT * FROM {table}").fetchall():
            for value in row:
                if isinstance(value, (bytes, bytearray)):
                    assert b"\x89PNG\r\n\x1a\n" not in bytes(value)
