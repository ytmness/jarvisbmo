"""Jarvis persona configuration (identity belongs to Core, not the model)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, ConfigDict, Field


class VoicePersona(BaseModel):
    model_config = ConfigDict(extra="forbid")

    preferred_locale: str = "es-MX"
    speech_rate: int = 1
    acknowledgement_style: str = "brief"
    verbosity: str = "normal"
    pause_policy: str = "sentence"
    interruption_behavior: str = "keyword"
    conversational_cadence: str = "measured"


class JarvisPersona(BaseModel):
    model_config = ConfigDict(extra="forbid")

    assistant_name: str = "Jarvis"
    primary_language: str = "es-MX"
    secondary_language: str = "en"
    address_style: str = "tú"
    formality: str = "neutral_professional"
    default_verbosity: str = "concise"
    humor_level: str = "light_rare"
    acknowledgement_style: str = "brief"
    command_response_style: str = "acknowledge_and_execute"
    conversational_style: str = "direct_helpful"
    proactive_level: str = "ask_before_acting"
    interruption_style: str = "keyword_only"
    uncertainty_style: str = "state_limits_clearly"
    personality_version: str = "1.0.0"
    work_personality: str = "precise_low_chatter"
    casual_personality: str = "warm_brief"
    limits: list[str] = Field(
        default_factory=lambda: [
            "no unrestricted shell",
            "no coordinate mouse",
            "no automatic merge/push",
            "memory writes intentional only",
            "vision read-only",
        ]
    )
    voice: VoicePersona = Field(default_factory=VoicePersona)

    # Back-compat aliases used by earlier YAML
    @property
    def name(self) -> str:
        return self.assistant_name

    def to_instructions_block(self) -> str:
        limits = "; ".join(self.limits)
        return (
            f"Persona formal: te llamas {self.assistant_name}. Idioma principal {self.primary_language} "
            f"(secundario {self.secondary_language}). Tratamiento {self.address_style}. "
            f"Formalidad {self.formality}; verbosidad {self.default_verbosity}. "
            f"Humor {self.humor_level}. Acks {self.acknowledgement_style}. "
            f"Comandos: {self.command_response_style}. Conversación: {self.conversational_style}. "
            f"Proactividad {self.proactive_level}. Interrupciones {self.interruption_style}. "
            f"Incertidumbre: {self.uncertainty_style}. "
            f"En trabajo: {self.work_personality}. Casual: {self.casual_personality}. "
            f"Versión de personalidad {self.personality_version}. Límites: {limits}."
        )


def load_persona(path: Path | None = None) -> JarvisPersona:
    if path is None or not path.exists():
        return JarvisPersona()
    data: dict[str, Any] = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    # Map legacy keys
    if "name" in data and "assistant_name" not in data:
        data["assistant_name"] = data.pop("name")
    if "response_length" in data and "default_verbosity" not in data:
        data["default_verbosity"] = data.pop("response_length")
    if "humor" in data and "humor_level" not in data:
        data["humor_level"] = data.pop("humor")
    if "command_behavior" in data and "command_response_style" not in data:
        data["command_response_style"] = data.pop("command_behavior")
    if "proactive_behavior" in data and "proactive_level" not in data:
        data["proactive_level"] = data.pop("proactive_behavior")
    data.pop("tone", None)
    data.pop("vocabulary", None)
    return JarvisPersona.model_validate(data)


def default_persona_path(root: Path) -> Path:
    return root / "config" / "persona" / "jarvis.yaml"
