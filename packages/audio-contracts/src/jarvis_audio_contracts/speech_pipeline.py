"""Named SpeechResponsePipeline façade over SentenceSegmenter + TtsQueue."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from jarvis_audio_contracts.speech_formatter import SpeechFormatter, split_sentences
from jarvis_audio_contracts.tts_queue import TtsQueue


class SentenceSegmenter:
    """Alias façade for SpeechFormatter sentence packing."""

    def __init__(self, *, min_chars: int = 12, max_chars: int = 280) -> None:
        self._fmt = SpeechFormatter(min_chars=min_chars, max_chars=max_chars)

    def split(self, text: str) -> list[str]:
        return split_sentences(text)

    def segment(self, text: str) -> list[str]:
        return SpeechFormatter.segment(text)

    def feed(self, full_text: str) -> list[str]:
        return self._fmt.feed(full_text)

    def finalize(self, full_text: str) -> list[str]:
        return self._fmt.finalize(full_text)

    def reset(self) -> None:
        self._fmt.reset()


@dataclass
class PlaybackController:
    queue: TtsQueue

    def enqueue(self, text: str) -> None:
        self.queue.enqueue(text)

    def close(self) -> None:
        self.queue.close()

    async def cancel(self) -> None:
        await self.queue.cancel()

    async def run(self) -> list[Any]:
        return await self.queue.run()


@dataclass
class SpeechResponsePipeline:
    speech: Any
    session_id: str
    rate: int = 1
    segmenter: SentenceSegmenter | None = None

    def __post_init__(self) -> None:
        if self.segmenter is None:
            self.segmenter = SentenceSegmenter()

    def build_controller(self, *, on_first_audio=None) -> PlaybackController:
        q = TtsQueue(
            speech=self.speech,
            session_id=self.session_id,
            rate=self.rate,
            on_first_audio=on_first_audio,
        )
        return PlaybackController(queue=q)

    def chunks_for(self, text: str) -> list[str]:
        assert self.segmenter is not None
        return self.segmenter.segment(text) or ([text] if text else [])
