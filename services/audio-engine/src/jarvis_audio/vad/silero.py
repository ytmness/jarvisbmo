from __future__ import annotations

from jarvis_audio.fakes import EnergyVad
from jarvis_audio_contracts.models import VadConfig

import numpy as np


class SileroVad:
    """Silero VAD via bundled ONNX (silero-vad package). Falls back to EnergyVad on import failure."""

    def __init__(self) -> None:
        self._fallback = EnergyVad()
        self._model = None
        self._get_speech_timestamps = None
        self._in_speech = False
        self._speech_ms = 0
        self._silence_ms = 0
        try:
            from silero_vad import load_silero_vad

            self._model = load_silero_vad(onnx=True)
        except Exception:
            self._model = None

    def reset(self) -> None:
        self._fallback.reset()
        self._in_speech = False
        self._speech_ms = 0
        self._silence_ms = 0

    def process_frame(self, frame: np.ndarray, sample_rate: int, config: VadConfig) -> dict:
        if self._model is None:
            return self._fallback.process_frame(frame, sample_rate, config)
        # Silero expects float32 16kHz chunk ~512 samples for 32ms
        if frame.dtype == np.int16:
            audio = frame.astype(np.float32) / 32768.0
        else:
            audio = frame.astype(np.float32)
        try:
            import torch

            tensor = torch.from_numpy(audio)
            prob = float(self._model(tensor, sample_rate).item())
        except Exception:
            return self._fallback.process_frame(frame, sample_rate, config)

        frame_ms = int(1000 * len(frame) / sample_rate)
        event = None
        if prob >= config.start_threshold:
            self._silence_ms = 0
            self._speech_ms += frame_ms
            if not self._in_speech and self._speech_ms >= config.min_speech_ms:
                self._in_speech = True
                event = "speech_started"
        elif self._in_speech:
            if prob < config.end_threshold:
                self._silence_ms += frame_ms
                if self._silence_ms >= config.silence_to_end_ms:
                    self._in_speech = False
                    event = "speech_ended"
                    self._speech_ms = 0
                    self._silence_ms = 0
        else:
            self._speech_ms = 0
        return {
            "in_speech": self._in_speech,
            "energy": prob,
            "event": event,
            "speech_ms": self._speech_ms,
            "silence_ms": self._silence_ms,
        }
