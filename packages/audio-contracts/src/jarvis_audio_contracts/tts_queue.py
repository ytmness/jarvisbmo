"""Ordered, cancellable TTS playback queue over SpeechPort."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any

from jarvis_audio_contracts.models import SpeechRequest, SpeechResult, SpeechStatus
from jarvis_contracts.ids import new_id


OnFirstAudio = Callable[[], Awaitable[None] | None]


@dataclass
class TtsQueue:
    speech: Any
    session_id: str
    language: str = "es-MX"
    rate: int = 1
    voice_id: str | None = None
    _q: asyncio.Queue[str | None] = field(default_factory=asyncio.Queue)
    _cancel: asyncio.Event = field(default_factory=asyncio.Event)
    _started: bool = False
    first_audio: bool = False
    on_first_audio: OnFirstAudio | None = None
    results: list[SpeechResult] = field(default_factory=list)

    def enqueue(self, text: str) -> None:
        cleaned = " ".join((text or "").split()).strip()
        if cleaned and not self._cancel.is_set():
            self._q.put_nowait(cleaned)

    def close(self) -> None:
        self._q.put_nowait(None)

    async def cancel(self) -> None:
        self._cancel.set()
        try:
            await self.speech.stop()
        except Exception:
            pass
        while not self._q.empty():
            try:
                self._q.get_nowait()
            except Exception:
                break
        self._q.put_nowait(None)

    async def run(self) -> list[SpeechResult]:
        while True:
            item = await self._q.get()
            if item is None or self._cancel.is_set():
                break
            req = SpeechRequest(
                text=item,
                session_id=self.session_id,
                request_id=new_id("req"),
                language=self.language,
                rate=self.rate,
                voice_id=self.voice_id,
            )
            if not self.first_audio:
                self.first_audio = True
                if self.on_first_audio is not None:
                    maybe = self.on_first_audio()
                    if asyncio.iscoroutine(maybe) or isinstance(maybe, Awaitable):
                        await maybe  # type: ignore[arg-type]
            result = await self.speech.speak(req)
            self.results.append(result)
            if self._cancel.is_set() or getattr(result, "status", None) == SpeechStatus.CANCELLED:
                break
        return self.results
