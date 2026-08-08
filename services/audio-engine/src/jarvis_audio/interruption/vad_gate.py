"""Separated Voice Activity Detection helpers for barge-in (not interruption intent)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np


@dataclass
class VoiceActivityDetection:
    """Frame-level speech likelihood — NEVER decides to interrupt by itself."""

    vad: Any
    sample_rate: int
    config: Any
    min_energy: float = 0.085

    def reset(self) -> None:
        self.vad.reset()

    def process_frame(self, frame: np.ndarray) -> dict[str, Any]:
        energy = float(np.sqrt(np.mean(np.square(frame.astype(np.float32)))))
        below = energy < self.min_energy
        result = self.vad.process_frame(frame, self.sample_rate, self.config)
        result = dict(result) if isinstance(result, dict) else {"event": result}
        result["energy"] = energy
        result["below_energy_floor"] = below
        return result
