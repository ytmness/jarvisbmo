"""VoiceAssetManifest — engine and voice licenses evaluated independently."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class VoiceAssetManifest:
    voice_id: str
    language: str
    locale: str
    speaker: str
    model_format: str
    source: str
    license: str
    attribution_requirements: str = ""
    commercial_use_allowed: bool = False
    redistribution_allowed: bool = False
    model_hash: str | None = None

    def validate_for_production(self) -> None:
        lic = (self.license or "").strip().lower()
        if not lic or lic in {"unknown", "n/a"}:
            raise ValueError("VOICE_LICENSE_UNKNOWN")
        for banned in ("noncommercial", "non-commercial", "cc-by-nc", "agpl", "gpl-3"):
            if banned in lic:
                raise ValueError(f"VOICE_LICENSE_INCOMPATIBLE: {banned}")
        if not self.commercial_use_allowed:
            raise ValueError("VOICE_COMMERCIAL_USE_DENIED")


# Built-in Windows SAPI voices are OS-provided — no neural asset redistribution.
WINDOWS_SAPI_SABINA = VoiceAssetManifest(
    voice_id="sapi:es-MX-Sabina",
    language="es",
    locale="es-MX",
    speaker="Sabina",
    model_format="windows_sapi",
    source="Microsoft Windows Speech API",
    license="OS-redistributed-component",
    commercial_use_allowed=True,
    redistribution_allowed=False,
    attribution_requirements="Use via Windows SAPI only; do not bundle voice binaries.",
)
