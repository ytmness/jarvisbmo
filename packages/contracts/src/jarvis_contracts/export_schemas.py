"""Export Pydantic models to JSON Schema files for TypeScript/contract tests."""

from __future__ import annotations

import json
from pathlib import Path

from jarvis_contracts.models import EventEnvelope, PolicyDecision, ToolRequest, ToolResult

ROOT = Path(__file__).resolve().parents[2]
SCHEMA_DIR = ROOT / "schemas"


def main() -> None:
    SCHEMA_DIR.mkdir(parents=True, exist_ok=True)
    mapping = {
        "tool_request.schema.json": ToolRequest.model_json_schema(),
        "tool_result.schema.json": ToolResult.model_json_schema(),
        "policy_decision.schema.json": PolicyDecision.model_json_schema(),
        "event_envelope.schema.json": EventEnvelope.model_json_schema(),
    }
    for name, schema in mapping.items():
        path = SCHEMA_DIR / name
        path.write_text(json.dumps(schema, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        print(f"wrote {path}")


if __name__ == "__main__":
    main()
