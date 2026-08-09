"""Interruption intent detection — keyword only, never raw VAD."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from jarvis_audio.voice_confirm import VoiceSleepMatcher, VoiceStopMatcher


@dataclass
class InterruptionIntentDetector:
    """Short local STT + vocab filter for barge-in phrases.

    Does not call Cursor. Does not treat ambient noise / echo as interrupt.
    Stop keywords cancel TTS; sleep phrases cancel TTS and request DORMANT.
    """

    transcriber: Any
    sample_rate: int
    model_name: str = "tiny"
    matcher: VoiceStopMatcher = field(default_factory=VoiceStopMatcher)
    sleep_matcher: VoiceSleepMatcher = field(default_factory=VoiceSleepMatcher)
    min_confidence: float = 0.0  # reserved; Whisper local may omit confidence
    min_pcm_samples: int = 0

    async def evaluate(self, pcm: Any) -> dict[str, Any]:
        if pcm is None or len(pcm) == 0:
            return {"interrupt": False, "reason": "empty"}
        if self.min_pcm_samples and len(pcm) < self.min_pcm_samples:
            return {"interrupt": False, "reason": "too_short"}
        from jarvis_audio_contracts.models import TranscriptionRequest
        from jarvis_contracts.ids import new_id

        tx = await self.transcriber.transcribe(
            pcm,
            self.sample_rate,
            TranscriptionRequest(
                utterance_id=new_id("utt"),
                model_name=self.model_name,
                language="es",
            ),
        )
        text = getattr(tx, "text", None) or ""
        conf = getattr(tx, "confidence", None)
        if conf is not None and float(conf) < self.min_confidence:
            return {"interrupt": False, "reason": "low_confidence", "text": text, "confidence": conf}
        if self.matcher.is_stop(text):
            return {"interrupt": True, "reason": "stop_keyword", "text": text, "confidence": conf}
        if self.sleep_matcher.is_sleep(text):
            return {"interrupt": True, "reason": "sleep_keyword", "text": text, "confidence": conf}
        return {"interrupt": False, "reason": "not_stop_phrase", "text": text, "confidence": conf}
