from __future__ import annotations

import asyncio
import os
from typing import Any

from fastapi import Depends, FastAPI, Header, HTTPException, WebSocket, WebSocketDisconnect
from pydantic import BaseModel, Field

from jarvis_contracts.enums import AssistantState, RiskLevel
from jarvis_contracts.models import EventEnvelope
from jarvis_core.app import AppContext, _developer_session_row


class CreateSessionResponse(BaseModel):
    session_id: str
    token: str
    state: str


class ToolInvokeRequest(BaseModel):
    tool_id: str
    arguments: dict[str, Any] = Field(default_factory=dict)
    expected_risk: RiskLevel
    action_id: str | None = None
    confirmation_id: str | None = None
    user_challenge: str | None = None
    deadline_ms: int = 30_000
    dry_run: bool = False
    idempotency_key: str | None = None


class ConfirmRequest(BaseModel):
    challenge: str
    arguments: dict[str, Any] = Field(default_factory=dict)
    tool_id: str
    expected_risk: RiskLevel
    confirmation_id: str


class AiRequestBody(BaseModel):
    prompt: str = Field(min_length=1, max_length=8000)
    profile_id: str = "general-assistant"


class SelectDeviceBody(BaseModel):
    signature: str | None = None


class SpeakBody(BaseModel):
    text: str = Field(min_length=1, max_length=4000)
    voice_id: str | None = None


class ConversationTextBody(BaseModel):
    text: str = Field(min_length=1, max_length=8000)


class LiveConfirmBody(BaseModel):
    text: str = Field(min_length=1, max_length=500)


class LiveAudioChunkBody(BaseModel):
    pcm_b64: str = Field(min_length=1, max_length=400_000)
    sample_rate_hz: int = Field(default=16_000, ge=8_000, le=48_000)


def create_app(ctx: AppContext | None = None) -> FastAPI:
    ctx = ctx or AppContext.create()
    app = FastAPI(title="Jarvis Core", version="0.1.0")
    app.state.ctx = ctx

    def require_session(
        x_jarvis_session: str = Header(...),
        x_jarvis_token: str = Header(...),
    ) -> str:
        if not ctx.verify_token(x_jarvis_session, x_jarvis_token):
            raise HTTPException(status_code=401, detail="invalid session token")
        if x_jarvis_session not in ctx.sessions:
            # Reconstruct in-memory session for process restart scenarios is out of scope;
            # Phase 1 requires live process session.
            raise HTTPException(status_code=401, detail="session not active in process")
        return x_jarvis_session

    @app.get("/v1/health")
    async def health() -> dict[str, Any]:
        return {
            "status": "ok",
            "bind": "127.0.0.1",
            "components": {
                "api": "up",
                "sqlite": "up",
                "broker": "up",
                "policy": "up",
            },
            "modes": getattr(ctx, "effective_modes", {}),
        }

    @app.post("/v1/sessions", response_model=CreateSessionResponse)
    async def create_session() -> CreateSessionResponse:
        runtime = ctx.create_session()
        return CreateSessionResponse(
            session_id=runtime.session_id,
            token=runtime.token,
            state=runtime.state_machine.state.value,
        )

    @app.get("/v1/sessions/{session_id}/state")
    async def get_state(session_id: str, _: str = Depends(require_session)) -> dict[str, Any]:
        runtime = ctx.get_session(session_id)
        if runtime is None:
            raise HTTPException(status_code=404, detail="session not found")
        return {"session_id": session_id, "state": runtime.state_machine.state.value}

    @app.post("/v1/requests")
    async def submit_request(
        body: ToolInvokeRequest,
        session_id: str = Depends(require_session),
    ) -> dict[str, Any]:
        result = await ctx.submit_tool(
            session_id,
            tool_id=body.tool_id,
            arguments=body.arguments,
            expected_risk=body.expected_risk,
            confirmation_id=body.confirmation_id,
            user_challenge=body.user_challenge,
            action_id=body.action_id,
            deadline_ms=body.deadline_ms,
            dry_run=body.dry_run,
            idempotency_key=body.idempotency_key,
        )
        return result.model_dump(mode="json")

    @app.post("/v1/actions/{action_id}/cancel")
    async def cancel_action(action_id: str, session_id: str = Depends(require_session)) -> dict[str, Any]:
        runtime = ctx.get_session(session_id)
        assert runtime is not None
        state = await runtime.state_machine.cancel(correlation_id=action_id)
        await ctx.bus.publish(
            EventEnvelope(
                event_type="action.cancelled",
                session_id=session_id,
                correlation_id=action_id,
                source="api",
                payload={"action_id": action_id, "state": state.value},
            )
        )
        ctx.db.update_session_state(session_id, state.value)
        return {"action_id": action_id, "state": state.value}

    @app.post("/v1/actions/{action_id}/confirm")
    async def confirm_action(
        action_id: str,
        body: ConfirmRequest,
        session_id: str = Depends(require_session),
    ) -> dict[str, Any]:
        result = await ctx.submit_tool(
            session_id,
            tool_id=body.tool_id,
            arguments=body.arguments,
            expected_risk=body.expected_risk,
            confirmation_id=body.confirmation_id,
            user_challenge=body.challenge,
            action_id=action_id,
        )
        return result.model_dump(mode="json")

    @app.get("/v1/audit/recent")
    async def recent_audit(
        session_id: str = Depends(require_session),
        limit: int = 50,
    ) -> dict[str, Any]:
        return {"events": ctx.db.recent_audit(session_id=session_id, limit=limit)}

    # --- Audio Phase 2 ---
    @app.get("/v1/audio/devices")
    async def audio_devices(session_id: str = Depends(require_session)) -> dict[str, Any]:
        devices = ctx.audio_services["devices"].list_devices()
        await ctx.bus.publish(
            EventEnvelope(
                event_type="audio.device.enumerated",
                session_id=session_id,
                source="api",
                payload={"count": len(devices)},
            )
        )
        return {"devices": [d.model_dump(mode="json") for d in devices]}

    @app.post("/v1/audio/devices/select")
    async def select_device(body: SelectDeviceBody, session_id: str = Depends(require_session)) -> dict[str, Any]:
        runtime = ctx.get_session(session_id)
        assert runtime and runtime.audio
        device = runtime.audio.select_device(body.signature)
        return {"device": device.model_dump(mode="json")}

    @app.get("/v1/audio/config")
    async def audio_config(session_id: str = Depends(require_session)) -> dict[str, Any]:
        runtime = ctx.get_session(session_id)
        assert runtime and runtime.audio
        return {
            "config": runtime.audio.config.model_dump(mode="json"),
            "model_name": runtime.audio.model_name,
            "mode": ctx.audio_services.get("mode"),
        }

    @app.post("/v1/audio/capture/start")
    async def capture_start(session_id: str = Depends(require_session)) -> dict[str, Any]:
        runtime = ctx.get_session(session_id)
        assert runtime and runtime.audio
        result = await runtime.audio.push_to_talk()
        runtime.last_voice_trace = {
            "VOICE": {
                "speech_end_to_first_audio_ms": (result.get("latency") or {}).get("speech_end_to_first_audio_ms"),
                "route": result.get("route"),
                "intent": result.get("intent"),
                "barge_in": result.get("barge_in"),
            },
            "LATENCY": result.get("latency"),
            "STATE": runtime.state_machine.state.value,
            "ROUTING": {"route": result.get("route"), "intent": result.get("intent")},
            "TOOLS": {"requested": (result.get("ai") or {}).get("tool_id") or result.get("tool_id")},
            "MEMORY": {"context_included": None},
            "VISION": {},
        }
        return result

    @app.get("/v1/voice/trace")
    async def voice_trace(session_id: str = Depends(require_session)) -> dict[str, Any]:
        import json as _json

        runtime = ctx.get_session(session_id)
        assert runtime
        latency = getattr(runtime.audio, "last_latency", None) if runtime.audio else None
        audit = ctx.db.recent_audit(session_id=session_id, limit=40)
        tool_events: list[dict[str, Any]] = []
        for e in audit:
            et = str(e.get("event_type", ""))
            if not et.startswith(("ai.tool", "tool.", "policy.")):
                continue
            keys: list[str] = []
            raw = e.get("payload_json")
            if isinstance(raw, str):
                try:
                    keys = list(_json.loads(raw).keys())
                except Exception:
                    keys = []
            tool_events.append({"type": et, "payload_keys": keys})
        return {
            "VOICE": {
                "last_transcript_chars": len(getattr(runtime.audio, "last_transcript", "") or "")
                if runtime.audio
                else 0,
                "noise_floor": getattr(runtime.audio, "noise_floor", None) if runtime.audio else None,
            },
            "ROUTING": {
                "route": (latency or {}).get("route"),
                "intent": (latency or {}).get("intent"),
            },
            "TOOLS": {"recent": tool_events[:10]},
            "LATENCY": latency,
            "MEMORY": {"plane": ctx.effective_modes.get("memory")},
            "VISION": {"mode": ctx.effective_modes.get("vision")},
            "STATE": {
                "assistant": runtime.state_machine.state.value,
                "conversation": getattr(runtime.conversation, "activity", None),
            },
            "modes": ctx.effective_modes,
        }

    @app.get("/v1/capabilities")
    async def capabilities(session_id: str = Depends(require_session)) -> dict[str, Any]:
        from jarvis_core.diagnostics.capability_matrix import build_capability_matrix

        return build_capability_matrix(ctx)

    @app.get("/v1/skills")
    async def skills_list(session_id: str = Depends(require_session)) -> dict[str, Any]:
        if ctx.learning is None:
            return {"skills": []}
        skills = ctx.learning.repository.list_skills(include_disabled=True)
        return {"skills": [s.model_dump(mode="json") for s in skills]}

    @app.get("/v1/skills/{skill_id}")
    async def skills_get(skill_id: str, session_id: str = Depends(require_session)) -> dict[str, Any]:
        if ctx.learning is None:
            raise HTTPException(status_code=404, detail="learning unavailable")
        skill = ctx.learning.repository.get(skill_id)
        if skill is None:
            raise HTTPException(status_code=404, detail="skill not found")
        return skill.model_dump(mode="json")

    @app.post("/v1/skills/teach")
    async def skills_teach(body: dict[str, Any], session_id: str = Depends(require_session)) -> dict[str, Any]:
        if ctx.learning is None:
            raise HTTPException(status_code=503, detail="learning unavailable")
        text = str(body.get("text") or "")
        result = ctx.learning.handle_turn(
            text,
            conversation_session_id=session_id,
            authority_ok=True,
        )
        return result or {"handled": False, "speak_text": "No reconocí una instrucción de aprendizaje."}

    @app.post("/v1/skills/{skill_id}/preview")
    async def skills_preview(skill_id: str, session_id: str = Depends(require_session)) -> dict[str, Any]:
        if ctx.learning is None:
            raise HTTPException(status_code=503, detail="learning unavailable")
        dry = ctx.learning.resolver.dry_run(skill_id)
        if dry is None:
            raise HTTPException(status_code=404, detail="skill not found")
        return dry

    @app.post("/v1/skills/{skill_id}/execute")
    async def skills_execute(skill_id: str, session_id: str = Depends(require_session)) -> dict[str, Any]:
        if ctx.learning is None:
            raise HTTPException(status_code=503, detail="learning unavailable")
        skill = ctx.learning.repository.get(skill_id)
        if skill is None:
            raise HTTPException(status_code=404, detail="skill not found")

        async def _submit(sid: str, **kwargs):
            return await ctx.submit_tool(sid, **kwargs)

        receipt, paused = await ctx.learning.executor.run(
            skill,
            session_id=session_id,
            submit_tool=_submit,
        )
        return {
            "receipt": receipt.model_dump(mode="json"),
            "paused": paused,
            "speak_text": ctx.learning.executor.speak_summary(receipt, skill),
        }

    @app.post("/v1/skills/{skill_id}/modify")
    async def skills_modify(
        skill_id: str, body: dict[str, Any], session_id: str = Depends(require_session)
    ) -> dict[str, Any]:
        if ctx.learning is None:
            raise HTTPException(status_code=503, detail="learning unavailable")
        skill = ctx.learning.repository.get(skill_id)
        if skill is None:
            raise HTTPException(status_code=404, detail="skill not found")
        if not body.get("confirm"):
            return {
                "status": "awaiting_confirmation",
                "speak_text": "Confirma la modificación con confirm=true.",
                "skill_id": skill_id,
            }
        patch_steps = body.get("steps")
        patch_triggers = body.get("trigger_phrases")
        updates: dict[str, Any] = {}
        if patch_steps is not None:
            from jarvis_core.learning.contracts import SkillStep

            updates["steps"] = [SkillStep.model_validate(s) for s in patch_steps]
        if patch_triggers is not None:
            updates["trigger_phrases"] = list(patch_triggers)
        if body.get("name"):
            updates["name"] = str(body["name"])
        updated = skill.model_copy(update=updates)
        saved = ctx.learning.repository.save(updated, confirm=True)
        return {"status": "saved", "skill": saved.model_dump(mode="json")}

    @app.post("/v1/skills/{skill_id}/disable")
    async def skills_disable(skill_id: str, session_id: str = Depends(require_session)) -> dict[str, Any]:
        if ctx.learning is None:
            raise HTTPException(status_code=503, detail="learning unavailable")
        disabled = ctx.learning.repository.disable(skill_id)
        if disabled is None:
            raise HTTPException(status_code=404, detail="skill not found")
        return {"status": "disabled", "skill": disabled.model_dump(mode="json")}

    @app.get("/v1/learning/status")
    async def learning_status(session_id: str = Depends(require_session)) -> dict[str, Any]:
        if ctx.learning is None:
            return {"available": False}
        status = ctx.learning.status()
        status["available"] = True
        return status

    @app.get("/v1/learning/vocabulary")
    async def learning_vocabulary(session_id: str = Depends(require_session)) -> dict[str, Any]:
        if ctx.learning is None:
            return {"aliases": [], "corrections": []}
        return ctx.learning.vocabulary.list_all()

    @app.post("/v1/conversation/wake")
    async def conversation_wake(session_id: str = Depends(require_session)) -> dict[str, Any]:
        runtime = ctx.get_session(session_id)
        assert runtime and runtime.conversation
        if hasattr(runtime.conversation, "activate"):
            return await runtime.conversation.activate(source="api", speak_ack=True)
        return await runtime.conversation.wake_up()

    @app.post("/v1/conversation/turn")
    async def conversation_turn(session_id: str = Depends(require_session)) -> dict[str, Any]:
        runtime = ctx.get_session(session_id)
        assert runtime and runtime.conversation
        live = getattr(runtime.conversation, "_live_voice_session", None)
        if live is not None and getattr(live, "is_active", False):
            raise HTTPException(status_code=409, detail="LIVE_SESSION_ACTIVE")
        return await runtime.conversation.run_turn(source="api")

    @app.post("/v1/conversation/text")
    async def conversation_text(
        body: ConversationTextBody,
        session_id: str = Depends(require_session),
    ) -> dict[str, Any]:
        """Text turn via MultiModelDispatcher — does not capture microphone."""
        runtime = ctx.get_session(session_id)
        assert runtime and runtime.conversation
        conv = runtime.conversation
        from jarvis_state.conversation import ConversationState

        sm = conv.conversation_sm
        if sm is not None and sm.state == ConversationState.DORMANT:
            sm.force(ConversationState.AWAKE, reason="text_wake")
        result = await conv.run_text_turn(body.text)
        if result.get("error_code") == "LIVE_SESSION_ACTIVE":
            raise HTTPException(status_code=409, detail="LIVE_SESSION_ACTIVE")
        if result.get("route") == "sleep" or result.get("slept"):
            await conv.enter_dormant()
            result = {**result, "slept": True, "activity": conv.activity}
        elif sm is not None:
            if sm.can_transition(ConversationState.WAITING_FOLLOWUP):
                sm.transition(ConversationState.WAITING_FOLLOWUP, reason="text_done")
            else:
                sm.force(ConversationState.WAITING_FOLLOWUP, reason="text_done")
        return {**result, "activity": conv.activity}

    @app.post("/v1/conversation/sleep")
    async def conversation_sleep(session_id: str = Depends(require_session)) -> dict[str, Any]:
        runtime = ctx.get_session(session_id)
        assert runtime and runtime.conversation
        live = getattr(runtime.conversation, "_live_voice_session", None)
        if live is not None:
            await live.stop(reason="sleep")
        else:
            await runtime.conversation.enter_dormant()
        if ctx.ai is not None and hasattr(ctx.ai, "clear_session_memory"):
            try:
                ctx.ai.clear_session_memory(session_id)
            except Exception:
                pass
        return {
            "status": "dormant",
            "state": runtime.state_machine.state.value,
            "conversation": getattr(runtime.conversation, "activity", None),
        }

    @app.post("/v1/conversation/live/start")
    async def conversation_live_start(session_id: str = Depends(require_session)) -> dict[str, Any]:
        runtime = ctx.get_session(session_id)
        assert runtime and runtime.conversation
        mm = getattr(runtime.conversation, "_multi_model", None) or {}
        if str(mm.get("backend_kind") or "") != "gemini_live":
            raise HTTPException(status_code=409, detail="live voice requires gemini_live backend")
        try:
            return await ctx.start_live_voice(session_id)
        except RuntimeError as exc:
            detail = str(exc)
            if "microphone" in detail.lower():
                raise HTTPException(status_code=409, detail="MICROPHONE_UNAVAILABLE") from exc
            if "speaker" in detail.lower():
                raise HTTPException(status_code=409, detail="SPEAKER_UNAVAILABLE") from exc
            raise HTTPException(status_code=409, detail=detail) from exc

    @app.post("/v1/conversation/live/stop")
    async def conversation_live_stop(session_id: str = Depends(require_session)) -> dict[str, Any]:
        return await ctx.stop_live_voice(session_id)

    @app.get("/v1/conversation/live/status")
    async def conversation_live_status(session_id: str = Depends(require_session)) -> dict[str, Any]:
        runtime = ctx.get_session(session_id)
        assert runtime and runtime.conversation
        live = getattr(runtime.conversation, "_live_voice_session", None)
        if live is None:
            return {"status": "idle"}
        return live.status()

    @app.post("/v1/conversation/live/confirm")
    async def conversation_live_confirm(
        body: LiveConfirmBody,
        session_id: str = Depends(require_session),
    ) -> dict[str, Any]:
        runtime = ctx.get_session(session_id)
        assert runtime and runtime.conversation
        live = getattr(runtime.conversation, "_live_voice_session", None)
        if live is None:
            raise HTTPException(status_code=409, detail="live session not started")
        return await live.provide_confirmation(body.text)

    def _live_audio_backend(runtime: Any) -> Any:
        mm = getattr(runtime.conversation, "_multi_model", None) or {}
        backend = mm.get("realtime_backend")
        if getattr(backend, "kind", None) != "gemini_live":
            return None
        return backend

    @app.post("/v1/diagnostics/live-audio/start")
    async def live_audio_start(session_id: str = Depends(require_session)) -> dict[str, Any]:
        """Diagnostic PCM harness — not the product PTT path."""
        runtime = ctx.get_session(session_id)
        assert runtime and runtime.conversation
        backend = _live_audio_backend(runtime)
        if backend is None:
            raise HTTPException(status_code=409, detail="live audio requires gemini_live backend")
        from jarvis_ai_contracts.realtime import BoundedRealtimeContext
        from jarvis_core.ai.realtime.audio_bridge import LiveAudioHarness

        prev = getattr(runtime.conversation, "_live_audio_harness", None)
        if prev is not None and hasattr(prev, "close"):
            try:
                await prev.close()
            except Exception:
                pass
        harness = LiveAudioHarness(backend=backend)
        result = await harness.start(
            session_id=session_id,
            context=BoundedRealtimeContext(session_id=session_id, included=["identity"]),
        )
        runtime.conversation._live_audio_harness = harness  # type: ignore[attr-defined]
        return {"status": result.get("status"), "kind": getattr(backend, "kind", None)}

    @app.post("/v1/diagnostics/live-audio/chunk")
    async def live_audio_chunk(
        body: LiveAudioChunkBody,
        session_id: str = Depends(require_session),
    ) -> dict[str, Any]:
        import base64

        runtime = ctx.get_session(session_id)
        assert runtime and runtime.conversation
        harness = getattr(runtime.conversation, "_live_audio_harness", None)
        if harness is None:
            raise HTTPException(status_code=409, detail="live audio session not started")
        try:
            pcm = base64.b64decode(body.pcm_b64)
        except Exception:
            raise HTTPException(status_code=400, detail="invalid pcm_b64")
        await harness.send_chunk(pcm, sample_rate_hz=body.sample_rate_hz)
        return harness.status()

    @app.post("/v1/diagnostics/live-audio/interrupt")
    async def live_audio_interrupt(session_id: str = Depends(require_session)) -> dict[str, Any]:
        runtime = ctx.get_session(session_id)
        assert runtime and runtime.conversation
        harness = getattr(runtime.conversation, "_live_audio_harness", None)
        if harness is None:
            raise HTTPException(status_code=409, detail="live audio session not started")
        await harness.interrupt()
        return harness.status()

    @app.post("/v1/diagnostics/live-audio/close")
    async def live_audio_close(session_id: str = Depends(require_session)) -> dict[str, Any]:
        runtime = ctx.get_session(session_id)
        assert runtime and runtime.conversation
        harness = getattr(runtime.conversation, "_live_audio_harness", None)
        if harness is None:
            raise HTTPException(status_code=409, detail="live audio session not started")
        await harness.close()
        status = harness.status()
        runtime.conversation._live_audio_harness = None  # type: ignore[attr-defined]
        return status

    @app.get("/v1/diagnostics/live-audio/status")
    async def live_audio_status(session_id: str = Depends(require_session)) -> dict[str, Any]:
        runtime = ctx.get_session(session_id)
        assert runtime and runtime.conversation
        harness = getattr(runtime.conversation, "_live_audio_harness", None)
        if harness is None:
            return {"status": "idle"}
        return {"status": "active", **harness.status()}

    @app.get("/v1/conversation/status")
    async def conversation_status(session_id: str = Depends(require_session)) -> dict[str, Any]:
        from jarvis_core.diagnostics.capability_registry import build_capability_registry

        runtime = ctx.get_session(session_id)
        assert runtime
        conv = runtime.conversation
        caps = build_capability_registry(ctx)
        return {
            "STATE": {
                "assistant": runtime.state_machine.state.value,
                "conversation": getattr(conv, "activity", None),
                "public": getattr(getattr(conv, "conversation_sm", None), "to_public", lambda: {})(),
            },
            "ROUTING": getattr(conv, "last_routing", None) or {},
            "MODEL": {"profile": (getattr(conv, "last_routing", None) or {}).get("profile_id")},
            "TOOLS": {
                "last_tool_id": (getattr(conv, "last_routing", None) or {}).get("tool_id"),
                "implemented_count": len(caps.implemented_ids()),
            },
            "MEMORY": {
                "plane": ctx.effective_modes.get("memory"),
                "included": (getattr(conv, "last_context", None) or {}).get("included"),
            },
            "WEB": {"plane": ctx.effective_modes.get("browser")},
            "VISION": {"plane": ctx.effective_modes.get("vision")},
            "LATENCY": getattr(runtime.audio, "last_latency", None) if runtime.audio else None,
            "LEARNING": (
                {
                    "match": (getattr(conv, "last_routing", None) or {}).get("skill_id")
                    or (getattr(conv, "last_routing", None) or {}).get("route"),
                    "skill": (getattr(conv, "last_routing", None) or {}).get("skill_id"),
                    "source": (getattr(conv, "last_routing", None) or {}).get("reason_code"),
                    "confidence": (getattr(conv, "last_routing", None) or {}).get("confidence"),
                    "teach_active": bool(ctx.learning and ctx.learning.teach.is_active())
                    if getattr(ctx, "learning", None)
                    else False,
                }
            ),
            "warning": caps.warning_code(),
        }

    @app.get("/v1/conversation/metrics")
    async def conversation_metrics(session_id: str = Depends(require_session)) -> dict[str, Any]:
        runtime = ctx.get_session(session_id)
        assert runtime
        latency = getattr(runtime.audio, "last_latency", None) if runtime.audio else None
        metrics = ctx.db.recent_audio_metrics(session_id=session_id, limit=40)
        return {
            "LATENCY": latency,
            "audio_metrics": metrics,
            "speech_end_to_first_audio_ms": (latency or {}).get("speech_end_to_first_audio_ms"),
            "total_turn_latency_ms": (latency or {}).get("total_turn_latency_ms"),
        }

    @app.get("/v1/conversation/routing-last")
    async def conversation_routing_last(session_id: str = Depends(require_session)) -> dict[str, Any]:
        runtime = ctx.get_session(session_id)
        assert runtime and runtime.conversation
        return {"ROUTING": runtime.conversation.last_routing or {}}

    @app.get("/v1/conversation/context-last")
    async def conversation_context_last(session_id: str = Depends(require_session)) -> dict[str, Any]:
        runtime = ctx.get_session(session_id)
        assert runtime and runtime.conversation
        return {"CONTEXT": runtime.conversation.last_context or {}}

    @app.get("/v1/conversation/persona")
    async def conversation_persona(session_id: str = Depends(require_session)) -> dict[str, Any]:
        _ = session_id
        persona = ctx.persona
        if persona is None:
            return {"persona": None}
        return {
            "persona": {
                "assistant_name": getattr(persona, "assistant_name", None),
                "primary_language": getattr(persona, "primary_language", None),
                "formality": getattr(persona, "formality", None),
                "default_verbosity": getattr(persona, "default_verbosity", None),
                "personality_version": getattr(persona, "personality_version", None),
                "interruption_style": getattr(persona, "interruption_style", None),
            }
        }

    @app.get("/v1/runtime/status")
    async def runtime_status() -> dict[str, Any]:
        from jarvis_core.diagnostics.capability_registry import build_capability_registry
        from jarvis_core.diagnostics.runtime_mode import resolve_startup_mode

        caps = build_capability_registry(ctx)
        modes = dict(ctx.effective_modes or {})
        wake_mode = os.environ.get("JARVIS_WAKE_MODE", "push_to_talk")
        wake_kind = "fake" if wake_mode == "fake" else ("push_to_talk" if wake_mode in {"push_to_talk", "ptt", ""} else wake_mode)
        # Present Wake like other columns: real gesture backend vs fake.
        wake_display = "fake" if wake_kind == "fake" else "push_to_talk"
        startup = resolve_startup_mode(ctx)
        table = {
            "AI": modes.get("cursor") or modes.get("ai") or ("simulated" if ctx.ai is None else "real"),
            "Windows": modes.get("windows", "unknown"),
            "Audio": modes.get("audio", "unknown"),
            "Memory": modes.get("memory", "unknown"),
            "Graphify": modes.get("graph", "unknown"),
            "Browser": modes.get("browser", "unknown"),
            "Vision": modes.get("vision", "unknown"),
            "Wake": wake_display,
        }
        warning = caps.warning_code()
        return {
            "backends": table,
            "modes": modes,
            "startup_mode": startup,
            "warning": warning,
            "INTERACTIVE_RUNTIME_HAS_FAKE_BACKENDS": warning == "INTERACTIVE_RUNTIME_HAS_FAKE_BACKENDS",
            "capabilities": caps.list_public()[:30],
        }

    @app.post("/v1/audio/capture/cancel")
    async def capture_cancel(session_id: str = Depends(require_session)) -> dict[str, Any]:
        runtime = ctx.get_session(session_id)
        assert runtime and runtime.audio
        await runtime.audio.cancel()
        return {"status": "cancelled", "state": runtime.state_machine.state.value}

    @app.get("/v1/audio/voices")
    async def audio_voices(session_id: str = Depends(require_session)) -> dict[str, Any]:
        return {"voices": ctx.audio_services["speech"].list_voices()}

    @app.post("/v1/audio/speak")
    async def audio_speak(body: SpeakBody, session_id: str = Depends(require_session)) -> dict[str, Any]:
        from jarvis_audio_contracts.models import SpeechRequest
        from jarvis_contracts.ids import new_id

        runtime = ctx.get_session(session_id)
        assert runtime
        req = SpeechRequest(
            text=body.text,
            voice_id=body.voice_id,
            session_id=session_id,
            request_id=new_id("req"),
        )
        result = await ctx.audio_services["speech"].speak(req)
        return result.model_dump(mode="json")

    @app.post("/v1/audio/speak/stop")
    async def audio_speak_stop(session_id: str = Depends(require_session)) -> dict[str, Any]:
        await ctx.audio_services["speech"].stop()
        runtime = ctx.get_session(session_id)
        if runtime and runtime.audio:
            await runtime.audio.cancel()
        return {"stopped": True}

    @app.get("/v1/audio/models")
    async def audio_models(session_id: str = Depends(require_session)) -> dict[str, Any]:
        return {"models": ctx.audio_services["models"].list_models()}

    class ModelNameBody(BaseModel):
        name: str

    @app.post("/v1/audio/models/install")
    async def models_install(body: ModelNameBody, session_id: str = Depends(require_session)) -> dict[str, Any]:
        result = ctx.audio_services["models"].install(body.name)
        await ctx.bus.publish(
            EventEnvelope(
                event_type="audio.model.installed",
                session_id=session_id,
                source="api",
                payload={"name": body.name, "verified": result.get("verified")},
            )
        )
        return result

    @app.post("/v1/audio/models/verify")
    async def models_verify(body: ModelNameBody, session_id: str = Depends(require_session)) -> dict[str, Any]:
        result = ctx.audio_services["models"].verify(body.name)
        await ctx.bus.publish(
            EventEnvelope(
                event_type="audio.model.verified",
                session_id=session_id,
                source="api",
                payload={"name": body.name, "verified": result.get("verified")},
            )
        )
        return result

    # --- AI Phase 3 ---
    @app.get("/v1/ai/status")
    async def ai_status(session_id: str = Depends(require_session)) -> dict[str, Any]:
        if ctx.ai is None:
            return {"available": False, "mode": "none"}
        await ctx.ai.adapter.start()
        return await ctx.ai.status()

    @app.get("/v1/ai/models")
    async def ai_models(session_id: str = Depends(require_session), refresh: bool = False) -> dict[str, Any]:
        if ctx.ai is None:
            return {"models": [], "router_available": False}
        await ctx.ai.adapter.start()
        return await ctx.ai.refresh_models(force=refresh)

    @app.get("/v1/ai/profiles")
    async def ai_profiles(session_id: str = Depends(require_session)) -> dict[str, Any]:
        from jarvis_core.ai.profiles import all_profiles

        return {"profiles": [p.model_dump(mode="json") for p in all_profiles().values()]}

    @app.post("/v1/ai/requests")
    async def ai_requests(payload: AiRequestBody, session_id: str = Depends(require_session)) -> dict[str, Any]:
        """Legacy/diagnostic AI entry — prefers ConversationRuntime path when available.

        Marked as diagnostics-facing: does not activate wake/DORMANT, but uses IntentRouter
        + AiRequestContextBuilder via audio.ai_ask when the session was created with Phase 10 wiring.
        """
        if ctx.ai is None:
            raise HTTPException(status_code=503, detail="ai unavailable")
        runtime = ctx.get_session(session_id)
        assert runtime
        await ctx.ai.adapter.start()
        # Prefer the conversational ai_ask closure (router + selective context).
        if runtime.audio is not None and getattr(runtime.audio, "ai_ask", None) is not None:
            result = await runtime.audio.ai_ask(payload.prompt)
            if isinstance(result, dict):
                result = {**result, "entry": "conversation_ai_ask", "legacy_endpoint": True}
        else:
            result = await ctx.ai.ask(
                session_id=session_id,
                state_machine=runtime.state_machine,
                prompt=payload.prompt,
                profile_id=payload.profile_id,
            )
            if isinstance(result, dict):
                result = {**result, "entry": "raw_ai_ask", "legacy_endpoint": True}
        # Optional TTS for non-voice clients
        if result.get("speak_text"):
            from jarvis_audio_contracts.models import SpeechRequest
            from jarvis_contracts.ids import new_id as _nid

            if runtime.state_machine.state == AssistantState.THINKING:
                await runtime.state_machine.transition(AssistantState.SPEAKING, reason="ai_api_tts")
            await ctx.audio_services["speech"].speak(
                SpeechRequest(
                    text=result["speak_text"],
                    session_id=session_id,
                    request_id=_nid("req"),
                )
            )
            if runtime.state_machine.state == AssistantState.SPEAKING:
                await runtime.state_machine.transition(AssistantState.IDLE, reason="ai_api_done")
        elif runtime.state_machine.state == AssistantState.THINKING:
            await runtime.state_machine.transition(AssistantState.IDLE, reason="ai_api_no_tts")
        return result

    @app.post("/v1/ai/executions/{execution_id}/cancel")
    async def ai_cancel(execution_id: str, session_id: str = Depends(require_session)) -> dict[str, Any]:
        if ctx.ai is None:
            raise HTTPException(status_code=503, detail="ai unavailable")
        return await ctx.ai.cancel(execution_id)

    @app.get("/v1/ai/usage")
    async def ai_usage(session_id: str = Depends(require_session)) -> dict[str, Any]:
        return {"usage": ctx.db.provider_usage_summary(session_id)}

    # --- Windows Phase 4 (wrappers → ToolBroker; never bypass policy) ---
    @app.get("/v1/windows/status")
    async def windows_status(session_id: str = Depends(require_session)) -> dict[str, Any]:
        if ctx.windows is None:
            return {"available": False}
        return await ctx.windows.status()

    @app.get("/v1/windows/apps")
    async def windows_apps(session_id: str = Depends(require_session)) -> dict[str, Any]:
        assert ctx.windows is not None
        return await ctx.windows.list_apps()

    @app.get("/v1/windows/windows")
    async def windows_list(session_id: str = Depends(require_session)) -> dict[str, Any]:
        result = await ctx.submit_tool(
            session_id, tool_id="window.list", arguments={}, expected_risk=RiskLevel.L0
        )
        return result.model_dump(mode="json")

    @app.get("/v1/windows/active")
    async def windows_active(session_id: str = Depends(require_session)) -> dict[str, Any]:
        result = await ctx.submit_tool(
            session_id, tool_id="window.active", arguments={}, expected_risk=RiskLevel.L0
        )
        return result.model_dump(mode="json")

    class OpenAppBody(BaseModel):
        executable_id: str
        args: list[str] = Field(default_factory=list)

    @app.post("/v1/windows/apps/open")
    async def windows_open(body: OpenAppBody, session_id: str = Depends(require_session)) -> dict[str, Any]:
        result = await ctx.submit_tool(
            session_id,
            tool_id="app.open",
            arguments={"executable_id": body.executable_id, "args": body.args},
            expected_risk=RiskLevel.L1,
        )
        return result.model_dump(mode="json")

    class FocusBody(BaseModel):
        expected_title: str | None = None

    @app.post("/v1/windows/windows/{window_id}/focus")
    async def windows_focus(
        window_id: str, body: FocusBody, session_id: str = Depends(require_session)
    ) -> dict[str, Any]:
        args: dict[str, Any] = {"window_id": window_id}
        if body.expected_title:
            args["expected_title"] = body.expected_title
        result = await ctx.submit_tool(
            session_id, tool_id="window.focus", arguments=args, expected_risk=RiskLevel.L1
        )
        return result.model_dump(mode="json")

    class CloseBody(BaseModel):
        kind: str = "window_id"
        window_id: str | None = None
        executable_id: str | None = None

    @app.post("/v1/windows/apps/close-safe")
    async def windows_close(body: CloseBody, session_id: str = Depends(require_session)) -> dict[str, Any]:
        target: dict[str, Any] = {"kind": body.kind}
        if body.window_id:
            target["window_id"] = body.window_id
        if body.executable_id:
            target["executable_id"] = body.executable_id
        result = await ctx.submit_tool(
            session_id,
            tool_id="app.close_safe",
            arguments={"target": target},
            expected_risk=RiskLevel.L2,
        )
        return result.model_dump(mode="json")

    @app.get("/v1/windows/volume")
    async def windows_volume_get(session_id: str = Depends(require_session)) -> dict[str, Any]:
        result = await ctx.submit_tool(
            session_id, tool_id="audio.volume.get", arguments={}, expected_risk=RiskLevel.L0
        )
        return result.model_dump(mode="json")

    class VolumeSetBody(BaseModel):
        level: int = Field(ge=0, le=100)
        muted: bool | None = None

    @app.post("/v1/windows/volume")
    async def windows_volume_set(
        body: VolumeSetBody, session_id: str = Depends(require_session)
    ) -> dict[str, Any]:
        args: dict[str, Any] = {"level": body.level}
        if body.muted is not None:
            args["muted"] = body.muted
        result = await ctx.submit_tool(
            session_id, tool_id="audio.volume.set", arguments=args, expected_risk=RiskLevel.L1
        )
        return result.model_dump(mode="json")

    @app.get("/v1/windows/windows/{window_id}/uia")
    async def windows_uia(
        window_id: str, session_id: str = Depends(require_session), max_depth: int = 4
    ) -> dict[str, Any]:
        result = await ctx.submit_tool(
            session_id,
            tool_id="ui.inspect",
            arguments={"window_id": window_id, "max_depth": max_depth},
            expected_risk=RiskLevel.L0,
        )
        return result.model_dump(mode="json")

    # --- Phase 12: desktop action plans + grounding ---
    @app.post("/v1/windows/actions/plan")
    async def windows_actions_plan(body: dict[str, Any], session_id: str = Depends(require_session)) -> dict[str, Any]:
        del session_id
        text = str(body.get("text") or body.get("utterance") or "")
        if ctx.desktop_planner is None:
            return {"error_code": "desktop_planner_unavailable"}
        plan = ctx.desktop_planner.try_plan(text)
        if plan is None:
            return {"plan": None, "status": "no_match"}
        return {"plan": plan.to_dict(), "status": plan.status}

    @app.post("/v1/windows/actions/{plan_id}/execute")
    async def windows_actions_execute(plan_id: str, session_id: str = Depends(require_session)) -> dict[str, Any]:
        if ctx.desktop_planner is None or ctx.windows is None:
            return {"error_code": "desktop_planner_unavailable"}
        plan = ctx.desktop_planner.get(plan_id)
        if plan is None:
            return {"error_code": "plan_not_found", "plan_id": plan_id}
        risk_map = getattr(ctx.registry, "risk_map", lambda: {})()

        async def _submit(sid: str, **kwargs):
            return await ctx.submit_tool(sid, **kwargs)

        async def _resolve_window_id(app_id: str | None) -> str | None:
            if not app_id:
                return None
            listed = await ctx.windows.list_windows({})
            for w in listed.get("windows") or []:
                if w.get("executable_id") == app_id:
                    return w.get("window_id")
            opened = await ctx.submit_tool(
                session_id,
                tool_id="app.open",
                arguments={"executable_id": app_id},
                expected_risk=risk_map.get("app.open") or RiskLevel.L1,
            )
            payload = getattr(opened, "result", None) or {}
            return payload.get("window_id") if isinstance(payload, dict) else None

        return await ctx.desktop_planner.execute(
            plan,
            session_id=session_id,
            submit_tool=_submit,
            resolve_window_id=_resolve_window_id,
            risk_map=risk_map,
        )

    @app.get("/v1/windows/actions/{plan_id}")
    async def windows_actions_get(plan_id: str, session_id: str = Depends(require_session)) -> dict[str, Any]:
        del session_id
        if ctx.desktop_planner is None:
            return {"error_code": "desktop_planner_unavailable"}
        plan = ctx.desktop_planner.get(plan_id)
        if plan is None:
            return {"error_code": "plan_not_found", "plan_id": plan_id}
        return {"plan": plan.to_dict()}

    @app.post("/v1/windows/ground")
    async def windows_ground(body: dict[str, Any], session_id: str = Depends(require_session)) -> dict[str, Any]:
        """Correlate a VisualObservation / referenced_name against UIA — never accepts coordinates as action."""
        del session_id
        if any(k in body for k in ("x", "y", "coords", "coordinates", "click_point")):
            return {
                "error_code": "ACTION_NOT_ALLOWED",
                "message": "coordinates are never accepted as desktop action input",
            }
        referenced = body.get("referenced_name") or body.get("text")
        window_id = body.get("window_id")
        vision = getattr(ctx, "vision", None)
        grounded = None
        if vision is not None and hasattr(vision, "grounding"):
            try:
                grounded = await vision.grounding.ground(
                    referenced_name=referenced,
                    window_id=window_id,
                    observation=body.get("observation"),
                )
            except Exception as exc:  # noqa: BLE001
                return {"error_code": "grounding_failed", "message": str(exc)}
        elif vision is not None and hasattr(vision, "ground"):
            try:
                grounded = await vision.ground(body)
            except Exception as exc:  # noqa: BLE001
                return {"error_code": "grounding_failed", "message": str(exc)}
        else:
            # Fallback: store / return unresolved reference context only
            grounded = {
                "grounded": False,
                "referenced_name": referenced,
                "window_id": window_id,
                "message": "VisualGroundingService unavailable; UIA-only resolve via /uia endpoints",
            }
        if ctx.desktop_refs is not None and isinstance(grounded, dict):
            if grounded.get("element_ref"):
                ctx.desktop_refs.remember_grounded([grounded])
                ctx.desktop_refs.remember_resolved(grounded.get("element_ref"))
            if window_id:
                ctx.desktop_refs.remember_window(window_id, body.get("application_id"))
        if hasattr(grounded, "model_dump"):
            return grounded.model_dump(mode="json")
        return grounded if isinstance(grounded, dict) else {"result": grounded}

    @app.get("/v1/windows/desktop-capabilities")
    async def windows_desktop_capabilities(session_id: str = Depends(require_session)) -> dict[str, Any]:
        del session_id
        from jarvis_core.diagnostics.capability_registry import build_capability_registry

        return build_capability_registry(ctx).desktop_capabilities()

    # --- Memory Phase 5 (wrappers → ToolBroker) ---
    @app.get("/v1/memory/status")
    async def memory_status(session_id: str = Depends(require_session)) -> dict[str, Any]:
        if ctx.memory is None:
            return {"available": False}
        return await ctx.memory.status()

    @app.post("/v1/memory/search")
    async def memory_search(body: dict[str, Any], session_id: str = Depends(require_session)) -> dict[str, Any]:
        result = await ctx.submit_tool(
            session_id, tool_id="obsidian.search", arguments=body, expected_risk=RiskLevel.L0
        )
        return result.model_dump(mode="json")

    @app.get("/v1/memory/notes/{note_id}")
    async def memory_read(note_id: str, session_id: str = Depends(require_session), include_body: bool = False) -> dict[str, Any]:
        result = await ctx.submit_tool(
            session_id,
            tool_id="obsidian.note.read",
            arguments={"note_id": note_id, "include_body": include_body},
            expected_risk=RiskLevel.L0,
        )
        return result.model_dump(mode="json")

    @app.post("/v1/memory/proposals")
    async def memory_propose(body: dict[str, Any], session_id: str = Depends(require_session)) -> dict[str, Any]:
        result = await ctx.submit_tool(
            session_id, tool_id="obsidian.note.propose", arguments=body, expected_risk=RiskLevel.L0
        )
        return result.model_dump(mode="json")

    @app.post("/v1/memory/proposals/{proposal_id}/confirm")
    async def memory_confirm(proposal_id: str, session_id: str = Depends(require_session)) -> dict[str, Any]:
        result = await ctx.submit_tool(
            session_id,
            tool_id="obsidian.note.upsert",
            arguments={"proposal_id": proposal_id},
            expected_risk=RiskLevel.L2,
        )
        return result.model_dump(mode="json")

    @app.post("/v1/memory/proposals/{proposal_id}/reject")
    async def memory_reject(proposal_id: str, session_id: str = Depends(require_session)) -> dict[str, Any]:
        if ctx.memory and proposal_id in ctx.memory.proposals:
            ctx.memory.proposals.pop(proposal_id, None)
            return {"rejected": True, "proposal_id": proposal_id}
        return {"rejected": False, "proposal_id": proposal_id}

    @app.post("/v1/memory/actions/{action_id}/undo")
    async def memory_undo(action_id: str, session_id: str = Depends(require_session)) -> dict[str, Any]:
        result = await ctx.submit_tool(
            session_id,
            tool_id="action.undo",
            arguments={"action_id": action_id},
            expected_risk=RiskLevel.L2,
        )
        return result.model_dump(mode="json")

    @app.post("/v1/memory/index/rebuild")
    async def memory_index_rebuild(session_id: str = Depends(require_session)) -> dict[str, Any]:
        assert ctx.memory is not None
        return await ctx.memory.rebuild_index()

    @app.get("/v1/memory/index/status")
    async def memory_index_status(session_id: str = Depends(require_session)) -> dict[str, Any]:
        assert ctx.memory is not None
        st = await ctx.memory.status()
        return st.get("index") or {}

    @app.post("/v1/memory/notes/{note_id}/open")
    async def memory_open(note_id: str, session_id: str = Depends(require_session)) -> dict[str, Any]:
        result = await ctx.submit_tool(
            session_id,
            tool_id="obsidian.note.open",
            arguments={"note_id": note_id},
            expected_risk=RiskLevel.L1,
        )
        return result.model_dump(mode="json")

    @app.post("/v1/memory/init")
    async def memory_init(session_id: str = Depends(require_session)) -> dict[str, Any]:
        assert ctx.memory is not None
        return await ctx.memory.init_vault()

    @app.get("/v1/obsidian/status")
    async def obsidian_status(session_id: str = Depends(require_session)) -> dict[str, Any]:
        from jarvis_obsidian.ux.status import detect_obsidian_status
        from jarvis_obsidian.vault import VaultLocator

        loc = VaultLocator.from_env()
        return detect_obsidian_status(loc.root)

    @app.websocket("/v1/sessions/{session_id}/events")
    async def session_events(websocket: WebSocket, session_id: str) -> None:
        token = websocket.query_params.get("token")
        if not token or not ctx.verify_token(session_id, token):
            await websocket.close(code=4401)
            return
        await websocket.accept()
        queue: asyncio.Queue[EventEnvelope] = asyncio.Queue()

        async def handler(event: EventEnvelope) -> None:
            if event.session_id == session_id:
                await queue.put(event)

        ctx.bus.subscribe(None, handler)
        try:
            while True:
                event = await queue.get()
                await websocket.send_json(event.model_dump(mode="json"))
        except WebSocketDisconnect:
            return

    # --- Graph Intelligence Phase 6 ---
    @app.get("/v1/graph/status")
    async def graph_status(session_id: str = Depends(require_session)) -> dict[str, Any]:
        if ctx.code_graph is None:
            return {"available": False}
        return await ctx.code_graph.status()

    @app.get("/v1/graph/projects")
    async def graph_projects(session_id: str = Depends(require_session)) -> dict[str, Any]:
        if ctx.code_graph is None:
            return {"projects": []}
        return {"projects": ctx.code_graph.list_projects()}

    @app.get("/v1/graph/projects/{project_id}")
    async def graph_project(project_id: str, session_id: str = Depends(require_session)) -> dict[str, Any]:
        result = await ctx.submit_tool(
            session_id,
            tool_id="graphify.query",
            arguments={"repo_id": project_id, "operation": "status"},
            expected_risk=RiskLevel.L0,
        )
        return result.model_dump(mode="json")

    @app.post("/v1/graph/projects/{project_id}/query")
    async def graph_query(
        project_id: str, body: dict[str, Any], session_id: str = Depends(require_session)
    ) -> dict[str, Any]:
        args = dict(body)
        args["repo_id"] = project_id
        args.setdefault("operation", "query")
        result = await ctx.submit_tool(
            session_id, tool_id="graphify.query", arguments=args, expected_risk=RiskLevel.L0
        )
        return result.model_dump(mode="json")

    @app.post("/v1/graph/projects/{project_id}/path")
    async def graph_path(
        project_id: str, body: dict[str, Any], session_id: str = Depends(require_session)
    ) -> dict[str, Any]:
        args = {
            "repo_id": project_id,
            "operation": "path",
            "query": body.get("query") or body.get("source"),
            "target": body.get("target"),
            "allow_stale": body.get("allow_stale", False),
            "undirected": body.get("undirected", True),
            "include_inferred": body.get("include_inferred", True),
        }
        result = await ctx.submit_tool(
            session_id, tool_id="graphify.query", arguments=args, expected_risk=RiskLevel.L0
        )
        return result.model_dump(mode="json")

    @app.get("/v1/graph/projects/{project_id}/nodes/{node_id}")
    async def graph_node(
        project_id: str, node_id: str, session_id: str = Depends(require_session)
    ) -> dict[str, Any]:
        result = await ctx.submit_tool(
            session_id,
            tool_id="graphify.query",
            arguments={"repo_id": project_id, "operation": "explain", "query": node_id},
            expected_risk=RiskLevel.L0,
        )
        return result.model_dump(mode="json")

    @app.get("/v1/graph/runtime")
    async def graph_runtime(session_id: str = Depends(require_session)) -> dict[str, Any]:
        if ctx.code_graph is None:
            return {"available": False}
        return await ctx.code_graph.runtime_status()

    @app.post("/v1/graph/projects/{project_id}/build")
    async def graph_build(
        project_id: str, session_id: str = Depends(require_session), force: bool = False
    ) -> dict[str, Any]:
        if ctx.code_graph is None:
            return {"ok": False, "error": "unavailable"}
        return {"ok": True, "manifest": await ctx.code_graph.build(project_id, force=force)}

    # --- Developer Mode Phase 7 ---
    def _require_developer() -> Any:
        if ctx.developer is None:
            raise HTTPException(status_code=503, detail="developer mode unavailable")
        return ctx.developer

    def _deny_arbitrary_inputs(body: dict[str, Any]) -> None:
        for banned in (
            "repo_path",
            "command",
            "shell",
            "cwd",
            "argv",
            "executable_path",
            "channel",
            "user_data_dir",
            "js",
            "headers",
            "proxy",
            "storage_state",
            "hwnd",
            "x",
            "y",
            "coordinates",
            "region",
            "monitor",
            "screen",
            "capture_path",
            "output_path",
            "backend",
        ):
            if banned in body:
                raise HTTPException(status_code=400, detail=f"{banned} is not allowed")

    def _session_public(session: Any) -> dict[str, Any]:
        plan = session.change_plan
        grant = session.scope_grant
        return {
            "session_id": session.session_id,
            "project_id": session.project_id,
            "status": session.status.value,
            "base_commit": session.base_commit,
            "base_branch": session.base_branch,
            "worktree_branch": session.worktree_branch,
            "change_plan_id": session.change_plan_id,
            "plan_hash": plan.plan_hash if plan else None,
            "confirmation_id": grant.confirmation_id if grant else None,
            "candidate_id": session.candidate_change_set_id,
            "source_dirty": session.source_dirty,
            "last_error": session.last_error,
            "created_at": session.created_at.isoformat() if session.created_at else None,
            "expires_at": session.expires_at.isoformat() if session.expires_at else None,
        }

    @app.get("/v1/developer/status")
    async def developer_status(session_id: str = Depends(require_session)) -> dict[str, Any]:
        dev = _require_developer()
        return {"available": True, **dev.status()}

    @app.get("/v1/developer/projects")
    async def developer_projects(session_id: str = Depends(require_session)) -> dict[str, Any]:
        dev = _require_developer()
        return {"projects": dev.list_projects()}

    @app.get("/v1/developer/sessions")
    async def developer_sessions(
        session_id: str = Depends(require_session), limit: int = 50
    ) -> dict[str, Any]:
        dev = _require_developer()
        live = [_session_public(s) for s in dev.list_sessions()]
        stored = ctx.db.list_developer_sessions(limit=limit)
        return {"sessions": live, "stored": stored}

    @app.get("/v1/developer/sessions/{dev_session_id}")
    async def developer_session_get(
        dev_session_id: str, session_id: str = Depends(require_session)
    ) -> dict[str, Any]:
        from jarvis_developer_contracts.errors import DeveloperError

        dev = _require_developer()
        try:
            session = dev.get_session(dev_session_id)
        except DeveloperError as exc:
            row = ctx.db.get_developer_session(dev_session_id)
            if row:
                return {"session": row, "live": False}
            raise HTTPException(status_code=404, detail={"error": exc.code.value, "message": exc.message}) from exc
        plan = session.change_plan
        return {
            "live": True,
            "session": _session_public(session),
            "change_plan": plan.model_dump(mode="json") if plan else None,
            "grant": session.scope_grant.model_dump(mode="json") if session.scope_grant else None,
        }

    @app.post("/v1/developer/plan")
    async def developer_plan(
        body: dict[str, Any], session_id: str = Depends(require_session)
    ) -> dict[str, Any]:
        _deny_arbitrary_inputs(body)
        args = {
            "project_id": body.get("project_id"),
            "request": body.get("request"),
        }
        if body.get("planner_model"):
            args["planner_model"] = body.get("planner_model")
        result = await ctx.submit_tool(
            session_id,
            tool_id="developer.plan.request",
            arguments=args,
            expected_risk=RiskLevel.L0,
        )
        return result.model_dump(mode="json")

    @app.post("/v1/developer/sessions/{dev_session_id}/approve")
    async def developer_approve(
        dev_session_id: str,
        body: dict[str, Any],
        session_id: str = Depends(require_session),
    ) -> dict[str, Any]:
        _deny_arbitrary_inputs(body)
        args: dict[str, Any] = {
            "session_id": dev_session_id,
            "change_plan_id": body.get("change_plan_id"),
            "plan_hash": body.get("plan_hash"),
        }
        if body.get("command_ids") is not None:
            args["command_ids"] = body.get("command_ids")
        if body.get("confirmation_id"):
            args["confirmation_id"] = body.get("confirmation_id")
        result = await ctx.submit_tool(
            session_id,
            tool_id="developer.session.approve",
            arguments=args,
            expected_risk=RiskLevel.L2,
            confirmation_id=body.get("confirmation_id"),
            user_challenge=body.get("user_challenge") or body.get("challenge"),
            action_id=body.get("action_id"),
        )
        return result.model_dump(mode="json")

    @app.post("/v1/developer/sessions/{dev_session_id}/cancel")
    async def developer_cancel(
        dev_session_id: str, session_id: str = Depends(require_session)
    ) -> dict[str, Any]:
        from jarvis_developer_contracts.errors import DeveloperError

        dev = _require_developer()
        try:
            session = await dev.cancel(dev_session_id)
        except DeveloperError as exc:
            raise HTTPException(
                status_code=400, detail={"error": exc.code.value, "message": exc.message}
            ) from exc
        ctx.db.record_developer_session(_developer_session_row(session))
        return {"ok": True, "session": _session_public(session)}

    @app.post("/v1/developer/sessions/{dev_session_id}/validate")
    async def developer_validate(
        dev_session_id: str, session_id: str = Depends(require_session)
    ) -> dict[str, Any]:
        from jarvis_developer_contracts.errors import DeveloperError

        dev = _require_developer()
        try:
            prior = len(dev.get_session(dev_session_id).validation_results)
            session = await dev.validate(dev_session_id)
        except DeveloperError as exc:
            raise HTTPException(
                status_code=400, detail={"error": exc.code.value, "message": exc.message}
            ) from exc
        ctx.db.record_developer_session(_developer_session_row(session))
        for result in session.validation_results[prior:]:
            ctx.db.record_developer_validation(
                session.session_id,
                {
                    "step": result.step,
                    "passed": result.passed,
                    "command_id": result.command_id,
                    "summary": result.summary,
                    "exit_code": result.exit_code,
                },
            )
        return {
            "ok": True,
            "session": _session_public(session),
            "validation": [r.model_dump(mode="json") for r in session.validation_results],
        }

    @app.post("/v1/developer/sessions/{dev_session_id}/review")
    async def developer_review(
        dev_session_id: str, session_id: str = Depends(require_session)
    ) -> dict[str, Any]:
        from jarvis_developer_contracts.errors import DeveloperError

        dev = _require_developer()
        try:
            session = await dev.review(dev_session_id)
        except DeveloperError as exc:
            raise HTTPException(
                status_code=400, detail={"error": exc.code.value, "message": exc.message}
            ) from exc
        ctx.db.record_developer_session(_developer_session_row(session))
        if session.review is not None:
            ctx.db.record_developer_review(
                session.session_id,
                {
                    "review_id": session.review.review_id,
                    "blocking": session.review.blocking,
                    "summary": session.review.summary,
                    "finding_count": len(session.review.findings),
                    "created_at": session.review.created_at.isoformat(),
                },
            )
        return {
            "ok": True,
            "session": _session_public(session),
            "review": session.review.model_dump(mode="json") if session.review else None,
        }

    @app.get("/v1/developer/sessions/{dev_session_id}/changes")
    async def developer_changes(
        dev_session_id: str, session_id: str = Depends(require_session)
    ) -> dict[str, Any]:
        from jarvis_developer_contracts.errors import DeveloperError

        dev = _require_developer()
        try:
            session = dev.get_session(dev_session_id)
        except DeveloperError as exc:
            raise HTTPException(
                status_code=404, detail={"error": exc.code.value, "message": exc.message}
            ) from exc
        if session.candidate is not None:
            return {
                "session_id": session.session_id,
                "candidate_id": session.candidate.candidate_id,
                "changed_files": list(session.candidate.changed_files),
                "diff_hash": session.candidate.diff_hash,
                "changed_file_count": len(session.candidate.changed_files),
            }
        return {
            "session_id": session.session_id,
            "candidate_id": None,
            "changed_files": [],
            "diff_hash": "",
            "changed_file_count": 0,
            "status": session.status.value,
        }

    @app.get("/v1/developer/sessions/{dev_session_id}/tests")
    async def developer_tests(
        dev_session_id: str, session_id: str = Depends(require_session)
    ) -> dict[str, Any]:
        from jarvis_developer_contracts.errors import DeveloperError

        dev = _require_developer()
        try:
            session = dev.get_session(dev_session_id)
        except DeveloperError as exc:
            raise HTTPException(
                status_code=404, detail={"error": exc.code.value, "message": exc.message}
            ) from exc
        tests = [
            r.model_dump(mode="json")
            for r in session.validation_results
            if str(r.step).startswith("test:")
        ]
        return {"session_id": session.session_id, "tests": tests}

    @app.get("/v1/developer/sessions/{dev_session_id}/review")
    async def developer_review_get(
        dev_session_id: str, session_id: str = Depends(require_session)
    ) -> dict[str, Any]:
        from jarvis_developer_contracts.errors import DeveloperError

        dev = _require_developer()
        try:
            session = dev.get_session(dev_session_id)
        except DeveloperError as exc:
            raise HTTPException(
                status_code=404, detail={"error": exc.code.value, "message": exc.message}
            ) from exc
        return {
            "session_id": session.session_id,
            "review": session.review.model_dump(mode="json") if session.review else None,
        }

    @app.post("/v1/developer/sessions/{dev_session_id}/cleanup")
    async def developer_cleanup(
        dev_session_id: str,
        body: dict[str, Any] | None = None,
        session_id: str = Depends(require_session),
    ) -> dict[str, Any]:
        from jarvis_developer_contracts.errors import DeveloperError

        body = body or {}
        _deny_arbitrary_inputs(body)
        dev = _require_developer()
        try:
            session = dev.get_session(dev_session_id)
        except DeveloperError as exc:
            raise HTTPException(
                status_code=404, detail={"error": exc.code.value, "message": exc.message}
            ) from exc
        project = None
        try:
            project = dev._project(session.project_id)
        except DeveloperError:
            project = None
        try:
            result = dev.cleanup.cleanup_session(
                session,
                force=bool(body.get("force")),
                repo_root=project.repo_root if project else None,
            )
        except DeveloperError as exc:
            raise HTTPException(
                status_code=400, detail={"error": exc.code.value, "message": exc.message}
            ) from exc
        if result.get("cleaned"):
            await dev.close(dev_session_id)
            session = dev.get_session(dev_session_id)
            ctx.db.record_developer_session(_developer_session_row(session))
        return {"ok": True, **result}

    # --- Browser Plane Phase 8 ---
    def _require_browser() -> Any:
        if ctx.browser is None:
            raise HTTPException(status_code=503, detail="browser plane unavailable")
        return ctx.browser

    @app.get("/v1/browser/status")
    async def browser_status(session_id: str = Depends(require_session)) -> dict[str, Any]:
        browser = _require_browser()
        return await browser.status()

    @app.get("/v1/browser/runtime")
    async def browser_runtime(session_id: str = Depends(require_session)) -> dict[str, Any]:
        browser = _require_browser()
        return await browser.runtime_status()

    @app.get("/v1/browser/sessions")
    async def browser_sessions_list(session_id: str = Depends(require_session)) -> dict[str, Any]:
        browser = _require_browser()
        return {"sessions": browser.list_sessions()}

    @app.post("/v1/browser/sessions")
    async def browser_sessions_create(
        body: dict[str, Any] | None = None, session_id: str = Depends(require_session)
    ) -> dict[str, Any]:
        body = body or {}
        _deny_arbitrary_inputs(body)
        browser = _require_browser()
        return await browser.create_session(jarvis_session_id=session_id)

    @app.get("/v1/browser/sessions/{browser_session_id}")
    async def browser_session_get(
        browser_session_id: str, session_id: str = Depends(require_session)
    ) -> dict[str, Any]:
        browser = _require_browser()
        result = browser.get_session(browser_session_id)
        if not result.get("ok"):
            raise HTTPException(status_code=404, detail=result)
        return result

    @app.post("/v1/browser/sessions/{browser_session_id}/close")
    async def browser_session_close(
        browser_session_id: str, session_id: str = Depends(require_session)
    ) -> dict[str, Any]:
        browser = _require_browser()
        return await browser.close_session(browser_session_id)

    @app.delete("/v1/browser/sessions/{browser_session_id}")
    async def browser_session_delete(
        browser_session_id: str, session_id: str = Depends(require_session)
    ) -> dict[str, Any]:
        browser = _require_browser()
        return await browser.close_session(browser_session_id)

    @app.post("/v1/browser/sessions/{browser_session_id}/navigate")
    async def browser_session_navigate(
        browser_session_id: str,
        body: dict[str, Any],
        session_id: str = Depends(require_session),
    ) -> dict[str, Any]:
        _deny_arbitrary_inputs(body)
        result = await ctx.submit_tool(
            session_id,
            tool_id="browser.open",
            arguments={"url": body.get("url"), "session_id": browser_session_id},
            expected_risk=RiskLevel.L1,
        )
        return result.model_dump(mode="json")

    @app.post("/v1/browser/sessions/{browser_session_id}/search")
    async def browser_session_search(
        browser_session_id: str,
        body: dict[str, Any],
        session_id: str = Depends(require_session),
    ) -> dict[str, Any]:
        _deny_arbitrary_inputs(body)
        result = await ctx.submit_tool(
            session_id,
            tool_id="browser.search",
            arguments={
                "query": body.get("query"),
                "session_id": browser_session_id,
                "preferred_domains": body.get("preferred_domains") or [],
                "freshness": bool(body.get("freshness") or False),
                "max_results": body.get("max_results") or 8,
            },
            expected_risk=RiskLevel.L0,
        )
        return result.model_dump(mode="json")

    @app.get("/v1/browser/sessions/{browser_session_id}/page")
    async def browser_session_page(
        browser_session_id: str,
        page_id: str | None = None,
        max_chars: int = 8000,
        session_id: str = Depends(require_session),
    ) -> dict[str, Any]:
        result = await ctx.submit_tool(
            session_id,
            tool_id="browser.read",
            arguments={
                "session_id": browser_session_id,
                "page_id": page_id,
                "max_chars": max_chars,
            },
            expected_risk=RiskLevel.L0,
        )
        return result.model_dump(mode="json")

    @app.post("/v1/browser/sessions/{browser_session_id}/find")
    async def browser_session_find(
        browser_session_id: str,
        body: dict[str, Any],
        session_id: str = Depends(require_session),
    ) -> dict[str, Any]:
        _deny_arbitrary_inputs(body)
        result = await ctx.submit_tool(
            session_id,
            tool_id="browser.find",
            arguments={
                "query": body.get("query"),
                "session_id": browser_session_id,
                "max_matches": body.get("max_matches") or 20,
            },
            expected_risk=RiskLevel.L0,
        )
        return result.model_dump(mode="json")

    # Compatibility aliases for CLI/tools that omit nested session path
    @app.post("/v1/browser/open")
    async def browser_open(
        body: dict[str, Any], session_id: str = Depends(require_session)
    ) -> dict[str, Any]:
        _deny_arbitrary_inputs(body)
        result = await ctx.submit_tool(
            session_id,
            tool_id="browser.open",
            arguments={"url": body.get("url"), "session_id": body.get("session_id")},
            expected_risk=RiskLevel.L1,
        )
        return result.model_dump(mode="json")

    @app.post("/v1/browser/search")
    async def browser_search(
        body: dict[str, Any], session_id: str = Depends(require_session)
    ) -> dict[str, Any]:
        _deny_arbitrary_inputs(body)
        result = await ctx.submit_tool(
            session_id,
            tool_id="browser.search",
            arguments={
                "query": body.get("query"),
                "session_id": body.get("session_id"),
                "preferred_domains": body.get("preferred_domains") or [],
                "freshness": bool(body.get("freshness") or False),
                "max_results": body.get("max_results") or 8,
            },
            expected_risk=RiskLevel.L0,
        )
        return result.model_dump(mode="json")

    @app.post("/v1/browser/read")
    async def browser_read(
        body: dict[str, Any], session_id: str = Depends(require_session)
    ) -> dict[str, Any]:
        _deny_arbitrary_inputs(body)
        result = await ctx.submit_tool(
            session_id,
            tool_id="browser.read",
            arguments={
                "session_id": body.get("session_id"),
                "page_id": body.get("page_id"),
                "max_chars": body.get("max_chars") or 8000,
            },
            expected_risk=RiskLevel.L0,
        )
        return result.model_dump(mode="json")

    @app.post("/v1/browser/find")
    async def browser_find(
        body: dict[str, Any], session_id: str = Depends(require_session)
    ) -> dict[str, Any]:
        _deny_arbitrary_inputs(body)
        result = await ctx.submit_tool(
            session_id,
            tool_id="browser.find",
            arguments={
                "query": body.get("query"),
                "session_id": body.get("session_id"),
                "max_matches": body.get("max_matches") or 20,
            },
            expected_risk=RiskLevel.L0,
        )
        return result.model_dump(mode="json")

    @app.get("/v1/browser/sessions/{browser_session_id}/tabs")
    async def browser_tabs(
        browser_session_id: str, session_id: str = Depends(require_session)
    ) -> dict[str, Any]:
        browser = _require_browser()
        return await browser.tabs(browser_session_id)

    @app.get("/v1/browser/sessions/{browser_session_id}/links")
    async def browser_links(
        browser_session_id: str, session_id: str = Depends(require_session)
    ) -> dict[str, Any]:
        browser = _require_browser()
        return await browser.links(browser_session_id)

    # --- Vision Plane Phase 9 ---
    def _require_vision() -> Any:
        if ctx.vision is None:
            raise HTTPException(status_code=503, detail="vision plane unavailable")
        return ctx.vision

    @app.get("/v1/vision/status")
    async def vision_status(session_id: str = Depends(require_session)) -> dict[str, Any]:
        vision = _require_vision()
        return await vision.status()

    @app.post("/v1/vision/inspect")
    async def vision_inspect(
        body: dict[str, Any],
        session_id: str = Depends(require_session),
    ) -> dict[str, Any]:
        _deny_arbitrary_inputs(body)
        args: dict[str, Any] = {
            "session_id": session_id,
            "purpose": body.get("purpose") or "inspect window",
            "include_uia": bool(body.get("include_uia", True)),
            "release_to_ai": bool(body.get("release_to_ai") or False),
        }
        if body.get("window_id"):
            args["window_id"] = body.get("window_id")
        if body.get("process_name"):
            args["process_name"] = body.get("process_name")
        if body.get("max_image_dimension") is not None:
            args["max_image_dimension"] = body.get("max_image_dimension")
        if body.get("image_quality") is not None:
            args["image_quality"] = body.get("image_quality")
        if body.get("model_id"):
            args["model_id"] = body.get("model_id")
        if body.get("detect_change") is not None:
            args["detect_change"] = body.get("detect_change")
        if body.get("run_analysis") is not None:
            args["run_analysis"] = body.get("run_analysis")
        result = await ctx.submit_tool(
            session_id,
            tool_id="vision.inspect",
            arguments=args,
            expected_risk=RiskLevel.L1,
        )
        return result.model_dump(mode="json")

    @app.get("/v1/vision/captures/{capture_id}/metadata")
    async def vision_capture_metadata(
        capture_id: str,
        session_id: str = Depends(require_session),
    ) -> dict[str, Any]:
        _require_vision()
        row = ctx.db.get_vision_capture(capture_id)
        if row is None:
            raise HTTPException(status_code=404, detail="capture not found")
        return {"ok": True, "capture": row}

    @app.post("/v1/vision/captures/{capture_id}/analyze")
    async def vision_capture_analyze(
        capture_id: str,
        body: dict[str, Any] | None = None,
        session_id: str = Depends(require_session),
    ) -> dict[str, Any]:
        body = body or {}
        _deny_arbitrary_inputs(body)
        vision = _require_vision()
        row = ctx.db.get_vision_capture(capture_id)
        if row is None:
            raise HTTPException(status_code=404, detail="capture not found")
        metadata = dict(row)
        metadata["capture_id"] = capture_id
        return await vision.analyze_from_metadata(
            metadata,
            session_id=session_id,
            purpose=str(body.get("purpose") or "analyze stored capture"),
            model_id=body.get("model_id"),
        )

    @app.post("/v1/vision/dev/save-test-capture")
    async def vision_dev_save_test_capture(
        session_id: str = Depends(require_session),
    ) -> dict[str, Any]:
        mode = os.environ.get("JARVIS_VISION_MODE", "fake").lower()
        if mode not in {"fake", ""} and not os.environ.get("PYTEST_CURRENT_TEST"):
            if os.environ.get("JARVIS_WINDOWS_MODE", "").lower() != "fake":
                raise HTTPException(status_code=403, detail="dev capture only in fake vision mode")
        vision = _require_vision()
        return await vision.save_test_capture(session_id)

    return app


LOOPBACK_HOSTS = {"127.0.0.1", "localhost", "::1"}


def assert_loopback_host(host: str) -> None:
    if host not in LOOPBACK_HOSTS:
        raise RuntimeError(f"Refusing to bind non-loopback host: {host}")
