from __future__ import annotations

from jarvis_audio_contracts.speakable import for_speech


def test_for_speech_strips_markdown_tables_and_emphasis() -> None:
    raw = """
## Qué puedo hacer

| Ámbito | Capacidad |
|--------|-----------|
| **Archivos** | Leer código |

- Puedo hablar contigo
- No puedo ejecutar `shell`

Mira [docs](https://example.com) para más.
"""
    spoken = for_speech(raw)
    assert "|" not in spoken
    assert "*" not in spoken
    assert "#" not in spoken
    assert "`" not in spoken
    assert "https://" not in spoken
    assert "Qué puedo hacer" in spoken
    assert "Puedo hablar contigo" in spoken
    assert "shell" in spoken
    assert spoken.endswith(".")


def test_for_speech_empty_input() -> None:
    assert for_speech("") == ""
    assert for_speech("   ") == ""


def test_for_speech_respects_max_chars() -> None:
    spoken = for_speech("palabra " * 40, max_chars=40)
    assert len(spoken) <= 40
    assert spoken.endswith(".")
