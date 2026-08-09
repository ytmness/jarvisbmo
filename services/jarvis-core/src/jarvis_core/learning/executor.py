"""SkillExecutor — each step through PolicyEngine/ToolBroker; never freezes permissions."""

from __future__ import annotations

import time
from typing import Any, Awaitable, Callable

from jarvis_contracts.enums import RiskLevel, ToolResultStatus
from jarvis_contracts.ids import new_id
from jarvis_core.learning.contracts import (
    LearnedSkill,
    SkillExecutionReceipt,
    SkillStepOutcome,
)
from jarvis_core.learning.repository import LearnedSkillRepository
from jarvis_core.learning.risk import SkillRiskAggregator


SubmitTool = Callable[..., Awaitable[Any]]


class SkillExecutor:
    def __init__(
        self,
        repository: LearnedSkillRepository,
        *,
        risk: SkillRiskAggregator | None = None,
        resolve_window_id: Callable[[str], Awaitable[str | None]] | None = None,
    ) -> None:
        self.repo = repository
        self.risk = risk or SkillRiskAggregator()
        self.resolve_window_id = resolve_window_id

    async def _materialize_args(self, tool: str, args: dict[str, Any]) -> dict[str, Any]:
        """Resolve declarative ui selectors to runtime window_id."""
        ui_tools = {"ui.invoke", "ui.set_value", "ui.select", "ui.toggle"}
        out = dict(args)
        if tool not in ui_tools:
            return out
        app_id = out.pop("application_id", None) or out.pop("executable_id", None)
        selector = out.get("selector") or {}
        if "window_id" in out:
            # Prefer resolving fresh application window; drop stale ids.
            out.pop("window_id", None)
        if app_id and self.resolve_window_id is not None:
            wid = await self.resolve_window_id(app_id)
            if not wid:
                raise RuntimeError(f"WINDOW_NOT_FOUND:{app_id}")
            out["window_id"] = wid
        if "control_semantic_id" in out:
            out["control_id"] = out.pop("control_semantic_id")
        if isinstance(selector, dict):
            out["selector"] = {
                k: v
                for k, v in selector.items()
                if k in {"automation_id", "control_type", "name", "class_name", "ancestors", "index", "allow_index"}
            }
        return out

    async def run(
        self,
        skill: LearnedSkill,
        *,
        session_id: str,
        submit_tool: SubmitTool,
        start_index: int = 0,
        pending_state: dict[str, Any] | None = None,
    ) -> tuple[SkillExecutionReceipt, dict[str, Any] | None]:
        """Execute steps. Returns (receipt, pending_skill_execution|None)."""
        t0 = time.perf_counter()
        # Recompute risk live — never trust stored authorization
        live = self.risk.attach(skill)
        outcomes: list[SkillStepOutcome] = []
        policy_decisions: list[dict[str, Any]] = []
        confirmations: list[str] = []
        completed = 0
        failed = 0
        paused: dict[str, Any] | None = None

        for idx, step in enumerate(live.steps):
            if idx < start_index:
                continue
            step_risk = (
                live.risk_summary.per_step[idx]
                if idx < len(live.risk_summary.per_step)
                else RiskLevel.L1
            )
            try:
                runtime_args = await self._materialize_args(step.tool, dict(step.args))
            except Exception as exc:  # noqa: BLE001
                failed += 1
                outcomes.append(
                    SkillStepOutcome(
                        index=idx,
                        tool=step.tool,
                        args=step.args,
                        status="FAILED",
                        error_code=str(exc).split(":", 1)[0],
                    )
                )
                if skill.failure_policy == "stop_on_failure":
                    for j in range(idx + 1, len(live.steps)):
                        outcomes.append(
                            SkillStepOutcome(
                                index=j,
                                tool=live.steps[j].tool,
                                args=live.steps[j].args,
                                status="SKIPPED",
                            )
                        )
                    break
                continue

            result = await submit_tool(
                session_id,
                tool_id=step.tool,
                arguments=runtime_args,
                expected_risk=step_risk,
            )
            status_val = getattr(result.status, "value", str(result.status))
            policy_decisions.append(
                {
                    "step": idx,
                    "tool": step.tool,
                    "status": status_val,
                    "risk": step_risk.value,
                }
            )
            if status_val == ToolResultStatus.CONFIRMATION_REQUIRED.value:
                conf_id = getattr(result, "confirmation_id", None)
                if conf_id:
                    confirmations.append(conf_id)
                outcomes.append(
                    SkillStepOutcome(
                        index=idx,
                        tool=step.tool,
                        args=step.args,
                        status="CONFIRMATION_REQUIRED",
                    )
                )
                paused = {
                    "skill_id": skill.skill_id,
                    "version": skill.version,
                    "next_index": idx,
                    "confirmation_id": conf_id,
                    "tool_id": step.tool,
                    "arguments": dict(runtime_args),
                    "challenge": getattr(result, "challenge", None),
                    "expected_risk": step_risk.value,
                    "action_id": getattr(result, "action_id", None),
                }
                if pending_state is not None:
                    paused.update(pending_state)
                break

            if status_val == ToolResultStatus.COMPLETED.value:
                completed += 1
                outcomes.append(
                    SkillStepOutcome(
                        index=idx,
                        tool=step.tool,
                        args=step.args,
                        status="COMPLETED",
                        result_payload=getattr(result, "result", None) or {},
                    )
                )
                continue

            failed += 1
            outcomes.append(
                SkillStepOutcome(
                    index=idx,
                    tool=step.tool,
                    args=step.args,
                    status="POLICY_DENIED" if status_val == ToolResultStatus.POLICY_DENIED.value else "FAILED",
                    error_code=getattr(result, "error_code", None),
                )
            )
            if skill.failure_policy == "stop_on_failure":
                # skip remaining
                for j in range(idx + 1, len(live.steps)):
                    outcomes.append(
                        SkillStepOutcome(
                            index=j,
                            tool=live.steps[j].tool,
                            args=live.steps[j].args,
                            status="SKIPPED",
                        )
                    )
                break

        duration = (time.perf_counter() - t0) * 1000.0
        if paused is not None:
            result_tag = "paused_confirmation"
        elif failed and completed:
            result_tag = "partial"
        elif failed:
            result_tag = "failed"
        else:
            result_tag = "success"

        receipt = SkillExecutionReceipt(
            receipt_id=new_id("srex"),
            skill_id=skill.skill_id,
            version=skill.version,
            session_id=session_id,
            steps_requested=len(skill.steps),
            steps_completed=completed,
            steps_failed=failed,
            outcomes=outcomes,
            policy_decisions=policy_decisions,
            confirmations=confirmations,
            duration_ms=duration,
            result=result_tag,  # type: ignore[arg-type]
        )
        if result_tag != "paused_confirmation":
            self.repo.record_receipt(receipt)
        return receipt, paused

    def speak_summary(self, receipt: SkillExecutionReceipt, skill: LearnedSkill) -> str:
        if receipt.result == "paused_confirmation":
            return "Necesito confirmación antes de continuar."
        if receipt.result == "success":
            return f"Listo. Ejecuté {skill.name}."
        parts: list[str] = []
        for o in receipt.outcomes:
            if o.status == "COMPLETED":
                parts.append(f"completé {o.tool}")
            elif o.status in {"FAILED", "POLICY_DENIED"}:
                parts.append(f"no pude {o.tool}")
        if not parts:
            return f"No pude completar {skill.name}."
        return ("Aun así, " if receipt.result == "partial" else "") + ", ".join(parts) + "."
