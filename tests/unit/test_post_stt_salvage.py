"""Unit tests for post-STT salvage (Spanish Whisper mishearings)."""

from __future__ import annotations

from jarvis_audio.post_stt import salvage_transcript
from jarvis_core.ai.intent_router import IntentCategory, IntentRouter


def test_salvage_quebra_calculadora():
    assert salvage_transcript("y tu quebra la calculadora") == "abre la calculadora"


def test_salvage_raiz_cuada():
    out = salvage_transcript("es que me puedo sacar la raíz cuada de 60")
    assert "cuadrada" in out
    assert "puedes" in out or "me puedes sacar" in out


def test_intent_open_after_stt_error():
    router = IntentRouter()
    d = router.route(salvage_transcript("y tu quebra la calculadora"))
    assert d.route == "fast_path"
    assert d.tool_id == "app.open"
    assert d.arguments.get("executable_id") == "calculator"


def test_intent_raw_quebra_also_open():
    """OPEN_RE itself accepts common STT variants even without salvage."""
    router = IntentRouter()
    d = router.route("quebra la calculadora")
    assert d.tool_id == "app.open"
    assert d.arguments.get("executable_id") == "calculator"
