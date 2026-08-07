from __future__ import annotations

from pathlib import Path

from jarvis_contracts.hashing import argument_hash
from jarvis_contracts.models import EventEnvelope, ToolRequest


def test_argument_hash_stable() -> None:
    a = argument_hash({"b": 1, "a": 2})
    b = argument_hash({"a": 2, "b": 1})
    assert a == b
    assert a.startswith("sha256:")


def test_tool_request_roundtrip() -> None:
    fixture = Path("packages/contracts/fixtures/valid/tool_request.json")
    model = ToolRequest.model_validate_json(fixture.read_text(encoding="utf-8"))
    assert model.tool_id == "diagnostics.echo"


def test_event_envelope_fixture() -> None:
    fixture = Path("packages/contracts/fixtures/valid/event_envelope.json")
    model = EventEnvelope.model_validate_json(fixture.read_text(encoding="utf-8"))
    assert model.source == "broker"
