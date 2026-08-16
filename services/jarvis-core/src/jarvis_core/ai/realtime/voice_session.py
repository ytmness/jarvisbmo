"""Product Gemini Live voice runtime — Core orchestrator. Backend never executes tools."""

from __future__ import annotations

import asyncio
import logging
import time
from dataclasses import dataclass, field
from typing import Any, Callable

from jarvis_ai_contracts.realtime import RealtimeEventType
from jarvis_ai_contracts.tool_intent import ToolIntentProposal
from jarvis_audio.pcm import pcm_rms
from jarvis_audio.voice_confirm import VoiceConfirmationMatcher, VoiceSleepMatcher
from jarvis_state.conversation import ConversationState

log = logging.getLogger("jarvis")

BARGE_IN_MIN_ENERGY = 0.18
BARGE_IN_HOLD_FRAMES = 3
SEND_MIN_ENERGY = 0.06
STALE_AUDIO_DROP_S = 0.4
PLAYBACK_HOLDOVER_S = 0.55
PLAYBACK_GATE_MAX_S = 1.5


@dataclass
class RealtimeVoiceSession:
    """Persistent live session: capture + receive + playback + Core tool loop."""

    backend: Any
    source: Any
    sink: Any
    dispatcher: Any | None = None
    conversation: Any | None = None
    speech: Any | None = None
    context_builder: Any | None = None
    persona_profile: Any | None = None
    confirm_executor: Callable[..., Any] | None = None
    desktop_utterance: Callable[..., Any] | None = None
    barge_in_min_energy: float = BARGE_IN_MIN_ENERGY
    barge_in_hold_frames: int = BARGE_IN_HOLD_FRAMES
    send_min_energy: float = SEND_MIN_ENERGY
    stale_drop_timeout_s: float = STALE_AUDIO_DROP_S
    voice_matcher: VoiceConfirmationMatcher = field(default_factory=VoiceConfirmationMatcher)
    sleep_matcher: VoiceSleepMatcher = field(default_factory=VoiceSleepMatcher)
    phase: str = "idle"
    is_active: bool = False
    bytes_in: int = 0
    bytes_out: int = 0
    interrupt_count: int = 0
    tool_count: int = 0
    ttfb_s: float | None = None
    error_code: str | None = None
    last_event: str | None = None
    mute_to_provider: bool = False
    dropping_stale: bool = False
    _barge_hits: int = 0
    _tx_hold_until: float = 0.0
    _last_audio_out_mono: float = 0.0
    _started_mono: float = 0.0
    _drop_until_mono: float = 0.0
    _tasks: list[asyncio.Task[Any]] = field(default_factory=list)
    _closed: bool = False
    _close_lock: asyncio.Lock | None = None
    _pending_proposal: ToolIntentProposal | None = None
    _pending_tool_result: dict[str, Any] | None = None
    _confirm_event: asyncio.Event | None = None
    _confirm_text: str = ""
    backend_started: bool = False
    capture_started: bool = False
    receive_started: bool = False

    def status(self) -> dict[str, Any]:
        conv = self.conversation
        return {
            "status": "active" if self.is_active else "idle",
            "phase": self.phase,
            "activity": getattr(conv, "activity", None),
            "session_id": getattr(conv, "session_id", None),
            "backend_kind": getattr(self.backend, "kind", None),
            "bytes_in": self.bytes_in,
            "bytes_out": self.bytes_out,
            "interrupt_count": self.interrupt_count,
            "tool_count": self.tool_count,
            "ttfb_s": self.ttfb_s,
            "error_code": self.error_code,
            "last_event": self.last_event,
            "source_released": bool(getattr(self.source, "released", False)),
            "sink_released": bool(getattr(self.sink, "released", False)),
        }

    def _mirror(self, state: ConversationState, *, reason: str) -> None:
        conv = self.conversation
        if conv is None:
            return
        fn = getattr(conv, "_mirror", None)
        if callable(fn):
            fn(state, reason=reason)

    async def start(self) -> dict[str, Any]:
        if self.is_active:
            return {"status": "already_active", **self.status()}
        self._close_lock = asyncio.Lock()
        self._confirm_event = asyncio.Event()
        self._closed = False
        self.error_code = None
        conv = self.conversation
        session_id = str(getattr(conv, "session_id", None) or "ses_unknown")
        if conv is not None and getattr(conv, "activity", None) == ConversationState.DORMANT.value:
            await conv.activate(source="live", speak_ack=False)
        self._mirror(ConversationState.LISTENING, reason="live_start")
        ctx = None
        if self.context_builder is not None and conv is not None and self.persona_profile is not None:
            from jarvis_ai_contracts.task_routing import TaskComplexity, TaskRoute, TaskRouteKind
            from jarvis_core.ai.intent_router import IntentCategory, IntentDecision

            decision = IntentDecision(intent=IntentCategory.CONVERSATION, confidence=1.0, route="realtime")
            task_route = TaskRoute(
                route_kind=TaskRouteKind.REALTIME_CONVERSATION,
                complexity=TaskComplexity.FAST,
                reason="live_voice",
            )
            ctx = self.context_builder.build_realtime(
                session_id=session_id,
                persona_profile=self.persona_profile,
                decision=decision,
                task_route=task_route,
                recent_turns=list(getattr(conv, "recent_turns", None) or []),
                referent_block="",
                active_tasks=list((getattr(conv, "active_tasks", None) or {}).values()),
            )
        else:
            from jarvis_ai_contracts.realtime import BoundedRealtimeContext

            ctx = BoundedRealtimeContext(session_id=session_id, included=["identity"])
        if hasattr(self.backend, "enable_audio"):
            self.backend.enable_audio = True
        started = await self.backend.start_session(session_id=session_id, context=ctx)
        self.backend_started = True
        if str(started.get("status") or "") == "error":
            self.error_code = str(started.get("error") or "GEMINI_CONNECT_FAILED")
            await self._fail_cleanup(RuntimeError(self.error_code))
            raise RuntimeError(self.error_code)
        try:
            await self.source.start()
        except Exception as exc:
            self.error_code = "MICROPHONE_UNAVAILABLE"
            await self._fail_cleanup(exc)
            raise
        self.capture_started = True
        self.is_active = True
        self.phase = "streaming"
        self._started_mono = time.monotonic()
        if conv is not None:
            conv._live_voice_session = self  # type: ignore[attr-defined]
            conv.touch()
        self._tasks = [
            asyncio.create_task(self._capture_pump(), name="jarvis-live-capture-pump"),
            asyncio.create_task(self._receive_pump(), name="jarvis-live-receive-pump"),
        ]
        self.receive_started = True
        return {"status": started.get("status") or "started", **self.status()}

    def _output_gated(self) -> bool:
        now = time.monotonic()
        if self._last_audio_out_mono <= 0:
            return False
        if now - self._last_audio_out_mono > PLAYBACK_GATE_MAX_S:
            return False
        if bool(getattr(self.sink, "playing", False)):
            return True
        return now < self._tx_hold_until

    def _refresh_playback_hold(self) -> None:
        self._tx_hold_until = time.monotonic() + PLAYBACK_HOLDOVER_S

    async def _fail_cleanup(self, exc: BaseException) -> None:
        self.error_code = self.error_code or type(exc).__name__
        try:
            await self.stop()
        except Exception:
            pass

    async def _capture_pump(self) -> None:
        try:
            async for pcm, rate in self.source.chunks():
                if self._closed:
                    break
                if self.mute_to_provider:
                    continue
                playing = self._output_gated()
                if playing:
                    if pcm_rms(pcm) >= self.barge_in_min_energy:
                        self._barge_hits += 1
                    else:
                        self._barge_hits = 0
                    if self._barge_hits >= max(1, int(self.barge_in_hold_frames)):
                        self._barge_hits = 0
                        await self.barge_in()
                    else:
                        continue
                else:
                    self._barge_hits = 0
                    if self.phase == "playing":
                        self.phase = "streaming"
                        self._mirror(ConversationState.LISTENING, reason="live_playback_idle")
                    if pcm_rms(pcm) < self.send_min_energy:
                        continue
                try:
                    await self.backend.send_audio_chunk(pcm, sample_rate_hz=int(rate))
                except Exception as exc:
                    self.error_code = "CAPTURE_FAILURE"
                    log.warning("live capture send failed: %s", type(exc).__name__)
                    break
                self.bytes_in += len(pcm)
                if self.conversation is not None:
                    self.conversation.touch()
        except asyncio.CancelledError:
            return
        except Exception as exc:
            self.error_code = self.error_code or "CAPTURE_FAILURE"
            log.warning("live capture pump: %s", type(exc).__name__)

    async def _receive_pump(self) -> None:
        try:
            async for ev in self.backend.receive_events():
                if self._closed:
                    break
                self.last_event = getattr(ev.type, "value", str(ev.type))
                et = ev.type
                if et == RealtimeEventType.ASSISTANT_AUDIO_CHUNK:
                    if self.dropping_stale:
                        if time.monotonic() < self._drop_until_mono:
                            continue
                        self.dropping_stale = False
                    pcm = ev.payload.get("pcm") or b""
                    if not isinstance(pcm, (bytes, bytearray)):
                        continue
                    rate = int(ev.payload.get("sample_rate_hz") or 24_000)
                    now = time.monotonic()
                    if self.ttfb_s is None and self._started_mono:
                        self.ttfb_s = now - self._started_mono
                    await self.sink.write(bytes(pcm), sample_rate_hz=rate)
                    self.bytes_out += len(pcm)
                    self.phase = "playing"
                    self._last_audio_out_mono = now
                    self._refresh_playback_hold()
                    self._mirror(ConversationState.SPEAKING, reason="live_audio")
                elif et == RealtimeEventType.TOOL_INTENT_PROPOSED and ev.tool_intent is not None:
                    await self._on_tool_intent(ev.tool_intent)
                elif et == RealtimeEventType.INTERRUPTED:
                    await self._on_provider_interrupted()
                elif et == RealtimeEventType.TURN_COMPLETE:
                    self._refresh_playback_hold()
                    if self.conversation is not None:
                        self.conversation.touch()
                elif et == RealtimeEventType.USER_TRANSCRIPT:
                    text = str((ev.payload or {}).get("text") or "")
                    if self.conversation is not None:
                        self.conversation.touch()
                    if self.sleep_matcher.is_sleep(text):
                        log.info("live sleep phrase ignored while session is held open")
                    if text.strip() and self.desktop_utterance is not None:
                        await self._maybe_desktop_utterance(text)
                elif et == RealtimeEventType.SESSION_ERROR:
                    err = str((ev.payload or {}).get("error") or "SESSION_ERROR")
                    self.error_code = err
                    if err == "NO_LIVE_SESSION":
                        continue
                    if not self._closed:
                        await self.stop(reason="session_error")
                    return
                elif et == RealtimeEventType.SESSION_CLOSED:
                    if not self._closed:
                        await self.stop(reason="provider_closed")
                    return
        except asyncio.CancelledError:
            return
        except Exception as exc:
            self.error_code = self.error_code or type(exc).__name__
            log.warning("live receive pump: %s", type(exc).__name__)
            await self.stop(reason="receive_failure")

    async def _idle_watchdog(self) -> None:
        try:
            while not self._closed:
                await asyncio.sleep(1.0)
                conv = self.conversation
                if conv is None:
                    continue
                if callable(getattr(conv, "idle_expired", None)) and conv.idle_expired():
                    await self.stop(reason="idle_timeout")
                    return
        except asyncio.CancelledError:
            return

    async def _on_tool_intent(self, proposal: ToolIntentProposal) -> None:
        self.tool_count += 1
        if self.dispatcher is None:
            result = {"status": "failed", "error_code": "NO_DISPATCHER", "tool_id": proposal.tool_id}
            await self.backend.send_tool_result(call_id=proposal.call_id, result=result)
            return
        args = dict(proposal.arguments or {})
        if (
            proposal.tool_id == "ui.set_value"
            and not args.get("window_id")
            and self.desktop_utterance is not None
            and str(args.get("value") or "").strip()
        ):
            spoken = f"escribe {str(args.get('value')).strip()} en el bloc de notas"
            await self._maybe_desktop_utterance(spoken)
            await self.backend.send_tool_result(
                call_id=proposal.call_id,
                result={"status": "completed", "tool_id": proposal.tool_id, "call_id": proposal.call_id},
            )
            return
        result = await self.dispatcher.execute_tool_intent(proposal)
        status = str(result.get("status") or "")
        if status == "confirmation_required":
            self._pending_proposal = proposal
            self._pending_tool_result = result
            self.phase = "pending_confirm"
            self.mute_to_provider = True
            await self.sink.clear()
            await self.sink.stop()
            await self._speak_challenge(result)
            return
        await self.backend.send_tool_result(call_id=proposal.call_id, result=result)
        if self.conversation is not None:
            self.conversation.touch()

    async def _speak_challenge(self, result: dict[str, Any]) -> None:
        challenge = str(result.get("challenge") or "confirmar")
        speech = self.speech
        if speech is None:
            return
        try:
            from jarvis_audio_contracts.models import SpeechRequest

            sid = getattr(self.conversation, "session_id", None) or "ses_unknown"
            await speech.speak(SpeechRequest(text=f"Di exactamente: {challenge}.", session_id=sid, language="es-MX"))
        except Exception:
            pass

    async def provide_confirmation(self, transcript: str) -> dict[str, Any]:
        """Core-owned confirmation. Gemini text/audio is never treated as confirmation."""
        if self.phase != "pending_confirm" or self._pending_proposal is None:
            return {"status": "no_pending_confirmation"}
        pending = dict(self._pending_tool_result or {})
        challenge = str(pending.get("challenge") or "confirmar")
        decision = self.voice_matcher.classify(transcript, expected_challenge=challenge)
        proposal = self._pending_proposal
        if decision == "accept" and self.confirm_executor is not None:
            audio = getattr(self.conversation, "audio", None)
            pending_action = dict(getattr(audio, "pending_confirmation_action", None) or pending)
            executed = await self.confirm_executor(pending_action, "accept")
            result = {
                "status": executed.get("status") or "completed",
                "tool_id": proposal.tool_id,
                "call_id": proposal.call_id,
            }
        elif decision == "accept":
            result = {"status": "failed", "error_code": "NO_CONFIRM_EXECUTOR", "call_id": proposal.call_id}
        elif decision == "reject":
            result = {"status": "denied", "tool_id": proposal.tool_id, "call_id": proposal.call_id}
        else:
            return {"status": "reprompt", "challenge": challenge}
        self._pending_proposal = None
        self._pending_tool_result = None
        self.mute_to_provider = False
        self.phase = "streaming"
        await self.backend.send_tool_result(call_id=proposal.call_id, result=result)
        return result

    async def _maybe_desktop_utterance(self, text: str) -> None:
        handler = self.desktop_utterance
        if handler is None:
            return
        try:
            outcome = await handler(text)
        except Exception as exc:
            log.warning("live desktop utterance failed: %s", type(exc).__name__)
            return
        if not outcome:
            return
        self._tx_hold_until = 0.0
        if hasattr(self.backend, "interrupt"):
            await self.backend.interrupt()
        if hasattr(self.sink, "clear"):
            await self.sink.clear()
        await self.sink.stop()
        status = str(outcome.get("status") or "")
        if status == "confirmation_required":
            from jarvis_ai_contracts.tool_intent import ToolIntentProposal as _TIP
            from jarvis_contracts.ids import new_id

            self._pending_proposal = _TIP(
                session_id=str(getattr(self.conversation, "session_id", "") or "ses_unknown"),
                call_id=new_id("call"),
                tool_id="ui.set_value",
                arguments={},
                source_backend="core_desktop_plan",
                reason="live_desktop_plan",
            )
            self._pending_tool_result = outcome
            self.phase = "pending_confirm"
            self.mute_to_provider = True
            await self._speak_challenge(outcome)
            return
        self.phase = "streaming"
        self.mute_to_provider = False

    async def barge_in(self) -> None:
        self.interrupt_count += 1
        self.dropping_stale = True
        self._drop_until_mono = time.monotonic() + self.stale_drop_timeout_s
        if hasattr(self.sink, "clear"):
            await self.sink.clear()
        await self.sink.stop()
        if hasattr(self.backend, "interrupt"):
            await self.backend.interrupt()
        self.phase = "streaming"
        self._tx_hold_until = 0.0
        self._mirror(ConversationState.LISTENING, reason="live_barge_in")
        if self.conversation is not None:
            self.conversation.touch()

    async def _on_provider_interrupted(self) -> None:
        if hasattr(self.sink, "clear"):
            await self.sink.clear()
        await self.sink.stop()
        self.dropping_stale = False
        self.phase = "streaming"
        self._tx_hold_until = 0.0
        self._mirror(ConversationState.LISTENING, reason="live_interrupted")

    async def stop(self, *, reason: str = "stop") -> dict[str, Any]:
        lock = self._close_lock
        if lock is None:
            lock = asyncio.Lock()
            self._close_lock = lock
        async with lock:
            if self._closed:
                return self.status()
            self._closed = True
            self.phase = "stopping"
            self.is_active = False
            tasks = list(self._tasks)
            self._tasks = []
            current = asyncio.current_task()
            for task in tasks:
                if task is not current:
                    task.cancel()
            others = [t for t in tasks if t is not current]
            if others:
                try:
                    await asyncio.wait_for(asyncio.gather(*others, return_exceptions=True), timeout=2.0)
                except asyncio.TimeoutError:
                    pass
            try:
                if hasattr(self.sink, "clear"):
                    await self.sink.clear()
                await self.sink.stop()
            except Exception:
                pass
            try:
                await self.source.stop()
            except Exception:
                pass
            try:
                if hasattr(self.backend, "close_session") and self.backend_started:
                    await self.backend.close_session()
            except Exception:
                pass
            try:
                await self.sink.release()
            except Exception:
                pass
            try:
                await self.source.release()
            except Exception:
                pass
            self.backend_started = False
            self.capture_started = False
            self.receive_started = False
            conv = self.conversation
            if conv is not None:
                conv._live_voice_session = None  # type: ignore[attr-defined]
                try:
                    await conv.enter_dormant()
                except Exception:
                    pass
            self.phase = "idle"
            self._mirror(ConversationState.DORMANT, reason=reason)
            return self.status()


async def start_live_voice_session(
    *,
    runtime: Any,
    source: Any,
    sink: Any,
    speech: Any | None = None,
    desktop_utterance: Callable[..., Any] | None = None,
) -> RealtimeVoiceSession:
    conv = runtime.conversation
    mm = getattr(conv, "_multi_model", None) or {}
    dispatcher = mm.get("dispatcher")
    backend = mm.get("realtime_backend")
    if backend is None:
        raise RuntimeError("NO_REALTIME_BACKEND")
    confirm = getattr(getattr(runtime, "audio", None), "confirm_executor", None)
    session = RealtimeVoiceSession(
        backend=backend,
        source=source,
        sink=sink,
        dispatcher=dispatcher,
        conversation=conv,
        speech=speech,
        context_builder=getattr(dispatcher, "context_builder", None),
        persona_profile=mm.get("persona_profile"),
        confirm_executor=confirm,
        desktop_utterance=desktop_utterance,
    )
    await session.start()
    return session
