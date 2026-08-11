"""Persona profile projections — Core owns identity; models consume bounded blocks."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from jarvis_ai_contracts.persona import JarvisPersona


class SoulProjection(BaseModel):
    model_config = ConfigDict(extra="forbid")

    formality: str = "neutral_professional"
    humor_level: str = "light_rare"
    conversational_style: str = "direct_helpful"
    work_personality: str = "precise_low_chatter"
    casual_personality: str = "warm_brief"
    uncertainty_style: str = "state_limits_clearly"
    proactive_level: str = "ask_before_acting"

    def to_block(self) -> str:
        return (
            f"SOUL: formalidad={self.formality}; humor={self.humor_level}; "
            f"conversación={self.conversational_style}; trabajo={self.work_personality}; "
            f"casual={self.casual_personality}; incertidumbre={self.uncertainty_style}; "
            f"proactividad={self.proactive_level}."
        )


class IdentityProjection(BaseModel):
    model_config = ConfigDict(extra="forbid")

    assistant_name: str = "Jarvis"
    personality_version: str = "1.0.0"
    primary_language: str = "es-MX"
    secondary_language: str = "en"
    limits: list[str] = Field(default_factory=list)

    def to_block(self, *, minimal: bool = False) -> str:
        if minimal:
            return f"IDENTITY: te llamas {self.assistant_name}."
        limits = "; ".join(self.limits) if self.limits else "ninguno listado"
        return (
            f"IDENTITY: te llamas {self.assistant_name} (v{self.personality_version}). "
            f"Idioma {self.primary_language}/{self.secondary_language}. Límites: {limits}."
        )


class UserProjection(BaseModel):
    model_config = ConfigDict(extra="forbid")

    preferred_address: str | None = None
    preferred_language: str | None = None
    verbosity_override: str | None = None
    formality_override: str | None = None
    acknowledgement_override: str | None = None

    def to_block(self) -> str:
        parts: list[str] = []
        if self.preferred_address:
            parts.append(f"llamar_usuario={self.preferred_address}")
        if self.preferred_language:
            parts.append(f"idioma={self.preferred_language}")
        if self.verbosity_override:
            parts.append(f"verbosity={self.verbosity_override}")
        if self.formality_override:
            parts.append(f"formality={self.formality_override}")
        if self.acknowledgement_override:
            parts.append(f"acks={self.acknowledgement_override}")
        if not parts:
            return "USER: (sin overrides)"
        return "USER: " + "; ".join(parts) + "."


class ResponseStyleProjection(BaseModel):
    model_config = ConfigDict(extra="forbid")

    default_verbosity: str = "concise"
    acknowledgement_style: str = "brief"
    address_style: str = "tú"
    interruption_style: str = "keyword_only"
    command_response_style: str = "acknowledge_and_execute"
    prompt_hint: str | None = None

    def to_block(self) -> str:
        hint = f" Hint: {self.prompt_hint}" if self.prompt_hint else ""
        return (
            f"RESPONSE_STYLE: verbosity={self.default_verbosity}; "
            f"acks={self.acknowledgement_style}; tratamiento={self.address_style}; "
            f"interrupt={self.interruption_style}; comandos={self.command_response_style}.{hint}"
        )


class PersonaProfile(BaseModel):
    """Facade over JarvisPersona + local overrides — authority stays in Core."""

    model_config = ConfigDict(extra="forbid")

    soul: SoulProjection = Field(default_factory=SoulProjection)
    identity: IdentityProjection = Field(default_factory=IdentityProjection)
    user: UserProjection = Field(default_factory=UserProjection)
    response_style: ResponseStyleProjection = Field(default_factory=ResponseStyleProjection)
    source_personality_version: str = "1.0.0"

    @classmethod
    def from_persona(
        cls,
        persona: JarvisPersona | None = None,
        *,
        overrides: dict[str, Any] | None = None,
        prompt_hint: str | None = None,
    ) -> PersonaProfile:
        p = persona or JarvisPersona()
        ov = dict(overrides or {})

        def _get(key: str, default: Any) -> Any:
            return ov.get(key, default)

        soul = SoulProjection(
            formality=str(_get("formality", p.formality)),
            humor_level=str(_get("humor_level", p.humor_level)),
            conversational_style=str(_get("conversational_style", p.conversational_style)),
            work_personality=str(_get("work_personality", p.work_personality)),
            casual_personality=str(_get("casual_personality", p.casual_personality)),
            uncertainty_style=str(_get("uncertainty_style", p.uncertainty_style)),
            proactive_level=str(_get("proactive_level", p.proactive_level)),
        )
        identity = IdentityProjection(
            assistant_name=str(_get("assistant_name", p.assistant_name)),
            personality_version=str(p.personality_version),
            primary_language=str(_get("primary_language", p.primary_language)),
            secondary_language=str(_get("secondary_language", p.secondary_language)),
            limits=list(p.limits),
        )
        user = UserProjection(
            preferred_address=ov.get("preferred_address"),
            preferred_language=ov.get("preferred_language") or ov.get("primary_language"),
            verbosity_override=ov.get("default_verbosity"),
            formality_override=ov.get("formality") if "formality" in ov else None,
            acknowledgement_override=ov.get("acknowledgement_style"),
        )
        style = ResponseStyleProjection(
            default_verbosity=str(_get("default_verbosity", p.default_verbosity)),
            acknowledgement_style=str(_get("acknowledgement_style", p.acknowledgement_style)),
            address_style=str(_get("address_style", p.address_style)),
            interruption_style=str(_get("interruption_style", p.interruption_style)),
            command_response_style=str(_get("command_response_style", p.command_response_style)),
            prompt_hint=prompt_hint,
        )
        return cls(
            soul=soul,
            identity=identity,
            user=user,
            response_style=style,
            source_personality_version=str(p.personality_version),
        )
