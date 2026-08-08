from __future__ import annotations

from jarvis_ai_contracts.models import AgentProfile, ModelSelection, ModelSelectionMode, OptimizeFor, TimeoutPolicy


_PHASE7_DENYLIST = [
    "shell",
    "task",
    "edit",
    "write",
    "delete",
    "read",
    "grep",
    "glob",
    "ls",
    "webSearch",
    "webFetch",
]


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

DEVELOPER_PLANNER = AgentProfile(
    profile_id="developer-planner",
    display_name="Developer Planner",
    purpose="Produce ChangePlan for brokered Developer Mode runs",
    workspace_relpath="data/runtime/workspaces/developer-planner",
    model_policy=ModelSelection(
        mode=ModelSelectionMode.AUTO,
        model_id="composer-2.5",
        optimize_for=OptimizeFor.BALANCED,
    ),
    tool_allowlist=["mcp"],
    tool_denylist=list(_PHASE7_DENYLIST),
    allow_subagents=False,
    allow_network=False,
    allow_shell=False,
    allow_file_read=False,
    allow_file_write=False,
    max_tool_calls=5,
    max_turns=6,
    timeout_policy=TimeoutPolicy(),
)

DEVELOPER_IMPLEMENTER = AgentProfile(
    profile_id="developer-implementer",
    display_name="Developer Implementer",
    purpose="Request source and propose patches via Jarvis broker boundary",
    workspace_relpath="data/runtime/workspaces/developer-implementer",
    model_policy=ModelSelection(
        mode=ModelSelectionMode.AUTO,
        model_id="composer-2.5",
        optimize_for=OptimizeFor.BALANCED,
    ),
    tool_allowlist=["mcp"],
    tool_denylist=list(_PHASE7_DENYLIST),
    allow_subagents=False,
    allow_network=False,
    allow_shell=False,
    allow_file_read=False,
    allow_file_write=False,
    max_tool_calls=8,
    max_turns=12,
    timeout_policy=TimeoutPolicy(),
)

DEVELOPER_REVIEWER = AgentProfile(
    profile_id="developer-reviewer",
    display_name="Developer Reviewer",
    purpose="Review brokered ChangePlan/diff with bounded source only",
    workspace_relpath="data/runtime/workspaces/developer-reviewer",
    model_policy=ModelSelection(
        mode=ModelSelectionMode.AUTO,
        model_id="composer-2.5",
        optimize_for=OptimizeFor.BALANCED,
    ),
    tool_allowlist=["mcp"],
    tool_denylist=list(_PHASE7_DENYLIST),
    allow_subagents=False,
    allow_network=False,
    allow_shell=False,
    allow_file_read=False,
    allow_file_write=False,
    max_tool_calls=5,
    max_turns=6,
    timeout_policy=TimeoutPolicy(),
)

WEB_RESEARCHER = AgentProfile(
    profile_id="web-researcher",
    display_name="Web Researcher",
    purpose="Reason over brokered WebContextPack evidence only; no direct network",
    workspace_relpath="data/runtime/workspaces/web-researcher",
    model_policy=ModelSelection(
        mode=ModelSelectionMode.AUTO,
        model_id="composer-2.5",
        optimize_for=OptimizeFor.BALANCED,
    ),
    tool_allowlist=["mcp"],
    tool_denylist=list(_PHASE7_DENYLIST),
    allow_subagents=False,
    allow_network=False,
    allow_shell=False,
    allow_file_read=False,
    allow_file_write=False,
    max_tool_calls=5,
    max_turns=8,
    timeout_policy=TimeoutPolicy(),
)

VISUAL_OBSERVER = AgentProfile(
    profile_id="visual-observer",
    display_name="Visual Observer",
    purpose="Reason over brokered VisualContextPack evidence only; no direct capture or shell",
    workspace_relpath="data/runtime/workspaces/visual-observer",
    model_policy=ModelSelection(
        mode=ModelSelectionMode.AUTO,
        model_id="composer-2.5",
        optimize_for=OptimizeFor.BALANCED,
    ),
    tool_allowlist=["mcp"],
    tool_denylist=["shell", "task", "webSearch", "webFetch"],
    allow_subagents=False,
    allow_network=False,
    allow_shell=False,
    allow_file_read=False,
    allow_file_write=False,
    max_tool_calls=3,
    max_turns=6,
    timeout_policy=TimeoutPolicy(),
)


def all_profiles() -> dict[str, AgentProfile]:
    return {
        GENERAL.profile_id: GENERAL,
        DEVELOPER.profile_id: DEVELOPER,
        DEVELOPER_PLANNER.profile_id: DEVELOPER_PLANNER,
        DEVELOPER_IMPLEMENTER.profile_id: DEVELOPER_IMPLEMENTER,
        DEVELOPER_REVIEWER.profile_id: DEVELOPER_REVIEWER,
        WEB_RESEARCHER.profile_id: WEB_RESEARCHER,
        VISUAL_OBSERVER.profile_id: VISUAL_OBSERVER,
    }


def get_profile(profile_id: str) -> AgentProfile:
    profiles = all_profiles()
    if profile_id not in profiles:
        raise KeyError(f"Unknown profile: {profile_id}")
    return profiles[profile_id]
