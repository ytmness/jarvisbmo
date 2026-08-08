"""Barge-in packages: VAD gate ≠ interruption intent."""

from jarvis_audio.interruption.detector import InterruptionIntentDetector
from jarvis_audio.interruption.vad_gate import VoiceActivityDetection

__all__ = ["InterruptionIntentDetector", "VoiceActivityDetection"]
