"""External TTS engine evaluation notes (no GPL code in this product)."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class TtsEngineEvaluation:
    engine_id: str
    local: bool
    offline: bool
    windows: bool
    python_usable: bool
    spanish_or_es_mx: bool
    engine_license: str
    voice_license_notes: str
    commercial_compatible: bool
    streaming_or_incremental: bool
    first_audio_latency_notes: str
    status: str  # candidate | rejected | license_incompatible_for_current_product_policy
    notes: str = ""
    tags: list[str] = field(default_factory=list)


EVALUATIONS: list[TtsEngineEvaluation] = [
    TtsEngineEvaluation(
        engine_id="windows_sapi",
        local=True,
        offline=True,
        windows=True,
        python_usable=True,
        spanish_or_es_mx=True,
        engine_license="OS component",
        voice_license_notes="OS-provided (Sabina es-MX); no redistribution of binaries",
        commercial_compatible=True,
        streaming_or_incremental=False,
        first_audio_latency_notes="Baseline via scripts/tts_benchmark.py; Speak() is blocking",
        status="candidate",
        notes="Current production backend. Optimize chunking/style before replacing.",
        tags=["production"],
    ),
    TtsEngineEvaluation(
        engine_id="piper1-gpl",
        local=True,
        offline=True,
        windows=True,
        python_usable=True,
        spanish_or_es_mx=True,
        engine_license="GPL-3.0",
        voice_license_notes="Voice assets (e.g. es_MX) often MIT — evaluated separately from engine",
        commercial_compatible=False,
        streaming_or_incremental=True,
        first_audio_latency_notes="Neural quality high; not measured in-product",
        status="license_incompatible_for_current_product_policy",
        notes=(
            "OHF-Voice/piper1-gpl must not be a Jarvis dependency, must not be distributed, "
            "and must not be copied into this repository. External research only."
        ),
        tags=["research_only", "no_dependency"],
    ),
]
