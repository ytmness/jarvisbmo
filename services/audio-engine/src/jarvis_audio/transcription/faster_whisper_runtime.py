from __future__ import annotations

import asyncio
import time
from pathlib import Path

import numpy as np

from jarvis_audio_contracts.models import (
    TranscriptionRequest,
    TranscriptionResult,
    TranscriptionStatus,
)


class FasterWhisperTranscriber:
    def __init__(self, models_root: Path, *, download_forbidden: bool = True) -> None:
        self.models_root = models_root
        self.download_forbidden = download_forbidden
        self._models: dict[str, object] = {}

    def _load(self, model_name: str):
        if model_name in self._models:
            return self._models[model_name]
        # Prefer verified local path under models_root/<name>
        candidate = self.models_root / model_name
        manifest = self.models_root / f"{model_name}.manifest.json"
        if not candidate.exists() and not manifest.exists():
            raise FileNotFoundError("MODEL_MISSING")
        model_path = candidate
        if manifest.exists():
            import json

            data = json.loads(manifest.read_text(encoding="utf-8"))
            if data.get("path"):
                model_path = Path(data["path"])
            if not data.get("verified"):
                raise RuntimeError("MODEL_NOT_VERIFIED")
        if not model_path.exists():
            raise FileNotFoundError("MODEL_MISSING")
        from faster_whisper import WhisperModel

        # local_files_only prevents unexpected downloads
        model = WhisperModel(str(model_path), device="cpu", compute_type="int8", local_files_only=True)
        self._models[model_name] = model
        return model

    async def transcribe(
        self,
        audio: np.ndarray,
        sample_rate: int,
        request: TranscriptionRequest,
    ) -> TranscriptionResult:
        started = time.perf_counter()
        try:
            model = await asyncio.to_thread(self._load, request.model_name)
        except FileNotFoundError:
            return TranscriptionResult(
                utterance_id=request.utterance_id,
                status=TranscriptionStatus.MODEL_MISSING,
                error_code="MODEL_MISSING",
                error_message="Whisper model is not installed locally",
            )
        except Exception as exc:  # noqa: BLE001
            return TranscriptionResult(
                utterance_id=request.utterance_id,
                status=TranscriptionStatus.ERROR,
                error_code="MODEL_LOAD_FAILED",
                error_message=str(exc),
            )

        # Convert int16 to float32 [-1,1]
        if audio.dtype == np.int16:
            audio_f = audio.astype(np.float32) / 32768.0
        else:
            audio_f = audio.astype(np.float32)

        def _run():
            segments, info = model.transcribe(
                audio_f,
                language=request.language if request.language_mode == "fixed" else None,
                beam_size=request.beam_size,
                vad_filter=False,
                initial_prompt=request.technical_prompt,
            )
            segs = []
            texts = []
            for s in segments:
                texts.append(s.text.strip())
                segs.append(
                    {
                        "start": s.start,
                        "end": s.end,
                        "text": s.text.strip(),
                    }
                )
            return " ".join(texts).strip(), getattr(info, "language", request.language), segs

        try:
            text, lang, segs = await asyncio.wait_for(
                asyncio.to_thread(_run),
                timeout=max(0.1, request.deadline_ms / 1000.0),
            )
        except asyncio.TimeoutError:
            return TranscriptionResult(
                utterance_id=request.utterance_id,
                status=TranscriptionStatus.TIMEOUT,
                error_code="TRANSCRIPTION_TIMEOUT",
                error_message="Transcription deadline exceeded",
            )
        except asyncio.CancelledError:
            return TranscriptionResult(
                utterance_id=request.utterance_id,
                status=TranscriptionStatus.CANCELLED,
                error_code="CANCELLED",
                error_message="Transcription cancelled",
            )
        except Exception as exc:  # noqa: BLE001
            return TranscriptionResult(
                utterance_id=request.utterance_id,
                status=TranscriptionStatus.ERROR,
                error_code="TRANSCRIPTION_FAILED",
                error_message=str(exc),
            )

        infer_ms = int((time.perf_counter() - started) * 1000)
        audio_ms = int(1000 * len(audio) / sample_rate) if sample_rate else 0
        rtf = (infer_ms / audio_ms) if audio_ms else None
        return TranscriptionResult(
            utterance_id=request.utterance_id,
            status=TranscriptionStatus.COMPLETED,
            text=text,
            language=lang,
            audio_duration_ms=audio_ms,
            inference_duration_ms=infer_ms,
            real_time_factor=rtf,
            segments=segs,
        )
