"""UIA-first content answers for vision.inspect (no screenshot AI)."""

from __future__ import annotations

from jarvis_core.ai.intent_router import IntentCategory, IntentRouter
from jarvis_core.vision.uia_context import UIAContextBuilder
from jarvis_windows_contracts.models import UIElementRef, WindowRef


def test_intent_router_vision_cursor_files_fast_path() -> None:
    r = IntentRouter()
    d = r.route(
        "en la ventana de cursor cuantos archivos cambiados hay y cuales son"
    )
    assert d.intent == IntentCategory.VISION
    assert d.route == "fast_path"
    assert d.tool_id == "vision.inspect"
    assert d.needs_ai is False
    assert d.arguments.get("release_to_ai") is False
    assert d.arguments.get("process_name") == "Cursor.exe"
    assert "purpose" in d.arguments


def test_intent_router_vision_read_window_half() -> None:
    r = IntentRouter()
    d = r.route("qué me está diciendo mi ventana de cursor")
    assert d.tool_id == "vision.inspect"
    assert d.arguments.get("process_name") == "Cursor.exe"


def _el(name: str, control_type: str = "Text") -> UIElementRef:
    return UIElementRef(
        window_ref="win_cursor",
        name=name,
        control_type=control_type,
        automation_id="",
        class_name="",
        is_enabled=True,
        is_offscreen=False,
        sensitive=False,
    )


def test_content_answer_files_changed_and_names() -> None:
    window = WindowRef(
        window_id="win_cursor",
        hwnd=1,
        pid=100,
        process_name="Cursor.exe",
        title_sanitized="Jarvis - Cursor",
        visible=True,
        minimized=False,
    )
    nodes = [
        _el("13 files changed"),
        _el("services/jarvis-core/src/jarvis_core/app.py", "TreeItem"),
        _el("services/jarvis-core/src/jarvis_core/ai/intent_router.py", "TreeItem"),
        _el("tests/unit/test_phase12_desktop_actions.py", "ListItem"),
        _el("services/audio-engine/src/jarvis_audio/pipeline/engine.py", "Text"),
    ]
    builder = UIAContextBuilder(windows_backend=None)  # type: ignore[arg-type]
    answer = builder._content_answer(window, nodes, purpose="qué archivos cambiados en cursor")
    assert answer is not None
    assert "13" in answer
    assert "app.py" in answer
    assert "intent_router.py" in answer
    assert "test_phase12_desktop_actions.py" in answer
    assert "engine.py" in answer


def test_intent_router_vision_youtube_thumbnail_pixels() -> None:
    r = IntentRouter()
    d = r.route("cómo se ve la miniatura del vídeo que estoy viendo en YouTube")
    assert d.tool_id == "vision.inspect"
    assert d.route == "fast_path"
    assert d.arguments.get("release_to_ai") is True
    assert "process_name" not in d.arguments or d.arguments.get("process_name") is None
