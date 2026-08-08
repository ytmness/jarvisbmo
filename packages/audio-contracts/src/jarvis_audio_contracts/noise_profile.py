"""Ephemeral noise floor profile for barge-in / VAD adaptation."""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np


@dataclass
class NoiseProfile:
    """Local/ephemeral ambient noise estimate — never persisted with PCM.

    Conservative by design: the floor is only considered usable once
    `min_samples` pre-speech frames have been observed. A half-calibrated
    profile must never raise the barge-in threshold, or a real
    "detente" would be ignored.
    """

    sample_count: int = 0
    floor: float = 0.0
    peak: float = 0.0
    samples: list[float] = field(default_factory=list)
    max_samples: int = 32
    min_samples: int = 8

    @property
    def ready(self) -> bool:
        return len(self.samples) >= self.min_samples

    def observe(self, frame: np.ndarray) -> float:
        energy = float(np.sqrt(np.mean(np.square(frame.astype(np.float32)))))
        self.samples.append(energy)
        if len(self.samples) > self.max_samples:
            self.samples.pop(0)
        self.sample_count += 1
        self.floor = float(np.median(self.samples)) if self.ready else 0.0
        self.peak = max(self.peak, energy)
        return energy

    def adaptive_min_energy(self, configured: float, *, multiplier: float = 1.5) -> float:
        if not self.ready:
            return float(configured)
        # Explicit 0 disables the energy gate (tests / opt-out); never raise it.
        if float(configured) <= 0.0:
            return float(configured)
        return max(float(configured), self.floor * multiplier)

    def reset(self) -> None:
        self.samples.clear()
        self.sample_count = 0
        self.floor = 0.0
        self.peak = 0.0

    def to_public(self) -> dict[str, float | int | bool]:
        return {
            "sample_count": self.sample_count,
            "floor": round(self.floor, 5),
            "peak": round(self.peak, 5),
            "ready": self.ready,
        }
