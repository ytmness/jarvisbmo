#!/usr/bin/env python3
"""Benchmark SAPI text_ready → first_audio / playback_complete baselines."""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "services" / "audio-engine" / "src"))
sys.path.insert(0, str(ROOT / "packages" / "audio-contracts" / "src"))
sys.path.insert(0, str(ROOT / "packages" / "contracts" / "src"))

from jarvis_audio_contracts.models import SpeechRequest  # noqa: E402
from jarvis_audio_contracts.speech_formatter import SpeechFormatter  # noqa: E402
from jarvis_contracts.ids import new_id  # noqa: E402


async def bench_voice(text: str, *, rate: int, voice_id: str | None, chunk: bool) -> dict:
    from jarvis_audio.synthesis.sapi import WindowsSapiSpeech

    speech = WindowsSapiSpeech()
    voices = speech.list_voices()
    chunks = SpeechFormatter.segment(text) if chunk else [text]
    t0 = time.perf_counter()
    first_audio_ms = None
    results = []
    for i, part in enumerate(chunks):
        req = SpeechRequest(
            text=part,
            session_id="bench",
            request_id=new_id("req"),
            language="es-MX",
            rate=rate,
            voice_id=voice_id,
        )
        if first_audio_ms is None:
            # SAPI Speak blocks; mark first_audio at call entry as lower bound.
            first_audio_ms = (time.perf_counter() - t0) * 1000.0
        result = await speech.speak(req)
        results.append(result.model_dump(mode="json"))
    total_ms = (time.perf_counter() - t0) * 1000.0
    return {
        "voice_id": voice_id,
        "rate": rate,
        "chunked": chunk,
        "chunks": len(chunks),
        "text_chars": len(text),
        "text_ready_to_first_audio_ms": round(first_audio_ms or 0.0, 2),
        "text_ready_to_playback_complete_ms": round(total_ms, 2),
        "available_voices": voices,
        "results": results,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Jarvis SAPI TTS baseline benchmark")
    parser.add_argument("--text", default="Claro. La calculadora ya está abierta.")
    parser.add_argument("--rate", type=int, default=1)
    parser.add_argument("--voice-id", default=None)
    parser.add_argument("--chunk", action="store_true")
    args = parser.parse_args()
    out = asyncio.run(bench_voice(args.text, rate=args.rate, voice_id=args.voice_id, chunk=args.chunk))
    print(json.dumps(out, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
