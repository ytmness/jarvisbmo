from __future__ import annotations

import ast
from pathlib import Path

from jarvis_contracts.config import Environment, JarvisRuntimeConfig
from jarvis_core.app import AppContext


def test_no_memory_star_tool_ids_registered(monkeypatch) -> None:
    monkeypatch.setenv("JARVIS_MEMORY_MODE", "fake")
    monkeypatch.setenv("JARVIS_WINDOWS_MODE", "fake")
    monkeypatch.setenv("JARVIS_AUDIO_MODE", "fake")
    ctx = AppContext.create(config=JarvisRuntimeConfig(environment=Environment.TEST))
    for tid in ctx.registry.list_ids():
        assert not tid.startswith("memory."), tid


def test_core_memory_package_does_not_import_win32_or_cursor_sdk() -> None:
    offenders = []
    for path in Path("services/jarvis-core/src/jarvis_core/memory").rglob("*.py"):
        text = path.read_text(encoding="utf-8")
        for bad in ("pywinauto", "win32gui", "@cursor/sdk", "cursor_sdk"):
            if bad in text:
                offenders.append(f"{path}:{bad}")
    assert offenders == []


def test_no_arbitrary_write_endpoint_in_api_source() -> None:
    text = Path("services/jarvis-core/src/jarvis_core/api/__init__.py").read_text(encoding="utf-8")
    assert "write arbitrary" not in text.lower()
    assert 'tool_id="obsidian.note.upsert"' in text or "tool_id='obsidian.note.upsert'" in text
