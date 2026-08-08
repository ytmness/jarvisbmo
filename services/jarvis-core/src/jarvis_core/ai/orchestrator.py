from __future__ import annotations

import asyncio
import hashlib
import json
from dataclasses import dataclass, field
from typing import Any

from jarvis_ai_contracts.models import AgentProfile, ModelSelection, ProviderUsage
from jarvis_contracts.enums import AssistantState, RiskLevel
from jarvis_contracts.hashing import argument_hash
from jarvis_contracts.ids import new_id
from jarvis_contracts.models import EventEnvelope
from jarvis_core.ai.adapter_client import CursorAdapterClient
from jarvis_core.ai.models import ModelCatalog
from jarvis_core.ai.profiles import get_profile
from jarvis_core.ai.sanitize import sanitize_for_provider, sanitize_tool_result
from jarvis_events.bus import EventBus
from jarvis_state.machine import StateMachine


@dataclass
class ExecutionRecord:
    execution_id: str
    session_id: str
    profile_id: str
    request_id: str
    status: str = "pending"
    model_requested: dict[str, Any] = field(default_factory=dict)
    model_effective: dict[str, Any] | None = None
    provider_agent_id: str | None = None
    provider_run_id: str | None = None
    provider_request_id: str | None = None
    response_text: str = ""
    usage: ProviderUsage | None = None
    error_code: str | None = None
    tool_calls: int = 0
    proposal_actions: dict[str, str] = field(default_factory=dict)


@dataclass
class AiOrchestrator:
    root: Any
    bus: EventBus
    adapter: CursorAdapterClient
    catalog: ModelCatalog = field(default_factory=ModelCatalog)
    submit_tool: Any = None
    db: Any = None
    executions: dict[str, ExecutionRecord] = field(default_factory=dict)
    available: bool = True

    async def status(self) -> dict[str, Any]:
        await self.adapter.send({"type": "status"})
        await asyncio.sleep(0.05)
        st = dict(self.adapter.last_status)
        st["catalog_fresh"] = self.catalog.is_fresh()
        st["router_available"] = self.catalog.router_available
        return st

    async def refresh_models(self, *, force: bool = False) -> dict[str, Any]:
        if self.catalog.is_fresh() and not force:
            return self.catalog.to_public()
        payload = await self.adapter.request_models(refresh=force)
        self.catalog.update(payload)
        return self.catalog.to_public()

    async def ask(
        self,
        *,
        session_id: str,
        state_machine: StateMachine,
        prompt: str,
        profile_id: str = "general-assistant",
        model_override: ModelSelection | None = None,
        context_pack: Any | None = None,
        graph_context_pack: Any | None = None,
        web_context_pack: Any | None = None,
        visual_context_pack: Any | None = None,
        project_id: str | None = None,
        code_graph: Any | None = None,
    ) -> dict[str, Any]:
        profile = get_profile(profile_id)
        # Graph context is automatic only for developer-assistant (+ explicit project).
        if (
            graph_context_pack is None
            and code_graph is not None
            and profile_id == "developer-assistant"
            and project_id
        ):
            from jarvis_graph_contracts.models import GraphOperation, GraphQuery

            try:
                graph_context_pack = await code_graph.build_context_pack(
                    GraphQuery(
                        project_id=project_id,
                        operation=GraphOperation.QUERY,
                        query=prompt[:500],
                        allow_stale=True,
                    )
                )
            except Exception:
                graph_context_pack = None
        execution_id = new_id("exe")
        request_id = new_id("req")
        selection = self.catalog.resolve(model_override or profile.model_policy)
        sdk_model = selection.to_sdk_payload()
        record = ExecutionRecord(
            execution_id=execution_id,
            session_id=session_id,
            profile_id=profile_id,
            request_id=request_id,
            model_requested=sdk_model,
        )
        self.executions[execution_id] = record

        await state_machine.transition(AssistantState.THINKING, reason="ai_ask")
        await self._emit(
            session_id,
            "ai.run.started",
            {
                "execution_id": execution_id,
                "profile_id": profile_id,
                "model": sdk_model,
                "prompt_chars": len(prompt),
            },
            correlation_id=request_id,
        )

        workspace = self.root / profile.workspace_relpath
        workspace.mkdir(parents=True, exist_ok=True)
        self._ensure_workspace(profile.profile_id, workspace)
        queue = self.adapter.subscribe_execution(execution_id)

        composed = self._compose_prompt(
            prompt, context_pack, graph_context_pack, web_context_pack, visual_context_pack
        )
        await self.adapter.send(
            {
                "type": "agent.create",
                "execution_id": execution_id,
                "profile_id": profile_id,
                "workspace": str(workspace.resolve()),
                "model": sdk_model,
                "tools": profile.tool_allowlist,
                "disallowed_tools": profile.tool_denylist,
                "sandbox_enabled": True,
                "auto_review": True,
                "use_memory_store": profile_id == "general-assistant",
            }
        )

        run_payload: dict[str, Any] = {
            "type": "run.send",
            "execution_id": execution_id,
            "prompt": composed,
            "timeout_ms": profile.timeout_policy.run_timeout_ms,
            "first_token_timeout_ms": profile.timeout_policy.first_token_timeout_ms,
        }
        images = self._visual_images_for_adapter(visual_context_pack)
        if images:
            run_payload["images"] = images
        await self.adapter.send(run_payload)

        final_status = "completed"
        try:
            while True:
                event = await asyncio.wait_for(
                    queue.get(),
                    timeout=profile.timeout_policy.run_timeout_ms / 1000.0,
                )
                typ = event.get("type")
                payload = event.get("payload", {})
                if typ == "agent.created":
                    record.provider_agent_id = payload.get("provider_agent_id")
                    record.model_effective = payload.get("model")
                elif typ == "run.started":
                    record.provider_run_id = payload.get("provider_run_id")
                    record.provider_request_id = payload.get("provider_request_id")
                    record.status = "running"
                elif typ == "response.delta":
                    text = payload.get("text") or ""
                    record.response_text += text
                    await self._emit(
                        session_id,
                        "ai.response.delta",
                        {"execution_id": execution_id, "chars": payload.get("chars", len(text))},
                        correlation_id=request_id,
                    )
                elif typ == "thinking.signal":
                    await self._emit(
                        session_id,
                        "ai.thinking.signal",
                        {"execution_id": execution_id, "chars": payload.get("chars", 0)},
                        correlation_id=request_id,
                    )
                elif typ == "tool.proposed":
                    await self._handle_proposal(record, profile, state_machine, payload)
                elif typ == "usage":
                    record.usage = ProviderUsage(
                        input_tokens=int(payload.get("inputTokens") or payload.get("input_tokens") or 0),
                        output_tokens=int(payload.get("outputTokens") or payload.get("output_tokens") or 0),
                        cache_read_tokens=int(payload.get("cacheReadTokens") or payload.get("cache_read_tokens") or 0),
                        cache_write_tokens=int(
                            payload.get("cacheWriteTokens") or payload.get("cache_write_tokens") or 0
                        ),
                        total_tokens=int(payload.get("totalTokens") or payload.get("total_tokens") or 0),
                        cost="unknown",
                        model_id=payload.get("model_id"),
                    )
                    await self._emit(
                        session_id,
                        "ai.usage.updated",
                        {
                            "execution_id": execution_id,
                            "usage": record.usage.model_dump(mode="json"),
                        },
                        correlation_id=request_id,
                    )
                    if self.db is not None:
                        self.db.record_provider_usage(session_id, execution_id, record.usage.model_dump(mode="json"))
                elif typ == "response.completed":
                    record.status = "completed"
                    final_status = "completed"
                    break
                elif typ == "run.cancelled":
                    record.status = "cancelled"
                    final_status = "cancelled"
                    break
                elif typ == "run.timeout":
                    record.status = "timeout"
                    record.error_code = "TIMEOUT"
                    final_status = "timeout"
                    break
                elif typ in {"run.failed", "provider.unavailable", "error"}:
                    record.status = "failed" if typ != "provider.unavailable" else "unavailable"
                    record.error_code = payload.get("error_code") or typ
                    final_status = record.status
                    break
        except TimeoutError:
            await self.cancel(execution_id)
            record.status = "timeout"
            final_status = "timeout"
            record.error_code = "ORCHESTRATOR_TIMEOUT"
        finally:
            self.adapter.unsubscribe_execution(execution_id)
            await self.adapter.send({"type": "agent.dispose", "execution_id": execution_id})

        speak_text = None
        if final_status == "completed" and record.response_text:
            if len(record.response_text) <= profile.tts_max_chars:
                speak_text = record.response_text
            # Leave THINKING/IDLE management to caller for TTS.
            if state_machine.state not in {AssistantState.THINKING, AssistantState.IDLE}:
                # best-effort return to THINKING when still mid-tool path
                pass
        elif final_status == "cancelled":
            try:
                await state_machine.cancel()
                await state_machine.recover()
            except Exception:
                state_machine.state = AssistantState.IDLE
        elif final_status == "unavailable":
            speak_text = "El servicio de razonamiento no está disponible en este momento."
        else:
            if state_machine.state not in {AssistantState.IDLE, AssistantState.THINKING}:
                try:
                    await state_machine.transition(AssistantState.IDLE, reason="ai_error_idle")
                except Exception:
                    state_machine.state = AssistantState.IDLE

        await self._emit(
            session_id,
            "ai.response.completed"
            if final_status == "completed"
            else (
                "ai.run.cancelled"
                if final_status == "cancelled"
                else "ai.provider.unavailable"
                if final_status == "unavailable"
                else "ai.run.failed"
            ),
            {
                "execution_id": execution_id,
                "status": final_status,
                "response_chars": len(record.response_text),
                "error_code": record.error_code,
                "model": record.model_effective or record.model_requested,
            },
            correlation_id=request_id,
        )
        if self.db is not None:
            self.db.record_provider_execution(
                {
                    "execution_id": execution_id,
                    "session_id": session_id,
                    "profile_id": profile_id,
                    "status": final_status,
                    "model_requested": json.dumps(record.model_requested),
                    "model_effective": json.dumps(record.model_effective) if record.model_effective else None,
                    "provider_agent_id": record.provider_agent_id,
                    "provider_run_id": record.provider_run_id,
                    "provider_request_id": record.provider_request_id,
                    "prompt_chars": len(prompt),
                    "response_chars": len(record.response_text),
                    "error_code": record.error_code,
                }
            )

        return {
            "execution_id": execution_id,
            "status": final_status,
            "response_chars": len(record.response_text),
            "speak_text": speak_text,
            "truncated_for_tts": speak_text is None and bool(record.response_text),
            "error_code": record.error_code,
            "usage": record.usage.model_dump(mode="json") if record.usage else None,
            "model": record.model_effective or record.model_requested,
            "provider_run_id": record.provider_run_id,
        }

    def _compose_prompt(
        self,
        prompt: str,
        context_pack: Any | None = None,
        graph_context_pack: Any | None = None,
        web_context_pack: Any | None = None,
        visual_context_pack: Any | None = None,
    ) -> str:
        parts = [prompt]
        if context_pack is not None:
            from jarvis_core.memory.context import MemoryContextBuilder
            from jarvis_memory_contracts.models import ContextPack

            pack = (
                context_pack
                if isinstance(context_pack, ContextPack)
                else ContextPack.model_validate(context_pack)
            )
            if pack.snippets:
                parts.append(MemoryContextBuilder.format_untrusted_block(pack))
        if graph_context_pack is not None:
            from jarvis_core.code_graph.context import GraphContextBuilder
            from jarvis_graph_contracts.models import GraphContextPack

            gpack = (
                graph_context_pack
                if isinstance(graph_context_pack, GraphContextPack)
                else GraphContextPack.model_validate(graph_context_pack)
            )
            if gpack.nodes or gpack.relationships:
                parts.append(GraphContextBuilder.format_untrusted_block(gpack))
        if web_context_pack is not None:
            from jarvis_browser_contracts.models import WebContextPack
            from jarvis_core.browser.context import WebContextBuilder

            wpack = (
                web_context_pack
                if isinstance(web_context_pack, WebContextPack)
                else WebContextPack.model_validate(web_context_pack)
            )
            if wpack.snippets:
                parts.append(WebContextBuilder.format_untrusted_block(wpack))
        if visual_context_pack is not None:
            from jarvis_core.vision.context import VisualContextBuilder
            from jarvis_vision_contracts.models import VisualContextPack

            vpack = (
                visual_context_pack
                if isinstance(visual_context_pack, VisualContextPack)
                else VisualContextPack.model_validate(visual_context_pack)
            )
            block = VisualContextBuilder.format_untrusted_block(vpack)
            if block:
                parts.append(block)
        return "\n\n".join(parts)

    @staticmethod
    def _visual_images_for_adapter(visual_context_pack: Any | None) -> list[dict[str, Any]]:
        if visual_context_pack is None:
            return []
        from jarvis_vision_contracts.models import VisualContextPack

        vpack = (
            visual_context_pack
            if isinstance(visual_context_pack, VisualContextPack)
            else VisualContextPack.model_validate(visual_context_pack)
        )
        if vpack.image is None or not vpack.image.data_base64:
            return []
        return [
            {
                "data": vpack.image.data_base64,
                "mime_type": vpack.image.mime_type,
                "width": vpack.image.width,
                "height": vpack.image.height,
            }
        ]

    async def cancel(self, execution_id: str) -> dict[str, Any]:
        await self.adapter.send({"type": "run.cancel", "execution_id": execution_id})
        rec = self.executions.get(execution_id)
        if rec:
            rec.status = "cancelled"
        return {"execution_id": execution_id, "status": "cancelled"}

    def _ensure_workspace(self, profile_id: str, workspace: Any) -> None:
        import shutil
        from pathlib import Path

        template = Path(self.root) / "services" / "cursor-adapter" / "workspace-templates" / profile_id
        if not template.exists():
            return
        for item in template.rglob("*"):
            rel = item.relative_to(template)
            dest = Path(workspace) / rel
            if item.is_dir():
                dest.mkdir(parents=True, exist_ok=True)
            else:
                dest.parent.mkdir(parents=True, exist_ok=True)
                if not dest.exists():
                    shutil.copy2(item, dest)

    async def _handle_proposal(
        self,
        record: ExecutionRecord,
        profile: AgentProfile,
        state_machine: StateMachine,
        payload: dict[str, Any],
    ) -> None:
        proposal_id = payload["proposal_id"]
        tool_id = payload["tool_id"]
        arguments = payload.get("arguments") or {}
        key = f"{record.provider_request_id}|{record.provider_run_id}|{tool_id}|{argument_hash(arguments)}"
        if key in record.proposal_actions:
            # idempotent: do not re-execute
            await self.adapter.send(
                {
                    "type": "tool.result",
                    "execution_id": record.execution_id,
                    "proposal_id": proposal_id,
                    "ok": True,
                    "result": {"deduplicated": True, "action_id": record.proposal_actions[key]},
                }
            )
            return

        record.tool_calls += 1
        if record.tool_calls > profile.max_tool_calls:
            await self.adapter.send(
                {
                    "type": "tool.result",
                    "execution_id": record.execution_id,
                    "proposal_id": proposal_id,
                    "ok": False,
                    "error_code": "TOOL_LIMIT",
                    "error_message": "max_tool_calls_per_run exceeded",
                }
            )
            await self.cancel(record.execution_id)
            return

        await self._emit(
            record.session_id,
            "ai.tool.proposed",
            {
                "execution_id": record.execution_id,
                "proposal_id": proposal_id,
                "tool_id": tool_id,
                "argument_hash": argument_hash(arguments),
            },
            correlation_id=record.request_id,
        )

        if self.submit_tool is None:
            await self.adapter.send(
                {
                    "type": "tool.result",
                    "execution_id": record.execution_id,
                    "proposal_id": proposal_id,
                    "ok": False,
                    "error_code": "NO_BROKER",
                    "error_message": "tool broker unavailable",
                }
            )
            return

        # Risk hint from registry if possible; default L0 for diagnostics, unknown tools denied by policy.
        risk = RiskLevel.L0
        if tool_id in {
            "audio.stop",
            "window.focus",
            "app.open",
            "audio.volume.set",
        }:
            risk = RiskLevel.L1
        if tool_id in {
            "app.close_safe",
            "diagnostics.require_confirmation",
            "ui.invoke",
            "ui.set_value",
            "ui.select",
            "ui.toggle",
        } or tool_id.startswith("diagnostics.require"):
            risk = RiskLevel.L2

        await state_machine.transition(AssistantState.EXECUTING, reason="tool_proposal")
        result = await self.submit_tool(
            record.session_id,
            tool_id=tool_id,
            arguments=arguments,
            expected_risk=risk,
        )
        action_id = getattr(result, "action_id", None) or new_id("act")
        record.proposal_actions[key] = action_id
        ok = getattr(result, "status", None)
        status_val = ok.value if hasattr(ok, "value") else str(ok)
        success = status_val in {"completed", "partial"}
        sanitized = sanitize_tool_result(getattr(result, "result", None) or {})
        await self.adapter.send(
            {
                "type": "tool.result",
                "execution_id": record.execution_id,
                "proposal_id": proposal_id,
                "ok": success,
                "result": sanitized if success else None,
                "error_code": None if success else (getattr(result, "error_code", None) or status_val),
                "error_message": None if success else (getattr(result, "error_message", None) or status_val),
            }
        )
        await self._emit(
            record.session_id,
            "ai.tool.result",
            {
                "execution_id": record.execution_id,
                "proposal_id": proposal_id,
                "tool_id": tool_id,
                "ok": success,
                "status": status_val,
            },
            correlation_id=record.request_id,
        )
        if state_machine.state == AssistantState.EXECUTING:
            await state_machine.transition(AssistantState.THINKING, reason="tool_result_back")
        if self.db is not None:
            self.db.record_tool_proposal(
                {
                    "proposal_id": proposal_id,
                    "execution_id": record.execution_id,
                    "session_id": record.session_id,
                    "tool_id": tool_id,
                    "argument_hash": argument_hash(arguments),
                    "action_id": action_id,
                    "status": status_val,
                }
            )

    async def _emit(
        self,
        session_id: str,
        event_type: str,
        payload: dict[str, Any],
        correlation_id: str | None = None,
    ) -> None:
        await self.bus.publish(
            EventEnvelope(
                event_type=event_type,
                session_id=session_id,
                correlation_id=correlation_id,
                source="core",
                payload=sanitize_for_provider(payload),
            )
        )
