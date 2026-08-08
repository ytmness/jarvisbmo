"""Broker tool registrations for Developer Mode."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from jarvis_contracts.enums import RiskLevel
from jarvis_developer_contracts.errors import DeveloperError
from jarvis_tool_sdk.registry import ToolRegistration, ToolRegistry

from jarvis_core.developer.orchestrator import DeveloperOrchestrator


def build_developer_registry(
    orchestrator: DeveloperOrchestrator,
    risk_for: Callable[[str], RiskLevel] | dict[str, RiskLevel] | None = None,
) -> ToolRegistry:
    registry = ToolRegistry()

    def _risk(tool_id: str, default: RiskLevel) -> RiskLevel:
        if risk_for is None:
            return default
        if callable(risk_for):
            return risk_for(tool_id)
        return risk_for.get(tool_id, default)

    async def _plan(args: dict[str, Any]) -> dict[str, Any]:
        args = dict(args)
        args.pop("_action_id", None)
        project_id = str(args.get("project_id") or "")
        request = str(args.get("request") or "")
        planner_model = args.get("planner_model")
        try:
            session = await orchestrator.create_plan(
                project_id,
                request,
                planner_model=str(planner_model) if planner_model else None,
            )
        except DeveloperError as exc:
            return {
                "ok": False,
                "error": exc.code.value,
                "message": exc.message,
            }
        plan = session.change_plan
        return {
            "ok": True,
            "session": {
                "session_id": session.session_id,
                "project_id": session.project_id,
                "status": session.status.value,
                "base_commit": session.base_commit,
                "source_dirty": session.source_dirty,
                "change_plan_id": session.change_plan_id,
            },
            "change_plan": plan.model_dump(mode="json") if plan else None,
        }

    async def _approve(args: dict[str, Any]) -> dict[str, Any]:
        args = dict(args)
        action_id = str(args.pop("_action_id", "") or "")
        session_id = str(args.get("session_id") or "")
        change_plan_id = str(args.get("change_plan_id") or "")
        plan_hash = str(args.get("plan_hash") or "")
        confirmation_id = str(
            args.get("confirmation_id") or args.get("_confirmation_id") or action_id or ""
        )
        raw_cmds = args.get("command_ids")
        command_ids = None
        if isinstance(raw_cmds, list):
            command_ids = [str(c) for c in raw_cmds]
        try:
            session = await orchestrator.approve(
                session_id,
                change_plan_id,
                plan_hash,
                confirmation_id,
                command_ids=command_ids,
            )
        except DeveloperError as exc:
            return {
                "ok": False,
                "error": exc.code.value,
                "message": exc.message,
            }
        grant = session.scope_grant
        return {
            "ok": True,
            "session": {
                "session_id": session.session_id,
                "status": session.status.value,
                "worktree_branch": session.worktree_branch,
                "worktree_path": session.worktree_path,
                "agent_workspace_path": session.agent_workspace_path,
            },
            "grant": grant.model_dump(mode="json") if grant else None,
        }

    registry.register(
        ToolRegistration(
            "developer.plan.request",
            _risk("developer.plan.request", RiskLevel.L0),
            "Request a read-only developer ChangePlan",
            _plan,
        )
    )
    registry.register(
        ToolRegistration(
            "developer.session.approve",
            _risk("developer.session.approve", RiskLevel.L2),
            "Approve a ChangePlan and grant DevelopmentScopeGrant",
            _approve,
        )
    )
    return registry
