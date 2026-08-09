from __future__ import annotations

import asyncio
import threading
from datetime import datetime, timezone
from pathlib import Path

import pythoncom
import win32com.client

from jarvis_audio_contracts.models import SpeechRequest, SpeechResult, SpeechStatus, utc_now


class WindowsSapiSpeech:
    """Windows SAPI TTS via COM. No shell, no PowerShell interpolation."""

    def __init__(self, preferred_language: str = "es-MX") -> None:
        self.preferred_language = preferred_language
        # Cross-thread cancel: speak() runs in asyncio.to_thread; asyncio.Event is not safe there.
        self._stop = threading.Event()

    def list_voices(self) -> list[dict]:
        pythoncom.CoInitialize()
        try:
            voice = win32com.client.Dispatch("SAPI.SpVoice")
            voices = voice.GetVoices()
            out = []
            for i in range(voices.Count):
                v = voices.Item(i)
                desc = v.GetDescription()
                # Attribute LCID may vary; parse from description when possible
                lang = "und"
                if "es-MX" in desc or "Spanish" in desc or "Sabina" in desc:
                    lang = "es-MX"
                elif "en-US" in desc or "Zira" in desc or "David" in desc:
                    lang = "en-US"
                out.append({"voice_id": desc, "name": desc, "language": lang, "index": i})
            return out
        finally:
            pythoncom.CoUninitialize()

    def _select_voice(self, voice: object, voice_id: str | None) -> str:
        voices = voice.GetVoices()
        preferred = None
        fallback = None
        for i in range(voices.Count):
            v = voices.Item(i)
            desc = v.GetDescription()
            if fallback is None:
                fallback = (i, desc)
            if voice_id and desc == voice_id:
                voice.Voice = v
                return desc
            if preferred is None and ("Sabina" in desc or "es-MX" in desc):
                preferred = (i, desc)
        chosen = preferred or fallback
        if chosen is None:
            raise RuntimeError("VOICE_MISSING")
        voice.Voice = voices.Item(chosen[0])
        return chosen[1]

    async def speak(self, request: SpeechRequest) -> SpeechResult:
        self._stop.clear()
        started = utc_now()

        def _speak() -> SpeechResult:
            pythoncom.CoInitialize()
            try:
                voice = win32com.client.Dispatch("SAPI.SpVoice")
                used = self._select_voice(voice, request.voice_id)
                voice.Rate = int(request.rate)
                voice.Volume = int(request.volume)
                # 1 = async. RunningState is unreliable right after Speak returns,
                # so poll WaitUntilDone instead of reading it.
                voice.Speak(str(request.text), 1)
                while True:
                    if self._stop.is_set():
                        voice.Speak("", 2)  # purge/stop
                        finished = datetime.now(timezone.utc)
                        return SpeechResult(
                            status=SpeechStatus.CANCELLED,
                            voice_used=used,
                            started_at=started,
                            finished_at=finished,
                            duration_ms=int((finished - started).total_seconds() * 1000),
                        )
                    done = bool(voice.WaitUntilDone(50))
                    pythoncom.PumpWaitingMessages()
                    if done:
                        break
                finished = datetime.now(timezone.utc)
                return SpeechResult(
                    status=SpeechStatus.COMPLETED,
                    voice_used=used,
                    started_at=started,
                    finished_at=finished,
                    duration_ms=int((finished - started).total_seconds() * 1000),
                )
            except Exception as exc:  # noqa: BLE001
                code = "VOICE_MISSING" if "VOICE_MISSING" in str(exc) else "TTS_FAILED"
                return SpeechResult(
                    status=SpeechStatus.VOICE_MISSING if code == "VOICE_MISSING" else SpeechStatus.ERROR,
                    started_at=started,
                    finished_at=datetime.now(timezone.utc),
                    error_code=code,
                    error_message=str(exc),
                )
            finally:
                pythoncom.CoUninitialize()

        return await asyncio.to_thread(_speak)

    async def stop(self) -> None:
        self._stop.set()

    async def synthesize_to_wav(self, text: str, path: Path, voice_id: str | None = None) -> Path:
        path.parent.mkdir(parents=True, exist_ok=True)

        def _write() -> Path:
            pythoncom.CoInitialize()
            try:
                voice = win32com.client.Dispatch("SAPI.SpVoice")
                self._select_voice(voice, voice_id)
                stream = win32com.client.Dispatch("SAPI.SpFileStream")
                stream.Open(str(path), 3)  # SSFMCreateForWrite
                old = voice.AudioOutputStream
                voice.AudioOutputStream = stream
                voice.Speak(str(text), 0)
                voice.AudioOutputStream = old
                stream.Close()
                return path
            finally:
                pythoncom.CoUninitialize()

        return await asyncio.to_thread(_write)
