from __future__ import annotations

from jarvis_ai_contracts.models import AgentProfile, ModelSelection, ModelSelectionMode, OptimizeFor, TimeoutPolicy


GENERAL = AgentProfile(
    profile_id="general-assistant",
    display_name="General Assistant",
    purpose="Conversational assistant with isolated empty workspace",
    workspace_relpath="data/runtime/workspaces/general-assistant",
    model_policy=ModelSelection(
        mode=ModelSelectionMode.AUTO,
        model_id="composer-2.5",
        optimize_for=OptimizeFor.COST,
    ),
    tool_allowlist=["mcp"],
    tool_denylist=["shell", "task", "edit", "read", "glob", "grep", "ls", "webSearch"],
    allow_subagents=False,
    allow_network=False,
    allow_shell=False,
    allow_file_read=False,
    allow_file_write=False,
    max_tool_calls=5,
    max_turns=8,
    timeout_policy=TimeoutPolicy(),
)

DEVELOPER = AgentProfile(
    profile_id="developer-assistant",
    display_name="Developer Assistant",
    purpose="Code reasoning over seeded fixture sandbox only",
    workspace_relpath="data/runtime/workspaces/developer-assistant",
    model_policy=ModelSelection(
        mode=ModelSelectionMode.AUTO,
        model_id="composer-2.5",
        optimize_for=OptimizeFor.BALANCED,
    ),
    tool_allowlist=["read", "grep", "glob", "ls", "mcp"],
    tool_denylist=["shell", "task", "edit", "write"],
    allow_subagents=False,
    allow_network=False,
    allow_shell=False,
    allow_file_read=True,
    allow_file_write=False,
    max_tool_calls=5,
    max_turns=10,
    timeout_policy=TimeoutPolicy(),
)


def all_profiles() -> dict[str, AgentProfile]:
    return {
        GENERAL.profile_id: GENERAL,
        DEVELOPER.profile_id: DEVELOPER,
    }


def get_profile(profile_id: str) -> AgentProfile:
    profiles = all_profiles()
    if profile_id not in profiles:
        raise KeyError(f"Unknown profile: {profile_id}")
    return profiles[profile_id]
