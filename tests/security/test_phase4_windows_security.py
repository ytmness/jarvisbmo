from __future__ import annotations

import ast
from pathlib import Path

from jarvis_contracts.config import Environment, JarvisRuntimeConfig
from jarvis_tool_sdk.diagnostics import build_diagnostic_registry
from jarvis_core.app import AppContext
import os


FORBIDDEN_ATTRS = {
    "click_input",
    "type_keys",
    "send_keys",
    "move_mouse_input",
    "drag_mouse_input",
    "SendInput",
    "mouse_event",
    "keybd_event",
}
FORBIDDEN_MODULES = {"pyautogui", "pynput", "keyboard", "mouse"}


def test_no_input_injection_symbols_in_source() -> None:
    roots = [Path("packages"), Path("services"), Path("apps"), Path("integrations")]
    offenders: list[str] = []
    for root in roots:
        for path in root.rglob("*.py"):
            if "windows_spike" in str(path):
                continue
            text = path.read_text(encoding="utf-8", errors="ignore")
            try:
                tree = ast.parse(text)
            except SyntaxError:
                continue
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        if alias.name.split(".")[0] in FORBIDDEN_MODULES:
                            offenders.append(f"{path}:import {alias.name}")
                if isinstance(node, ast.ImportFrom) and node.module:
                    if node.module.split(".")[0] in FORBIDDEN_MODULES:
                        offenders.append(f"{path}:from {node.module}")
                if isinstance(node, ast.Attribute) and node.attr in FORBIDDEN_ATTRS:
                    offenders.append(f"{path}:{node.attr}")
                if isinstance(node, ast.Name) and node.id in FORBIDDEN_ATTRS:
                    offenders.append(f"{path}:{node.id}")
    assert offenders == []


def test_core_does_not_import_win32_libs() -> None:
    offenders: list[str] = []
    for path in Path("services/jarvis-core").rglob("*.py"):
        text = path.read_text(encoding="utf-8", errors="ignore")
        for bad in ("pywinauto", "win32api", "win32gui", "pycaw", "comtypes"):
            if f"import {bad}" in text or f"from {bad}" in text:
                offenders.append(f"{path}:{bad}")
    assert offenders == []


def test_registry_closed_to_powershell(monkeypatch) -> None:
    monkeypatch.setenv("JARVIS_WINDOWS_MODE", "fake")
    monkeypatch.setenv("JARVIS_AUDIO_MODE", "fake")
    monkeypatch.setenv("PYTEST_CURRENT_TEST", "1")
    ctx = AppContext.create(config=JarvisRuntimeConfig(environment=Environment.TEST))
    assert ctx.registry.get("powershell.run") is None
    assert ctx.windows.registry.get("powershell") is None
    ids = " ".join(ctx.registry.list_ids())
    assert "powershell" not in ids


def test_production_still_has_session_tools() -> None:
    tools = build_diagnostic_registry(JarvisRuntimeConfig(environment=Environment.PRODUCTION)).list_ids()
    assert "system.get_status" in tools
    assert "diagnostics.echo" not in tools
