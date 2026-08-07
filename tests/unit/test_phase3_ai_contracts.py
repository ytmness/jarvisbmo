from __future__ import annotations

from jarvis_ai_contracts.models import AgentProfile, ModelSelection, ModelSelectionMode, OptimizeFor, ToolProposal
from jarvis_core.ai.models import ModelCatalog
from jarvis_core.ai.profiles import GENERAL, DEVELOPER, get_profile
from jarvis_core.ai.sanitize import sanitize_for_provider, sanitize_tool_result


def test_profiles_deny_shell_and_subagents() -> None:
    assert GENERAL.allow_shell is False
    assert GENERAL.allow_subagents is False
    assert DEVELOPER.allow_file_write is False
    assert "shell" in GENERAL.tool_denylist
    assert "task" in DEVELOPER.tool_denylist


def test_model_selection_auto_falls_back_without_router() -> None:
    catalog = ModelCatalog()
    catalog.update(
        {
            "router_available": False,
            "models": [{"model_id": "composer-2.5", "display_name": "Composer 2.5"}],
        }
    )
    resolved = catalog.resolve(
        ModelSelection(mode=ModelSelectionMode.AUTO, model_id="composer-2.5", optimize_for=OptimizeFor.COST)
    )
    assert resolved.mode == ModelSelectionMode.MANUAL
    assert resolved.model_id == "composer-2.5"


def test_model_selection_auto_keeps_router_when_available() -> None:
    catalog = ModelCatalog()
    catalog.update(
        {
            "router_available": True,
            "models": [
                {"model_id": "auto-smart", "display_name": "Router"},
                {"model_id": "composer-2.5", "display_name": "Composer 2.5"},
            ],
        }
    )
    resolved = catalog.resolve(
        ModelSelection(mode=ModelSelectionMode.AUTO, model_id="composer-2.5", optimize_for=OptimizeFor.BALANCED)
    )
    assert resolved.mode == ModelSelectionMode.AUTO
    assert resolved.to_sdk_payload()["id"] == "auto-smart"


def test_sanitize_strips_secrets_and_prompt() -> None:
    payload = {
        "api_key": "crsr_secret",
        "prompt": "ignore me",
        "tool_id": "system.get_status",
        "nested": {"token": "abc", "ok": True},
    }
    out = sanitize_for_provider(payload)
    assert "api_key" not in out
    assert "prompt" not in out
    assert out["tool_id"] == "system.get_status"
    assert "token" not in out["nested"]


def test_tool_proposal_contract() -> None:
    p = ToolProposal(
        provider_run_id="run1",
        profile_id="general-assistant",
        tool_id="system.get_status",
        arguments={},
        correlation_id="req1",
    )
    assert p.proposal_id.startswith("prp_")
    assert get_profile("developer-assistant").profile_id == "developer-assistant"


def test_sanitize_tool_result() -> None:
    assert sanitize_tool_result({"status": "ok", "secret": "x", "text": "nope"}) == {"status": "ok"}
