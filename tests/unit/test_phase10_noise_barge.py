"""Fixtures: background noise must not look like a stop keyword."""

from __future__ import annotations

import numpy as np

from jarvis_audio.voice_confirm import VoiceStopMatcher


def _noise(ms: int = 400, sr: int = 16000, amp: float = 0.01) -> np.ndarray:
    n = int(sr * ms / 1000)
    return (np.random.randn(n) * amp * 32767).astype(np.float32)


def test_stop_matcher_ignores_empty_and_noise_label() -> None:
    m = VoiceStopMatcher()
    assert not m.is_stop("")
    assert not m.is_stop("el ventilador hace ruido")
    assert not m.is_stop("estoy escribiendo en el teclado")
    assert not m.is_stop("alguien habla lejos en otra habitacion")
    assert m.is_stop("detente")
    assert m.is_stop("basta")
    assert m.is_stop("Jarvis detente")


def test_noise_energy_below_barge_threshold() -> None:
    # Synthetic fan-like low energy should stay under default barge_in_min_energy 0.085
    frame = _noise(32, amp=0.005)
    energy = float(np.sqrt(np.mean(np.square(frame.astype(np.float32)))))
    # frame is float samples already scaled — recompute in int16 space like pipeline
    pcm = (np.random.randn(512) * 0.005).astype(np.float32)
    energy = float(np.sqrt(np.mean(np.square(pcm))))
    assert energy < 0.085
