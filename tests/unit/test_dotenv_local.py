from __future__ import annotations

import os
from pathlib import Path

from jarvis_contracts.dotenv import load_local_dotenv, parse_dotenv


def test_parse_dotenv_ignores_comments_and_export() -> None:
    text = """
# comment
JARVIS_CONVERSATION_BACKEND=gemini_live
export GEMINI_API_KEY="secret-value"
EMPTY=
QUOTED='x y'
"""
    parsed = parse_dotenv(text)
    assert parsed["JARVIS_CONVERSATION_BACKEND"] == "gemini_live"
    assert parsed["GEMINI_API_KEY"] == "secret-value"
    assert parsed["QUOTED"] == "x y"
    assert "EMPTY" in parsed


def test_load_local_dotenv_does_not_override(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "already")
    monkeypatch.delenv("JARVIS_CONVERSATION_BACKEND", raising=False)
    (tmp_path / ".env").write_text("GEMINI_API_KEY=fromfile\nJARVIS_CONVERSATION_BACKEND=gemini_live\n", encoding="utf-8")
    loaded = load_local_dotenv(root=tmp_path, force=True)
    assert loaded is not None
    assert os.environ["GEMINI_API_KEY"] == "already"
    assert os.environ["JARVIS_CONVERSATION_BACKEND"] == "gemini_live"
