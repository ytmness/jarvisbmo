from __future__ import annotations

import asyncio
import os
from contextlib import suppress
from dataclasses import dataclass, field
from typing import Any

import numpy as np

from jarvis_audio.ports import CapturePort, DeviceEnumeratorPort, SpeechPort, TranscriberPort, VadPort
from jarvis_audio.voice_confirm import VoiceConfirmationMatcher, VoiceSleepMatcher, VoiceStopMatcher
from jarvis_audio.post_stt import JARVIS_STT_PROMPT, salvage_transcript
from jarvis_audio.interruption import InterruptionIntentDetector, VoiceActivityDetection
from jarvis_audio_contracts.latency import LatencyTrace
from jarvis_audio_contracts.models import (
    AudioCaptureConfig,
    AudioDevice,
    SpeechRequest,
    SpeechResult,
    SpeechStatus,
    TranscriptionRequest,
    TranscriptionStatus,
    Utterance,
    UtteranceCloseReason,
    utc_now,
)
from jarvis_audio_contracts.noise_profile import NoiseProfile
from jarvis_audio_contracts.speakable import for_speech
from jarvis_audio_contracts.speech_formatter import SpeechFormatter
from jarvis_audio_contracts.speech_pipeline import SpeechResponsePipeline
from jarvis_audio_contracts.tts_queue import TtsQueue
from jarvis_contracts.enums import AssistantState
from jarvis_contracts.ids import new_id
from jarvis_contracts.models import EventEnvelope
from jarvis_events.bus import EventBus
from jarvis_state.conversation import ConversationState
from jarvis_state.machine import StateMachine


def voice_debug_enabled() -> bool:
    """Local-only echo of transcript/reply text. Never persisted, never an event."""
    return os.environ.get("JARVIS_VOICE_DEBUG", "").strip().lower() in {"1", "true", "yes"}


@dataclass
class AudioPipeline:
    session_id: str
    state_machine: StateMachine
    bus: EventBus
    devices: DeviceEnumeratorPort
    capture: CapturePort
    vad: VadPort
    transcriber: TranscriberPort
    speech: SpeechPort
    model_name: str = "tiny"
    config: AudioCaptureConfig = field(default_factory=AudioCaptureConfig)
    voice_matcher: VoiceConfirmationMatcher = field(default_factory=VoiceConfirmationMatcher)
    half_duplex: bool = True
    barge_in: bool = True
    # Reconciled with ADR-0095 (keyword barge-in / anti-echo).
    # Slightly shorter grace so "detente" mid-utterance is usable; anti-echo still via energy/VAD.
    barge_in_grace_ms: int = 900
    barge_in_min_energy: float = 0.085
    barge_in_max_ms: int = 2500
    barge_in_threshold_boost: float = 0.25
    stop_matcher: VoiceStopMatcher = field(default_factory=VoiceStopMatcher)
    sleep_matcher: VoiceSleepMatcher = field(default_factory=VoiceSleepMatcher)
    last_barge_reason: str | None = None
    ai_ask: Any | None = None
    # async (transcript: str) -> dict | None  (fast path / sleep / stop); None → Cursor
    intent_handler: Any | None = None
    db: Any | None = None
    speech_rate: int = 1
    keep_conversation_active: bool = False
    _task: asyncio.Task | None = None
    _cancel: asyncio.Event = field(default_factory=asyncio.Event)
    _selected_input: AudioDevice | None = None
    _speaking: bool = False
    last_transcript: str | None = None
    pending_confirmation_action: dict[str, Any] | None = None
    # Async callable(pending: dict, decision: str) -> dict with optional speak_text
    confirm_executor: Any | None = None
    # Optional sync (text) -> text for learning vocabulary after builtin salvage
    transcript_normalizer: Any | None = None
    tts_max_chars: int = 0
    whisper_beam_size: int = 3
    whisper_prompt: str | None = None
    last_transcript_raw: str | None = None
    last_latency: dict[str, Any] | None = None
    noise_floor: float = 0.0
    noise_profile: NoiseProfile = field(default_factory=NoiseProfile)
    speech_pipeline: SpeechResponsePipeline | None = None
    # Phase 10: mirror into ConversationStateMachine
    on_conversation_state: Any | None = None
    # Shared latency mark sink for intent_handler / AI first-token bridging
    current_trace: LatencyTrace | None = None
    # Optional: cancel active Cursor run on barge-in
    cancel_generation: Any | None = None
    active_tts_queue: TtsQueue | None = None

    @property
    def barge_in_initial_guard_ms(self) -> int:
        return self.barge_in_grace_ms

    def ensure_speech_pipeline(self) -> SpeechResponsePipeline:
        if self.speech_pipeline is None:
            self.speech_pipeline = SpeechResponsePipeline(
                speech=self.speech,
                session_id=self.session_id,
                rate=self.speech_rate,
            )
        return self.speech_pipeline

    def _emit_conversation_state(self, state: ConversationState, reason: str = "") -> None:
        if self.on_conversation_state is None:
            return
        try:
            self.on_conversation_state(state, reason)
        except Exception:
            pass

    async def emit(self, event_type: str, payload: dict[str, Any], correlation_id: str | None = None) -> None:
        await self.bus.publish(
            EventEnvelope(
                event_type=event_type,
                session_id=self.session_id,
                correlation_id=correlation_id,
                source="core",
                payload=payload,
            )
        )

    def select_device(self, signature: str | None = None) -> AudioDevice:
        device = self.devices.resolve(signature or self.config.device_signature)
        if device is None:
            raise RuntimeError("DEVICE_NOT_FOUND")
        self._selected_input = device
        self.config.device_signature = device.signature
        return device

    async def cancel(self) -> None:
        self._cancel.set()
        await self.capture.cancel()
        await self.speech.stop()
        if self.state_machine.state not in {AssistantState.IDLE, AssistantState.CANCELLED, AssistantState.DORMANT}:
            try:
                await self.state_machine.cancel()
                await self.state_machine.recover()
            except Exception:
                if self.state_machine.state != AssistantState.IDLE:
                    self.state_machine.state = AssistantState.IDLE

    async def push_to_talk(self) -> dict[str, Any]:
        if self._task and not self._task.done():
            raise RuntimeError("PIPELINE_BUSY")
        self._cancel.clear()
        turn_id = new_id("trn")
        trace = LatencyTrace(session_id=self.session_id, turn_id=turn_id)
        self.current_trace = trace
        trace.mark("wake")
        device = self._selected_input or self.select_device(self.config.device_signature)
        await self.emit("audio.device.selected", {"signature": device.signature, "name": device.name})
        await self.state_machine.transition(AssistantState.LISTENING, reason="ptt_start")
        self._emit_conversation_state(ConversationState.LISTENING, "ptt_start")
        await self.emit("audio.capture.started", {"sample_rate": self.config.sample_rate})

        pcm_chunks: list[np.ndarray] = []
        pre_buffer: list[np.ndarray] = []
        overflows = 0
        utterance = Utterance(session_id=self.session_id, started_at=utc_now(), sample_rate=self.config.sample_rate)
        self.vad.reset()
        speech_started = False
        max_frames = int(self.config.max_duration_ms / self.config.frame_ms)
        pre_frames = max(0, int(self.config.vad.pre_padding_ms / max(1, self.config.frame_ms)))
        post_frames = max(0, int(self.config.vad.post_padding_ms / max(1, self.config.frame_ms)))
        post_left = 0
        noise_samples: list[float] = []
        calibrate_frames = max(3, int(300 / max(1, self.config.frame_ms)))

        await self.capture.start(self.config, device)
        try:
            frame_i = 0
            async for frame in self.capture.frames():
                if self._cancel.is_set():
                    utterance.close_reason = UtteranceCloseReason.CANCELLED
                    break
                if self.half_duplex and self._speaking:
                    continue
                frame_i += 1
                energy = float(np.sqrt(np.mean(np.square(frame.astype(np.float32)))))
                if not speech_started and len(noise_samples) < calibrate_frames:
                    self.noise_profile.observe(frame)
                    noise_samples.append(energy)
                    if len(noise_samples) == calibrate_frames:
                        self.noise_floor = max(
                            float(np.median(noise_samples)) * 1.15,
                            self.noise_profile.floor * 1.15,
                        )
                if not speech_started:
                    pre_buffer.append(frame)
                    if len(pre_buffer) > pre_frames:
                        pre_buffer.pop(0)

                result = self.vad.process_frame(frame, self.config.sample_rate, self.config.vad)
                if result.get("event") == "speech_started":
                    speech_started = True
                    trace.mark("speech_start")
                    pcm_chunks.extend(pre_buffer)
                    pcm_chunks.append(frame)
                    await self.emit("audio.speech.started", {"utterance_id": utterance.utterance_id})
                    continue
                if speech_started:
                    pcm_chunks.append(frame)
                if result.get("event") == "speech_ended" and speech_started:
                    if post_frames > 0:
                        post_left = post_frames
                    else:
                        utterance.close_reason = UtteranceCloseReason.VAD_SILENCE
                        trace.mark("speech_end")
                        await self.emit("audio.speech.ended", {"utterance_id": utterance.utterance_id})
                        break
                if post_left > 0:
                    post_left -= 1
                    if post_left == 0:
                        utterance.close_reason = UtteranceCloseReason.VAD_SILENCE
                        trace.mark("speech_end")
                        await self.emit("audio.speech.ended", {"utterance_id": utterance.utterance_id})
                        break
                if frame_i >= max_frames:
                    utterance.close_reason = UtteranceCloseReason.MAX_DURATION
                    utterance.truncated = True
                    if "speech_end" not in trace._marks:
                        trace.mark("speech_end")
                    break
            overflows = getattr(self.capture, "overflow_count", 0)
        finally:
            await self.capture.stop()
            await self.emit("audio.capture.stopped", {"overflows": overflows})

        if self._cancel.is_set():
            await self.state_machine.cancel()
            await self.state_machine.recover()
            return {"status": "cancelled"}

        if not pcm_chunks or not speech_started:
            await self.state_machine.transition(AssistantState.IDLE, reason="no_speech")
            return {"status": "error", "error_code": "NO_SPEECH_DETECTED"}

        audio = np.concatenate(pcm_chunks)
        utterance.ended_at = utc_now()
        utterance.frame_count = len(pcm_chunks)
        utterance.duration_ms = int(1000 * len(audio) / self.config.sample_rate)
        utterance.overflows = overflows
        await self.emit(
            "audio.utterance.created",
            {
                "utterance_id": utterance.utterance_id,
                "duration_ms": utterance.duration_ms,
                "frame_count": utterance.frame_count,
                "overflows": overflows,
                "close_reason": utterance.close_reason.value if utterance.close_reason else None,
            },
        )

        await self.state_machine.transition(AssistantState.TRANSCRIBING, reason="transcribe")
        self._emit_conversation_state(ConversationState.TRANSCRIBING, "transcribe")
        await self.emit("audio.transcription.started", {"utterance_id": utterance.utterance_id, "model": self.model_name})
        trace.mark("transcription_start")
        tx_req = TranscriptionRequest(
            utterance_id=utterance.utterance_id,
            model_name=self.model_name,
            language="es",
            language_mode="fixed",
            beam_size=max(1, min(5, int(self.whisper_beam_size or 3))),
            technical_prompt=self.whisper_prompt or JARVIS_STT_PROMPT,
        )
        tx = await self.transcriber.transcribe(audio, self.config.sample_rate, tx_req)
        trace.mark("transcription_end")
        if tx.status != TranscriptionStatus.COMPLETED:
            await self.emit(
                "audio.transcription.failed",
                {"utterance_id": utterance.utterance_id, "error_code": tx.error_code},
            )
            await self.state_machine.transition(AssistantState.IDLE, reason="transcription_failed")
            self._emit_conversation_state(ConversationState.ERROR, "transcription_failed")
            return {"status": "error", "error_code": tx.error_code, "transcription": tx.model_dump(mode="json")}

        await self.emit(
            "audio.transcription.completed",
            {
                "utterance_id": utterance.utterance_id,
                "chars": len(tx.text or ""),
                "language": tx.language,
                "rtf": tx.real_time_factor,
                "inference_ms": tx.inference_duration_ms,
            },
        )
        self.last_transcript = tx.text
        transcript_raw = tx.text or ""
        self.last_transcript_raw = transcript_raw
        transcript = salvage_transcript(transcript_raw)
        if self.transcript_normalizer is not None:
            try:
                transcript = self.transcript_normalizer(transcript) or transcript
            except Exception:
                pass
        if transcript != transcript_raw:
            await self.emit(
                "audio.transcription.salvaged",
                {
                    "utterance_id": utterance.utterance_id,
                    "raw_chars": len(transcript_raw),
                    "salvaged_chars": len(transcript),
                },
            )
        self.last_transcript = transcript

        if self.pending_confirmation_action is not None:
            decision = self.voice_matcher.classify(
                transcript, expected_challenge=pending.get("challenge")
            )
            pending = dict(self.pending_confirmation_action)
            await self.state_machine.transition(AssistantState.THINKING, reason="voice_confirm_eval")
            reply = ""
            confirm_meta: dict[str, Any] = {
                "status": "voice_confirmation",
                "decision": decision,
                "pending": {
                    "action_id": pending.get("action_id"),
                    "tool_id": pending.get("tool_id"),
                    "confirmation_id": pending.get("confirmation_id"),
                    "challenge": pending.get("challenge"),
                },
            }
            if decision == "accept":
                self.pending_confirmation_action = None
                if self.confirm_executor is not None:
                    try:
                        executed = await self.confirm_executor(pending, "accept")
                        confirm_meta["execution"] = {
                            k: executed.get(k)
                            for k in ("status", "tool_result_status", "error_code")
                            if isinstance(executed, dict) and k in executed
                        }
                        reply = (executed or {}).get("speak_text") or "Hecho."
                    except Exception as exc:
                        reply = "No pude confirmar la acción."
                        confirm_meta["execution_error"] = type(exc).__name__
                else:
                    reply = "Confirmación registrada, pero no hay ejecutor."
            elif decision == "reject":
                self.pending_confirmation_action = None
                reply = "Cancelado."
                confirm_meta["status"] = "voice_confirmation_rejected"
            else:
                challenge = pending.get("challenge") or "confirmar"
                reply = f"No te entendí. Di exactamente: {challenge}. O di cancelar."
                confirm_meta["reprompt"] = True

            # Speak the confirm outcome / reprompt.
            route = "voice_confirm"
            intent = "voice_confirm"
            req_id = new_id("req")
            trace.route = route
            trace.intent = intent
            if self.state_machine.can_transition(AssistantState.SPEAKING):
                await self.state_machine.transition(AssistantState.SPEAKING, reason="tts_confirm")
            self._emit_conversation_state(ConversationState.SPEAKING, "tts_confirm")
            reply = for_speech(reply, max_chars=self.tts_max_chars or 0) if reply else "Listo."
            chunks = self.ensure_speech_pipeline().chunks_for(reply) or [reply]
            self._speaking = True
            await self.emit(
                "audio.tts.started", {"request_id": req_id, "chars": len(reply), "chunks": len(chunks)}
            )
            speech, barged = await self._play_chunks(chunks, req_id, device, trace=trace)
            self._speaking = False
            trace.mark("tts_complete")
            self.last_latency = trace.finalize()
            if self.state_machine.can_transition(AssistantState.IDLE):
                await self.state_machine.transition(AssistantState.IDLE, reason="confirm_done")
            self._emit_conversation_state(ConversationState.WAITING_FOLLOWUP, "confirm_done")
            result = {
                "status": confirm_meta.get("status") or "voice_confirmation",
                "decision": decision,
                "reprompt": decision == "ambiguous",
                "transcript_chars": len(transcript),
                "reply_chars": len(reply),
                "speech_status": getattr(getattr(speech, "status", None), "value", "completed"),
                "barge_in": barged,
                "route": route,
                "intent": intent,
                "latency": self.last_latency,
                "pending": confirm_meta.get("pending") if decision == "ambiguous" else None,
                "ai": confirm_meta,
            }
            if voice_debug_enabled():
                result["debug"] = {
                    "transcript": transcript,
                    "transcript_raw": self.last_transcript_raw,
                    "reply": reply,
                }
            return result

        await self.state_machine.transition(AssistantState.THINKING, reason="ai_or_local_reply")
        self._emit_conversation_state(ConversationState.ROUTING, "route")
        req_id = new_id("req")
        reply: str
        ai_meta: dict[str, Any] | None = None
        route = "cursor"
        intent = "conversational"

        trace.mark("routing_start")
        if self.sleep_matcher.is_sleep(transcript):
            trace.mark("routing_end")
            route = "sleep"
            intent = "sleep"
            reply = "Descanso."
            ai_meta = {"status": "local_sleep", "route": route, "intent": intent}
        elif self.intent_handler is not None:
            handled = await self.intent_handler(transcript)
            trace.mark("routing_end")
            if handled is not None:
                route = handled.get("route") or "fast_path"
                intent = handled.get("intent") or route
                reply = handled.get("speak_text") or handled.get("speak") or "Claro."
                ai_meta = handled
                if route == "fast_path":
                    self._emit_conversation_state(ConversationState.EXECUTING, "fast_path")
            else:
                route = "cursor"
        else:
            trace.mark("routing_end")

        if route == "cursor":
            self._emit_conversation_state(ConversationState.THINKING, "ai")
            if self.ai_ask is not None:
                trace.mark("ai_start")

                def _on_first_token() -> None:
                    if not trace.has("ai_first_token"):
                        trace.mark("ai_first_token")
                        if not trace.has("cursor_first_token"):
                            trace.mark("cursor_first_token")

                # Bridge orchestrator first-token into this turn's LatencyTrace.
                prev_cb = getattr(getattr(self, "_ai_orch", None), "on_first_token", None)
                # ai_ask closure may own the orchestrator; set via attribute if available
                orch = getattr(self, "ai_orchestrator", None)
                if orch is not None:
                    orch.on_first_token = _on_first_token
                ai_meta = await self.ai_ask(transcript)
                if orch is not None:
                    orch.on_first_token = prev_cb
                if getattr(orch, "last_latency", None) and orch.last_latency.get("ai_first_token"):
                    if not trace.has("ai_first_token"):
                        trace.mark("ai_first_token")
                if ai_meta.get("speak_text"):
                    reply = ai_meta["speak_text"]
                elif ai_meta.get("status") == "unavailable":
                    reply = "El servicio de razonamiento no está disponible."
                else:
                    # Never leave voice with a "too long" stub — speak a truncated summary.
                    raw = ai_meta.get("response_text") or ""
                    reply = for_speech(raw, max_chars=420) if raw else "Listo."
                if ai_meta.get("streamed_speech"):
                    # Deltas already spoken; skip redundant full playback.
                    reply = ""
            else:
                reply = f"Entendí: {transcript[:120]}"
                ai_meta = {"status": "local_echo"}

        trace.route = route
        trace.intent = intent

        # Normalize state before speak (fast-path tools often leave IDLE via Broker).
        if self.state_machine.state != AssistantState.SPEAKING:
            if self.state_machine.can_transition(AssistantState.SPEAKING):
                await self.state_machine.transition(AssistantState.SPEAKING, reason="tts")
            elif self.state_machine.state == AssistantState.IDLE and self.state_machine.can_transition(
                AssistantState.THINKING
            ):
                await self.state_machine.transition(AssistantState.THINKING, reason="pre_tts")
                if self.state_machine.can_transition(AssistantState.SPEAKING):
                    await self.state_machine.transition(AssistantState.SPEAKING, reason="tts")
            elif self.state_machine.state in {AssistantState.CANCELLED, AssistantState.ERROR}:
                await self.state_machine.recover()
                if self.state_machine.can_transition(AssistantState.SPEAKING):
                    await self.state_machine.transition(AssistantState.SPEAKING, reason="tts")
                elif self.state_machine.can_transition(AssistantState.THINKING):
                    await self.state_machine.transition(AssistantState.THINKING, reason="pre_tts")
                    if self.state_machine.can_transition(AssistantState.SPEAKING):
                        await self.state_machine.transition(AssistantState.SPEAKING, reason="tts")
        self._emit_conversation_state(ConversationState.SPEAKING, "tts")

        reply = for_speech(reply, max_chars=self.tts_max_chars or 0) if reply else ""
        if not reply and not (ai_meta or {}).get("streamed_speech"):
            reply = "Listo."

        if (ai_meta or {}).get("streamed_speech") and not reply:
            if not trace.has("tts_first_audio"):
                trace.mark("tts_first_audio")
            trace.mark("tts_complete")
            self.last_latency = trace.finalize()
            await self.emit("voice.latency.recorded", self.last_latency)
            try:
                trace.persist(self.db)
            except Exception:
                pass
            if self.state_machine.can_transition(AssistantState.IDLE):
                await self.state_machine.transition(AssistantState.IDLE, reason="streamed_done")
            elif self.keep_conversation_active and self.state_machine.can_transition(
                AssistantState.CONVERSATION_ACTIVE
            ):
                await self.state_machine.transition(AssistantState.CONVERSATION_ACTIVE, reason="streamed_done")
            elif self.state_machine.state != AssistantState.IDLE and self.state_machine.can_transition(AssistantState.IDLE):
                await self.state_machine.transition(AssistantState.IDLE, reason="done")
            self._emit_conversation_state(ConversationState.WAITING_FOLLOWUP, "streamed_done")
            result = {
                "status": "completed",
                "transcript_chars": len(transcript),
                "reply_chars": 0,
                "speech_status": "completed",
                "barge_in": False,
                "rtf": tx.real_time_factor,
                "route": route,
                "intent": intent,
                "latency": self.last_latency,
                "streamed_speech": True,
                "ai": {
                    "status": ai_meta.get("status") if ai_meta else "local_echo",
                    "execution_id": ai_meta.get("execution_id") if ai_meta else None,
                },
            }
            if voice_debug_enabled():
                result["debug"] = {
                    "transcript": transcript,
                    "transcript_raw": self.last_transcript_raw,
                    "reply": "[streamed]",
                }
            return result

        # Sleep: short ack, then end turn without keeping conversation active.
        if route == "sleep":
            reply = "Descanso."
        chunks = self.ensure_speech_pipeline().chunks_for(reply) or [reply]
        self._speaking = True
        self.last_barge_reason = None
        await self.emit("audio.tts.started", {"request_id": req_id, "chars": len(reply), "chunks": len(chunks)})
        trace.mark("first_tts_chunk_ready")

        speech, barged = await self._play_chunks(chunks, req_id, device, trace=trace)
        if barged and self.last_barge_reason == "sleep_keyword":
            route = "sleep"
            intent = intent or "SLEEP"
            # Prefer explicit sleep ack if we only cancelled another reply.
            if not reply or reply == "Listo.":
                reply = "Descanso."

        trace.mark("tts_complete")
        self._speaking = False
        self.active_tts_queue = None
        self.last_latency = trace.finalize()
        await self.emit("voice.latency.recorded", self.last_latency)
        try:
            trace.persist(self.db)
        except Exception:
            pass

        if speech.status.value == "cancelled":
            await self.emit("audio.tts.cancelled", {"request_id": req_id, "barge_in": barged})
            self._emit_conversation_state(ConversationState.CANCELLED, "barge_in" if barged else "cancelled")
            if barged and self.cancel_generation is not None:
                try:
                    maybe = self.cancel_generation()
                    if asyncio.iscoroutine(maybe):
                        await maybe
                except Exception:
                    pass
        elif speech.status.value == "completed":
            await self.emit("audio.tts.completed", {"request_id": req_id, "voice": speech.voice_used})
        else:
            await self.emit("audio.tts.failed", {"request_id": req_id, "error_code": speech.error_code})
            self._emit_conversation_state(ConversationState.ERROR, "tts_failed")

        if route == "sleep":
            if self.state_machine.can_transition(AssistantState.DORMANT):
                await self.state_machine.transition(AssistantState.DORMANT, reason="sleep")
            elif self.state_machine.state != AssistantState.IDLE:
                # Prefer dormant; if blocked, force idle then dormant when possible.
                if self.state_machine.can_transition(AssistantState.IDLE):
                    await self.state_machine.transition(AssistantState.IDLE, reason="pre_sleep")
                if self.state_machine.can_transition(AssistantState.DORMANT):
                    await self.state_machine.transition(AssistantState.DORMANT, reason="sleep")
            self._emit_conversation_state(ConversationState.SLEEPING, "sleep")
            # Mirror will be forced to DORMANT by ConversationSession.enter_dormant().
            self._emit_conversation_state(ConversationState.DORMANT, "sleep_done")
        elif self.keep_conversation_active and self.state_machine.can_transition(
            AssistantState.CONVERSATION_ACTIVE
        ):
            await self.state_machine.transition(AssistantState.CONVERSATION_ACTIVE, reason="turn_done")
            self._emit_conversation_state(ConversationState.WAITING_FOLLOWUP, "turn_done")
        elif self.state_machine.state != AssistantState.IDLE:
            if self.state_machine.can_transition(AssistantState.IDLE):
                await self.state_machine.transition(AssistantState.IDLE, reason="done")
            elif self.state_machine.can_transition(AssistantState.DORMANT):
                await self.state_machine.transition(AssistantState.DORMANT, reason="done")
            if not barged:
                self._emit_conversation_state(ConversationState.WAITING_FOLLOWUP, "turn_done")

        result: dict[str, Any] = {
            "status": "completed",
            "transcript_chars": len(transcript),
            "reply_chars": len(reply),
            "speech_status": speech.status.value,
            "barge_in": barged,
            "barge_reason": self.last_barge_reason if barged else None,
            "rtf": tx.real_time_factor,
            "route": route,
            "intent": intent,
            "latency": self.last_latency,
            "ai": {
                "status": ai_meta.get("status") if ai_meta else "local_echo",
                "execution_id": ai_meta.get("execution_id") if ai_meta else None,
            },
        }
        if voice_debug_enabled():
            result["debug"] = {
                "transcript": transcript,
                "transcript_raw": self.last_transcript_raw,
                "reply": reply,
            }
        return result

    async def _play_chunks(
        self,
        chunks: list[str],
        req_id: str,
        device: AudioDevice,
        *,
        trace: LatencyTrace | None = None,
    ) -> tuple[SpeechResult, bool]:
        """Unified PlaybackController + TtsQueue path with optional keyword barge-in."""
        async def _on_first() -> None:
            if trace is not None and not trace.has("tts_first_audio"):
                trace.mark("tts_first_audio")

        queue = TtsQueue(
            speech=self.speech,
            session_id=self.session_id,
            rate=self.speech_rate,
            on_first_audio=_on_first,
        )
        self.active_tts_queue = queue
        for c in chunks:
            queue.enqueue(c)
        queue.close()

        monitor_task: asyncio.Task | None = None
        if self.barge_in:
            monitor_task = asyncio.create_task(self._monitor_stop_keyword(device, queue))

        try:
            results = await queue.run()
        finally:
            if monitor_task is not None:
                monitor_task.cancel()
                with suppress(asyncio.CancelledError, Exception):
                    await monitor_task

        barged = bool(queue._cancel.is_set())
        if not results:
            return SpeechResult(status=SpeechStatus.CANCELLED if barged else SpeechStatus.FAILED, duration_ms=0), barged
        last = results[-1]
        if barged and last.status != SpeechStatus.CANCELLED:
            last = SpeechResult(status=SpeechStatus.CANCELLED, duration_ms=getattr(last, "duration_ms", 0) or 0)
        if trace is not None and not trace.has("tts_first_audio"):
            trace.mark("tts_first_audio")
        return last, barged

    async def _monitor_stop_keyword(self, device: AudioDevice, queue: TtsQueue) -> None:
        """Keyword-only monitor that cancels the multi-chunk TTS queue (never raw VAD)."""
        await asyncio.sleep(max(0.0, self.barge_in_grace_ms / 1000.0))
        grace_done_at = True
        min_energy = self.noise_profile.adaptive_min_energy(self.barge_in_min_energy, multiplier=1.35)
        if self.noise_floor:
            min_energy = max(min_energy, float(self.noise_floor) * 1.35)
        # ADR-0095: barge-in requires ~550ms of speech before evaluation (anti-echo).
        vad_config = self.config.vad.model_copy(
            update={
                "start_threshold": min(0.92, self.config.vad.speech_threshold + self.barge_in_threshold_boost),
                "end_threshold": self.config.vad.silence_threshold,
                "min_speech_ms": max(self.config.vad.min_speech_ms, 550),
                "silence_to_end_ms": min(self.config.vad.silence_to_end_ms, 350),
            }
        )
        gate = VoiceActivityDetection(
            vad=self.vad,
            sample_rate=self.config.sample_rate,
            config=vad_config,
            min_energy=min_energy,
        )
        # Always tiny for barge: latency matters more than accuracy of long transcripts.
        detector = InterruptionIntentDetector(
            transcriber=self.transcriber,
            sample_rate=self.config.sample_rate,
            model_name="tiny",
            matcher=self.stop_matcher,
            sleep_matcher=self.sleep_matcher,
            # VAD already enforced min_speech_ms; do not double-reject short tails.
            min_pcm_samples=0,
        )
        max_barge_frames = max(1, int(self.barge_in_max_ms / max(1, self.config.frame_ms)))
        gate.reset()
        buffering = False
        chunks: list[Any] = []
        pre_roll: list[Any] = []
        pre_roll_max = max(1, int(800 / max(1, self.config.frame_ms)))
        try:
            await self.capture.start(self.config, device)
        except Exception as exc:
            with suppress(Exception):
                await self.emit(
                    "audio.barge_in.capture_failed",
                    {"error": type(exc).__name__},
                )
            return
        try:
            async for frame in self.capture.frames():
                if queue._cancel.is_set():
                    break
                result = gate.process_frame(frame)
                if result.get("below_energy_floor") and not buffering:
                    pre_roll.append(frame)
                    if len(pre_roll) > pre_roll_max:
                        pre_roll.pop(0)
                    continue
                event = result.get("event")
                if event == "speech_started":
                    buffering = True
                    chunks = list(pre_roll) + [frame]
                    pre_roll = []
                    continue
                if not buffering:
                    pre_roll.append(frame)
                    if len(pre_roll) > pre_roll_max:
                        pre_roll.pop(0)
                    continue
                chunks.append(frame)
                force_end = len(chunks) >= max_barge_frames
                if event == "speech_ended" or force_end:
                    pcm = np.concatenate(chunks) if chunks else None
                    buffering = False
                    chunks = []
                    gate.reset()
                    decision = await detector.evaluate(pcm)
                    if decision.get("interrupt"):
                        self.last_barge_reason = str(decision.get("reason") or "stop_keyword")
                        await queue.cancel()
                        await self.emit(
                            "audio.barge_in.detected",
                            {
                                "mode": "keyword",
                                "matched": True,
                                "grace": grace_done_at,
                                "reason": self.last_barge_reason,
                                "text_chars": len(decision.get("text") or ""),
                            },
                        )
                        if self.cancel_generation is not None:
                            try:
                                maybe = self.cancel_generation()
                                if asyncio.iscoroutine(maybe):
                                    await maybe
                            except Exception:
                                pass
                        break
        except Exception:
            return
        finally:
            with suppress(Exception):
                await self.capture.stop()

    async def _speak_with_barge_in(
        self,
        reply: str,
        req_id: str,
        device: AudioDevice,
        *,
        trace: LatencyTrace | None = None,
        monitor_only: bool = False,
        external_stop: asyncio.Event | None = None,
    ) -> tuple[SpeechResult, bool]:
        """Backward-compatible single-utterance barge-in (delegates to queue path)."""
        _ = external_stop
        if monitor_only:
            # Keep old tests that spy on capture/transcribe via this path.
            queue = TtsQueue(speech=self.speech, session_id=self.session_id, rate=self.speech_rate)
            self.active_tts_queue = queue
            # Never enqueue content; just run monitor until cancel/timeout.
            async def _idle() -> None:
                await asyncio.sleep(self.barge_in_max_ms / 1000.0 + 1.0)
                queue.close()

            idle = asyncio.create_task(_idle())
            mon = asyncio.create_task(self._monitor_stop_keyword(device, queue))
            try:
                await mon
            finally:
                idle.cancel()
                with suppress(asyncio.CancelledError, Exception):
                    await idle
            return SpeechResult(status=SpeechStatus.CANCELLED, duration_ms=0), bool(queue._cancel.is_set())
        return await self._play_chunks([reply or " "], req_id, device, trace=trace)
