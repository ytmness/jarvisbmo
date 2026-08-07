from __future__ import annotations

import json
from pathlib import Path

import jsonschema
import pytest
from pydantic import ValidationError

from jarvis_contracts.models import EventEnvelope, PolicyDecision, ToolRequest, ToolResult

ROOT = Path("packages/contracts")
FIXTURES = ROOT / "fixtures" / "valid"
SCHEMAS = ROOT / "schemas"


@pytest.mark.parametrize(
    "fixture_name,model,schema_name",
    [
        ("tool_request.json", ToolRequest, "tool_request.schema.json"),
        ("tool_result.json", ToolResult, "tool_result.schema.json"),
        ("policy_decision.json", PolicyDecision, "policy_decision.schema.json"),
        ("event_envelope.json", EventEnvelope, "event_envelope.schema.json"),
    ],
)
def test_fixtures_match_pydantic_and_jsonschema(fixture_name, model, schema_name) -> None:
    raw = json.loads((FIXTURES / fixture_name).read_text(encoding="utf-8"))
    model.model_validate(raw)
    schema_path = SCHEMAS / schema_name
    if not schema_path.exists():
        pytest.skip("schemas not exported yet")
    schema = json.loads(schema_path.read_text(encoding="utf-8"))
    # Pydantic v2 schemas may use $defs; jsonschema Draft202012 handles them.
    jsonschema.validate(instance=raw, schema=schema)


def test_invalid_fixture_rejected() -> None:
    raw = json.loads(
        (ROOT / "fixtures" / "invalid" / "tool_request_missing_fields.json").read_text(encoding="utf-8")
    )
    with pytest.raises(ValidationError):
        ToolRequest.model_validate(raw)
