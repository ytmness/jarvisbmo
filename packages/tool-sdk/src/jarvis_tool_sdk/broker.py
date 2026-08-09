from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from typing import Any

from jarvis_contracts.enums import PolicyVerdict, ToolResultStatus
from jarvis_contracts.hashing import argument_hash
from jarvis_contracts.models import EventEnvelope, ToolRequest, ToolResult
from jarvis_events.bus import EventBus
from jarvis_policy.engine import PolicyContext, PolicyEngine
from jarvis_state.machine import StateMachine
from jarvis_tool_sdk.registry import ToolRegistry


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class ToolBroker:
    """Sole permitted path to execute registered tools."""

    def __init__(
        self,
        *,
        registry: ToolRegistry,
        policy: PolicyEngine,
        bus: EventBus,
        state_machine: StateMachine,
        audit_sink: Any | None = None,
        risk_resolver: Any | None = None,
    ) -> None:
        self.registry = registry
        self.policy = policy
        self.bus = bus
        self.state_machine = state_machine
        self.audit_sink = audit_sink
        self.risk_resolver = risk_resolver
        self._last_policy_by_action: dict[str, Any] = {}

    async def execute(
        self,
        request: ToolRequest,
        *,
        user_challenge: str | None = None,
    ) -> ToolResult:
        started = utc_now()
        await self._emit(
            "tool.request_received",
            request,
            {"tool_id": request.tool_id, "action_id": request.action_id},
        )

        registration = self.registry.get(request.tool_id)
        if registration is None:
            result = self._result(
                request,
                started,
                ToolResultStatus.VALIDATION_ERROR,
                error_code="UNKNOWN_TOOL",
                error_message=f"Tool not registered: {request.tool_id}",
            )
            await self._finalize(request, result, None)
            return result

        context = PolicyContext(
            state=self.state_machine.state,
            tool_registry_risk=self.registry.risk_map(),
        )
        if self.risk_resolver is not None:
            resolution = self.risk_resolver.resolve(
                request.tool_id, request.arguments, registration.risk
            )
            context.base_tool_risk = resolution.base_tool_risk
            context.manifest_risk = resolution.manifest_risk
            context.effective_risk = resolution.effective_risk
            context.manifest_id = resolution.manifest_id
            context.manifest_version = resolution.manifest_version
            context.resolution_denial = resolution.denial_rule_id
        decision = self.policy.evaluate(request, context)
        self._last_policy_by_action[request.action_id] = decision
        await self._emit(
            "policy.decided",
            request,
            decision.model_dump(mode="json"),
        )

        if decision.decision == PolicyVerdict.DENY:
            result = self._result(
                request,
                started,
                ToolResultStatus.POLICY_DENIED,
                error_code=decision.rule_id,
                error_message=decision.reason,
                policy_rule_id=decision.rule_id,
                policy_reason=decision.reason,
            )
            await self._finalize(request, result, decision)
            return result

        if decision.decision == PolicyVerdict.REQUIRE_CONFIRMATION:
            from jarvis_contracts.enums import AssistantState

            if self.state_machine.state == AssistantState.IDLE:
                await self.state_machine.transition(
                    AssistantState.THINKING,
                    reason="policy_evaluation",
                    correlation_id=request.correlation_id or request.request_id,
                    action_id=request.action_id,
                )
            record = self.policy.confirmations.create(
                request,
                challenge=decision.challenge or f"confirmo {request.tool_id}",
                ttl_seconds=decision.confirmation_ttl_seconds,
            )
            await self.state_machine.transition(
                AssistantState.WAITING_CONFIRMATION,
                reason="confirmation_required",
                correlation_id=request.correlation_id or request.request_id,
                action_id=request.action_id,
                confirmation_id=record.confirmation_id,
            )
            result = self._result(
                request,
                started,
                ToolResultStatus.CONFIRMATION_REQUIRED,
                confirmation_id=record.confirmation_id,
                challenge=record.challenge,
                expires_at=record.expires_at,
                policy_rule_id=decision.rule_id,
                policy_reason=decision.reason,
                body={"argument_hash": argument_hash(request.arguments)},
            )
            await self._emit(
                "confirmation.created",
                request,
                {
                    "confirmation_id": record.confirmation_id,
                    "challenge": record.challenge,
                    "expires_at": record.expires_at.isoformat(),
                },
            )
            await self._finalize(request, result, decision)
            return result

        # ALLOW — consume confirmation for L2 if present
        if request.confirmation is not None:
            if not user_challenge:
                result = self._result(
                    request,
                    started,
                    ToolResultStatus.POLICY_DENIED,
                    error_code="challenge_required",
                    error_message="User challenge required to consume confirmation",
                )
                await self._finalize(request, result, decision)
                return result
            ok, reason = self.policy.consume_confirmation(
                request.confirmation.confirmation_id,
                request,
                user_challenge,
            )
            if not ok:
                result = self._result(
                    request,
                    started,
                    ToolResultStatus.POLICY_DENIED,
                    error_code=reason,
                    error_message=f"Confirmation consume failed: {reason}",
                )
                await self._finalize(request, result, decision)
                return result
            await self._emit(
                "confirmation.accepted",
                request,
                {"confirmation_id": request.confirmation.confirmation_id},
            )

        if request.dry_run:
            result = self._result(
                request,
                started,
                ToolResultStatus.COMPLETED,
                body={"dry_run": True, "would_execute": request.tool_id},
                policy_rule_id=decision.rule_id,
                policy_reason=decision.reason,
            )
            await self._finalize(request, result, decision)
            return result

        try:
            from jarvis_contracts.enums import AssistantState

            if self.state_machine.state == AssistantState.IDLE:
                await self.state_machine.transition(
                    AssistantState.THINKING,
                    reason="prepare_execute",
                    correlation_id=request.correlation_id or request.request_id,
                    action_id=request.action_id,
                )
            if self.state_machine.state in {AssistantState.THINKING, AssistantState.WAITING_CONFIRMATION}:
                await self.state_machine.transition(
                    AssistantState.EXECUTING,
                    reason="execute_tool",
                    correlation_id=request.correlation_id or request.request_id,
                    action_id=request.action_id,
                )
            elif self.state_machine.state != AssistantState.EXECUTING:
                if self.state_machine.can_transition(AssistantState.EXECUTING):
                    await self.state_machine.transition(
                        AssistantState.EXECUTING,
                        reason="execute_tool",
                        correlation_id=request.correlation_id or request.request_id,
                        action_id=request.action_id,
                    )
                else:
                    from jarvis_state.machine import InvalidTransitionError

                    raise InvalidTransitionError(self.state_machine.state, AssistantState.EXECUTING)
        except Exception:
            from jarvis_contracts.enums import AssistantState
            from jarvis_state.machine import InvalidTransitionError

            if self.state_machine.state != AssistantState.EXECUTING:
                raise

        await self._emit("tool.started", request, {"tool_id": request.tool_id})
        try:
            timeout_s = max(0.01, request.deadline_ms / 1000.0)
            call_args = dict(request.arguments)
            call_args["_action_id"] = request.action_id
            payload = await asyncio.wait_for(registration.handler(call_args), timeout=timeout_s)
            status = ToolResultStatus.COMPLETED
            error_code = None
            error_message = None
            if isinstance(payload, dict):
                if payload.get("verification") in {"unverified", "failed"} or payload.get("error_code"):
                    if payload.get("verification") == "failed" or (
                        payload.get("error_code") and not payload.get("window_id") and payload.get("verification") != "verified"
                    ):
                        # Soft partial when side effect may have occurred but unverified
                        if payload.get("verification") == "unverified" or payload.get("receipt"):
                            status = ToolResultStatus.PARTIAL
                            error_code = payload.get("error_code") or "ACTION_UNVERIFIED"
                            error_message = "Action verification did not confirm success"
                        elif payload.get("error_code") and not payload.get("receipt"):
                            # Preserve domain error codes (e.g. UIA_ELEMENT_NOT_FOUND)
                            # instead of wrapping as INTERNAL_ERROR via raise.
                            status = ToolResultStatus.PARTIAL
                            error_code = str(payload.get("error_code"))
                            error_message = str(
                                payload.get("error_message") or payload.get("error_code")
                            )
            result = self._result(
                request,
                started,
                status,
                body=payload,
                error_code=error_code,
                error_message=error_message,
                policy_rule_id=decision.rule_id,
                policy_reason=decision.reason,
            )
            await self._emit("tool.completed", request, {"tool_id": request.tool_id})
        except asyncio.TimeoutError:
            result = self._result(
                request,
                started,
                ToolResultStatus.TIMEOUT,
                error_code="TIMEOUT",
                error_message=f"Tool exceeded deadline_ms={request.deadline_ms}",
                retryable=True,
            )
            await self._emit("tool.timeout", request, {"deadline_ms": request.deadline_ms})
        except asyncio.CancelledError:
            result = self._result(
                request,
                started,
                ToolResultStatus.CANCELLED,
                error_code="CANCELLED",
                error_message="Execution cancelled",
            )
            await self._emit("tool.cancelled", request, {})
            raise
        except Exception as exc:  # noqa: BLE001 — broker must capture handler errors
            result = self._result(
                request,
                started,
                ToolResultStatus.INTERNAL_ERROR,
                error_code="INTERNAL_ERROR",
                error_message=str(exc),
                retryable=False,
            )
            await self._emit("tool.failed", request, {"error": str(exc)})

        from jarvis_contracts.enums import AssistantState

        if self.state_machine.state == AssistantState.EXECUTING:
            await self.state_machine.transition(
                AssistantState.IDLE,
                reason="tool_finished",
                correlation_id=request.correlation_id or request.request_id,
                action_id=request.action_id,
            )

        await self._finalize(request, result, decision)
        return result

    def _result(
        self,
        request: ToolRequest,
        started: datetime,
        status: ToolResultStatus,
        *,
        body: dict[str, Any] | None = None,
        error_code: str | None = None,
        error_message: str | None = None,
        retryable: bool = False,
        confirmation_id: str | None = None,
        challenge: str | None = None,
        expires_at: datetime | None = None,
        policy_rule_id: str | None = None,
        policy_reason: str | None = None,
    ) -> ToolResult:
        return ToolResult(
            request_id=request.request_id,
            action_id=request.action_id,
            tool_id=request.tool_id,
            status=status,
            started_at=started,
            finished_at=utc_now(),
            result=body,
            error_code=error_code,
            error_message=error_message,
            retryable=retryable,
            confirmation_id=confirmation_id,
            challenge=challenge,
            expires_at=expires_at,
            policy_rule_id=policy_rule_id,
            policy_reason=policy_reason,
        )

    async def _emit(self, event_type: str, request: ToolRequest, payload: dict[str, Any]) -> None:
        await self.bus.publish(
            EventEnvelope(
                event_type=event_type,
                session_id=request.session_id,
                correlation_id=request.correlation_id or request.request_id,
                causation_id=request.request_id,
                source="broker",
                payload=payload,
            )
        )

    async def _finalize(self, request: ToolRequest, result: ToolResult, decision: Any) -> None:
        await self.bus.publish(
            EventEnvelope(
                event_type="tool.result",
                session_id=request.session_id,
                correlation_id=request.correlation_id or request.request_id,
                causation_id=request.request_id,
                source="broker",
                payload=result.model_dump(mode="json"),
            )
        )
        if self.audit_sink is not None:
            await self.audit_sink.record_tool_result(request, result, decision)
