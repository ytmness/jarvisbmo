from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from typing import Any

import numpy as np

from jarvis_audio.ports import CapturePort, DeviceEnumeratorPort, SpeechPort, TranscriberPort, VadPort
from jarvis_audio.voice_confirm import VoiceConfirmationMatcher
from jarvis_audio_contracts.models import (
    AudioCaptureConfig,
    AudioDevice,
    SpeechRequest,
    TranscriptionRequest,
    TranscriptionStatus,
    Utterance,
    UtteranceCloseReason,
    utc_now,
)
from jarvis_contracts.enums import AssistantState
from jarvis_contracts.ids import new_id
from jarvis_contracts.models import EventEnvelope
from jarvis_events.bus import EventBus
from jarvis_state.machine import StateMachine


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
    ai_ask: Any | None = None
    _task: asyncio.Task | None = None
    _cancel: asyncio.Event = field(default_factory=asyncio.Event)
    _selected_input: AudioDevice | None = None
    _speaking: bool = False
    last_transcript: str | None = None
    pending_confirmation_action: dict[str, Any] | None = None
    tts_max_chars: int = 800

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
        if self.state_machine.state not in {AssistantState.IDLE, AssistantState.CANCELLED}:
            try:
                await self.state_machine.cancel()
                await self.state_machine.recover()
            except Exception:
                if self.state_machine.state != AssistantState.IDLE:
                    # force recovery path
                    self.state_machine.state = AssistantState.IDLE

    async def push_to_talk(self) -> dict[str, Any]:
        if self._task and not self._task.done():
            raise RuntimeError("PIPELINE_BUSY")
        self._cancel.clear()
        device = self._selected_input or self.select_device(self.config.device_signature)
        await self.emit("audio.device.selected", {"signature": device.signature, "name": device.name})
        await self.state_machine.transition(AssistantState.LISTENING, reason="ptt_start")
        await self.emit("audio.capture.started", {"sample_rate": self.config.sample_rate})

        pcm_chunks: list[np.ndarray] = []
        overflows = 0
        utterance = Utterance(session_id=self.session_id, started_at=utc_now(), sample_rate=self.config.sample_rate)
        self.vad.reset()
        speech_started = False
        max_frames = int(self.config.max_duration_ms / self.config.frame_ms)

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
                pcm_chunks.append(frame)
                result = self.vad.process_frame(frame, self.config.sample_rate, self.config.vad)
                if result.get("event") == "speech_started":
                    speech_started = True
                    await self.emit("audio.speech.started", {"utterance_id": utterance.utterance_id})
                if result.get("event") == "speech_ended" and speech_started:
                    utterance.close_reason = UtteranceCloseReason.VAD_SILENCE
                    await self.emit("audio.speech.ended", {"utterance_id": utterance.utterance_id})
                    break
                if frame_i >= max_frames:
                    utterance.close_reason = UtteranceCloseReason.MAX_DURATION
                    utterance.truncated = True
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
        await self.emit("audio.transcription.started", {"utterance_id": utterance.utterance_id, "model": self.model_name})
        tx_req = TranscriptionRequest(utterance_id=utterance.utterance_id, model_name=self.model_name, language="es")
        tx = await self.transcriber.transcribe(audio, self.config.sample_rate, tx_req)
        if tx.status != TranscriptionStatus.COMPLETED:
            await self.emit(
                "audio.transcription.failed",
                {"utterance_id": utterance.utterance_id, "error_code": tx.error_code},
            )
            await self.state_machine.transition(AssistantState.IDLE, reason="transcription_failed")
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

        # Voice confirmation path for diagnostic L2
        if self.pending_confirmation_action is not None:
            decision = self.voice_matcher.classify(tx.text or "")
            await self.state_machine.transition(AssistantState.THINKING, reason="voice_confirm_eval")
            await self.state_machine.transition(AssistantState.WAITING_CONFIRMATION, reason="await_programmatic")
            # Stay in WAITING so caller can accept/reject deterministically.
            # Ambiguous → ask again (reprompt flag).
            return {
                "status": "voice_confirmation",
                "decision": decision,
                "reprompt": decision == "ambiguous",
                "transcript_chars": len(tx.text or ""),
                "pending": {
                    "action_id": self.pending_confirmation_action.get("action_id"),
                    "tool_id": self.pending_confirmation_action.get("tool_id"),
                    "confirmation_id": self.pending_confirmation_action.get("confirmation_id"),
                    "challenge": self.pending_confirmation_action.get("challenge"),
                },
            }

        await self.state_machine.transition(AssistantState.THINKING, reason="ai_or_local_reply")
        req_id = new_id("req")
        reply: str
        ai_meta: dict[str, Any] | None = None
        if self.ai_ask is not None:
            ai_meta = await self.ai_ask(tx.text or "")
            reply = ai_meta.get("speak_text") or (
                "El servicio de razonamiento no está disponible."
                if ai_meta.get("status") == "unavailable"
                else "Respuesta lista pero demasiado larga para leer en voz alta."
                if ai_meta.get("truncated_for_tts")
                else "Listo."
            )
            # Orchestrator may already have moved state; normalize before speak
            if self.state_machine.state == AssistantState.IDLE:
                await self.state_machine.transition(AssistantState.SPEAKING, reason="tts")
            elif self.state_machine.state == AssistantState.THINKING:
                await self.state_machine.transition(AssistantState.SPEAKING, reason="tts")
            elif self.state_machine.state != AssistantState.SPEAKING:
                # recover to speaking if possible
                if self.state_machine.state in {AssistantState.CANCELLED, AssistantState.ERROR}:
                    await self.state_machine.recover()
                    await self.state_machine.transition(AssistantState.SPEAKING, reason="tts")
        else:
            reply = f"Entendí: {(tx.text or '')[:120]}"
            await self.state_machine.transition(AssistantState.SPEAKING, reason="tts")

        if len(reply) > self.tts_max_chars:
            reply = reply[: self.tts_max_chars]

        self._speaking = True
        await self.emit("audio.tts.started", {"request_id": req_id, "chars": len(reply)})
        speech = await self.speech.speak(
            SpeechRequest(text=reply, session_id=self.session_id, request_id=req_id, language="es-MX")
        )
        self._speaking = False
        if speech.status.value == "cancelled":
            await self.emit("audio.tts.cancelled", {"request_id": req_id})
        elif speech.status.value == "completed":
            await self.emit("audio.tts.completed", {"request_id": req_id, "voice": speech.voice_used})
        else:
            await self.emit("audio.tts.failed", {"request_id": req_id, "error_code": speech.error_code})
        if self.state_machine.state != AssistantState.IDLE:
            await self.state_machine.transition(AssistantState.IDLE, reason="done")
        return {
            "status": "completed",
            "transcript_chars": len(tx.text or ""),
            "reply_chars": len(reply),
            "speech_status": speech.status.value,
            "rtf": tx.real_time_factor,
            "ai": {
                "status": ai_meta.get("status") if ai_meta else "local_echo",
                "execution_id": ai_meta.get("execution_id") if ai_meta else None,
            },
        }
