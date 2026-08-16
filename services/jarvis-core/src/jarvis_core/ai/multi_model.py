"""Multi-model turn dispatcher — Core owns routing; backends never execute tools."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from typing import Any, Awaitable, Callable

from jarvis_ai_contracts.deep_reasoning import BoundedDeepContext, DeepReasoningEventType
from jarvis_ai_contracts.delegation import (
    DeepTaskResult,
    DelegatedTask,
    DelegatedTaskStatus,
)
from jarvis_ai_contracts.persona_profile import PersonaProfile
from jarvis_ai_contracts.realtime import (
    BoundedRealtimeContext,
    RealtimeEventType,
)
from jarvis_ai_contracts.episodic import EpisodicEvent, EpisodicEventKind
from jarvis_ai_contracts.task_routing import TaskComplexity, TaskRoute, TaskRouteKind
from jarvis_ai_contracts.tool_intent import ToolIntentProposal
from jarvis_core.ai.conversation_context_builder import ConversationContextBuilder
from jarvis_core.ai.intent_router import IntentDecision, IntentRouter
from jarvis_core.ai.model_router import ModelRouter

SubmitTool = Callable[..., Awaitable[Any]]


@dataclass
class MultiModelDispatcher:
    """Orchestrates DETERMINISTIC / REALTIME / DEEP turns for a ConversationSession."""

    intent_router: IntentRouter
    model_router: ModelRouter
    context_builder: ConversationContextBuilder
    persona_profile: PersonaProfile
    realtime_backend: Any
    deep_backend: Any
    submit_tool: SubmitTool | None = None
    intent_handler: Any | None = None  # existing deterministic path from AppContext
    session: Any | None = None
    risk_map_fn: Callable[[], dict[str, Any]] | None = None
    _bg_tasks: dict[str, asyncio.Task[Any]] = field(default_factory=dict)

    def _referent_snap(self) -> dict[str, Any]:
        sess = self.session
        if sess is None:
            return {}
        snap = getattr(sess, "referent_snapshot", None)
        if callable(snap):
            try:
                return snap() or {}
            except Exception:
                return {}
        return dict(getattr(sess, "last_referent", None) or {})

    def _active_tasks(self) -> list[DelegatedTask]:
        sess = self.session
        if sess is None:
            return []
        tasks = getattr(sess, "active_tasks", None) or {}
        return list(tasks.values())

    async def handle_text_turn(self, text: str) -> dict[str, Any]:
        cleaned = " ".join((text or "").split()).strip()
        decision = self.intent_router.route(cleaned)
        task_route = self.model_router.route_task(
            decision,
            referent_snapshot=self._referent_snap(),
            active_tasks=self._active_tasks(),
            conversation_state=getattr(getattr(self.session, "conversation_sm", None), "state", None),
        )
        # Cancel deep task by utterance without closing session.
        if self._is_cancel_deep(cleaned) and self.session is not None:
            cancelled = await self.session.cancel_active_deep_tasks()
            for tid in list(self._bg_tasks.keys()):
                self._bg_tasks[tid].cancel()
            out = {
                "status": "cancelled_tasks",
                "route": "stop",
                "task_route": task_route.model_dump(mode="json"),
                "cancelled_task_ids": cancelled,
                "speak_text": "Cancelé el análisis.",
                "intent": getattr(decision.intent, "value", str(decision.intent)),
            }
            await self._record_episodic(out)
            return out

        if task_route.route_kind == TaskRouteKind.DETERMINISTIC:
            result = await self._deterministic(cleaned, decision, task_route)
            await self._record_episodic(result)
            return result

        if task_route.route_kind == TaskRouteKind.DEEP_REASONING:
            result = await self._deep(cleaned, decision, task_route)
            await self._record_episodic(result)
            return result

        result = await self._realtime(cleaned, decision, task_route)
        await self._record_episodic(result)
        return result

    def _is_cancel_deep(self, text: str) -> bool:
        low = text.lower()
        if not any(k in low for k in ("cancela", "cancelar", "detén el análisis", "deten el analisis")):
            return False
        return any(
            t.status == DelegatedTaskStatus.RUNNING for t in self._active_tasks()
        )

    async def _deterministic(
        self, text: str, decision: IntentDecision, task_route: TaskRoute
    ) -> dict[str, Any]:
        if self.intent_handler is not None:
            result = await self.intent_handler(text)
            if result is not None:
                out = dict(result)
                out["task_route"] = task_route.model_dump(mode="json")
                out.setdefault("intent", getattr(decision.intent, "value", str(decision.intent)))
                speak = str(out.get("speak_text") or "")
                if self.session is not None and hasattr(self.session, "remember_turn"):
                    self.session.remember_turn("user", text)
                    self.session.remember_turn("assistant", speak)
                return out
        # Handler None: same as old CLI — fall through to realtime / ai_ask, not a fake "Listo."
        fallback = task_route.model_copy(
            update={
                "route_kind": TaskRouteKind.REALTIME_CONVERSATION,
                "complexity": TaskComplexity.FAST,
                "reason": "deterministic_handler_none",
            }
        )
        out = await self._realtime(text, decision, fallback)
        out["deterministic_fallback"] = True
        return out

    async def _realtime(
        self, text: str, decision: IntentDecision, task_route: TaskRoute
    ) -> dict[str, Any]:
        sess = self.session
        session_id = getattr(sess, "session_id", "ses_unknown")
        ctx = self.context_builder.build_realtime(
            session_id=session_id,
            persona_profile=self.persona_profile,
            decision=decision,
            task_route=task_route,
            recent_turns=self._recent_turns(),
            referent_block=self._referent_block(),
            active_tasks=self._active_tasks(),
        )
        backend = self.realtime_backend
        if getattr(getattr(self.session, "_live_voice_session", None), "is_active", False):
            return {
                "status": "error",
                "error_code": "LIVE_SESSION_ACTIVE",
                "speak_text": "Hay una sesión de voz Live activa.",
                "route": "realtime",
                "intent": getattr(decision.intent, "value", str(decision.intent)),
                "task_route": task_route.model_dump(mode="json"),
                "reason_code": decision.reason_code,
                "backend_kind": getattr(backend, "kind", "unknown"),
            }
        await backend.start_session(session_id=session_id, context=ctx)
        await backend.send_text(text)
        speak = ""
        tool_results: list[dict[str, Any]] = []
        async for event in backend.receive_events():
            if event.type == RealtimeEventType.TOOL_INTENT_PROPOSED and event.tool_intent is not None:
                tr = await self._execute_tool_intent(event.tool_intent)
                tool_results.append(tr)
                await backend.send_tool_result(call_id=event.tool_intent.call_id, result=tr)
            if event.type == RealtimeEventType.ASSISTANT_TEXT:
                speak = str((event.payload or {}).get("text") or speak)
            if event.type == RealtimeEventType.TURN_COMPLETE:
                speak = str((event.payload or {}).get("speak_text") or speak)
                break
            if event.type in {RealtimeEventType.SESSION_CLOSED, RealtimeEventType.SESSION_ERROR}:
                break
        await backend.close_session()
        if sess is not None and hasattr(sess, "remember_turn"):
            sess.remember_turn("user", text)
            sess.remember_turn("assistant", speak)
        return {
            "status": "realtime",
            "route": "realtime",
            "intent": getattr(decision.intent, "value", str(decision.intent)),
            "speak_text": speak or "Entendido.",
            "task_route": task_route.model_dump(mode="json"),
            "realtime_context_included": list(ctx.included),
            "tool_results": tool_results,
            "reason_code": decision.reason_code,
            "backend_kind": getattr(backend, "kind", "unknown"),
        }

    def _risk_for_tool(self, tool_id: str) -> Any:
        from jarvis_contracts.enums import RiskLevel

        risk: Any = RiskLevel.L1
        if callable(self.risk_map_fn):
            try:
                raw = (self.risk_map_fn() or {}).get(tool_id)
                if raw is not None:
                    risk = raw if isinstance(raw, RiskLevel) else RiskLevel(str(raw))
            except Exception:
                risk = RiskLevel.L1
        return risk

    async def execute_tool_intent(self, proposal: ToolIntentProposal) -> dict[str, Any]:
        return await self._execute_tool_intent(proposal)

    async def _execute_tool_intent(self, proposal: ToolIntentProposal) -> dict[str, Any]:
        if self.submit_tool is None:
            return {
                "status": "failed",
                "error_code": "NO_SUBMIT_TOOL",
                "proposal_id": proposal.proposal_id,
            }
        # Registry owns risk — backends never choose L0–L4.
        risk = self._risk_for_tool(proposal.tool_id)
        try:
            receipt = await self.submit_tool(
                proposal.session_id,
                tool_id=proposal.tool_id,
                arguments=dict(proposal.arguments or {}),
                expected_risk=risk,
            )
            status_val = getattr(getattr(receipt, "status", None), "value", str(getattr(receipt, "status", "completed")))
            return {
                "status": status_val,
                "proposal_id": proposal.proposal_id,
                "tool_id": proposal.tool_id,
                "call_id": proposal.call_id,
                "confirmation_id": getattr(receipt, "confirmation_id", None),
                "challenge": getattr(receipt, "challenge", None),
                "action_id": getattr(receipt, "action_id", None),
                "error_code": getattr(receipt, "error_code", None),
            }
        except Exception as exc:
            return {
                "status": "failed",
                "error_code": type(exc).__name__,
                "proposal_id": proposal.proposal_id,
                "tool_id": proposal.tool_id,
            }

    async def _deep(
        self, text: str, decision: IntentDecision, task_route: TaskRoute
    ) -> dict[str, Any]:
        sess = self.session
        session_id = getattr(sess, "session_id", "ses_unknown")
        profile_id = task_route.profile_hint or "developer-assistant"
        deep_ctx = self.context_builder.build_deep(
            session_id=session_id,
            persona_profile=self.persona_profile,
            decision=decision,
            task_route=task_route,
            prompt=text,
            profile_id=profile_id,
        )
        task = DelegatedTask(
            session_id=session_id,
            task_kind="DEVELOPER_ANALYSIS"
            if decision.intent.value == "DEVELOPER"
            else decision.intent.value,
            complexity=task_route.complexity,
            status=DelegatedTaskStatus.QUEUED,
            profile_id=profile_id,
            prompt_summary=text[:160],
            prompt=text,
        )
        if sess is not None:
            sess.register_task(task)
            task.touch(status=DelegatedTaskStatus.RUNNING)
            sess.active_tasks[task.task_id] = task

        ack = "Sí, lo reviso."
        bg = asyncio.create_task(
            self._run_deep_bg(task, deep_ctx),
            name=f"jarvis-deep-{task.task_id}",
        )
        self._bg_tasks[task.task_id] = bg
        if sess is not None and hasattr(sess, "remember_turn"):
            sess.remember_turn("user", text)
            sess.remember_turn("assistant", ack)
        return {
            "status": "delegated",
            "route": "deep",
            "intent": getattr(decision.intent, "value", str(decision.intent)),
            "speak_text": ack,
            "task_route": task_route.model_dump(mode="json"),
            "delegated_task": task.model_dump(mode="json"),
            "deep_context_included": list(deep_ctx.included),
            "reason_code": decision.reason_code,
        }

    async def _run_deep_bg(self, task: DelegatedTask, context: BoundedDeepContext) -> None:
        sess = self.session
        try:
            async for event in self.deep_backend.start_task(task, context=context):
                if event.type == DeepReasoningEventType.TASK_COMPLETED and event.result is not None:
                    if sess is not None:
                        sess.complete_task(task.task_id, event.result)
                    return
                if event.type == DeepReasoningEventType.TASK_CANCELLED and event.result is not None:
                    if sess is not None:
                        sess.complete_task(task.task_id, event.result)
                    return
                if event.type == DeepReasoningEventType.TASK_FAILED and event.result is not None:
                    if sess is not None:
                        sess.complete_task(task.task_id, event.result)
                    return
        except asyncio.CancelledError:
            result = DeepTaskResult(
                task_id=task.task_id,
                session_id=task.session_id,
                status=DelegatedTaskStatus.CANCELLED,
                speak_text="Cancelé el análisis.",
            )
            if sess is not None:
                sess.complete_task(task.task_id, result)
            try:
                await self.deep_backend.cancel(task.task_id)
            except Exception:
                pass
        finally:
            self._bg_tasks.pop(task.task_id, None)

    def _recent_turns(self) -> list[tuple[str, str]]:
        sess = self.session
        if sess is None:
            return []
        return list(getattr(sess, "recent_turns", None) or [])

    def _referent_block(self) -> str:
        snap = self._referent_snap()
        if not snap:
            return ""
        top = snap.get("top") or snap
        if isinstance(top, dict):
            name = top.get("display_name") or top.get("application_id") or top.get("plane")
            return f"Active referent: {name}" if name else ""
        return ""

    async def _record_episodic(self, result: dict[str, Any]) -> None:
        """Metadata-only journal entry — never transcripts, PCM, or secrets."""
        sess = self.session
        journal = getattr(sess, "episodic_journal", None) if sess is not None else None
        if journal is None or not hasattr(journal, "append"):
            return
        tr = result.get("task_route") if isinstance(result.get("task_route"), dict) else {}
        kind = str(tr.get("route_kind") or result.get("route") or "turn")
        intent = str(result.get("intent") or "")
        status = str(result.get("status") or "")
        summary = f"{kind} {intent} {status}".strip()[:200]
        try:
            await journal.append(
                EpisodicEvent(
                    session_id=getattr(sess, "session_id", None),
                    kind=EpisodicEventKind.OTHER,
                    summary=summary,
                )
            )
        except Exception:
            pass
