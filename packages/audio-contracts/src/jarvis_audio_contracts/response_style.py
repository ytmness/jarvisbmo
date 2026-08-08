"""Response verbosity / phrasing policy based on intent class."""

from __future__ import annotations

from enum import StrEnum


class ResponseStyleClass(StrEnum):
    COMMAND = "command"
    FACTUAL = "factual"
    RESEARCH = "research"
    DEVELOPER = "developer"
    ERROR = "error"
    CONVERSATION = "conversation"


class ResponseStyle(StrEnum):
    TERSE = "terse"
    NORMAL = "normal"
    DETAILED = "detailed"


class ResponseStylePolicy:
    acknowledgements = {
        ResponseStyleClass.COMMAND: ("Listo.", "Claro.", "Hecho."),
        ResponseStyleClass.FACTUAL: ("De acuerdo.",),
        ResponseStyleClass.RESEARCH: ("Encontré esto.",),
        ResponseStyleClass.DEVELOPER: ("Te resumo.",),
        ResponseStyleClass.ERROR: ("No pude completarlo.",),
        ResponseStyleClass.CONVERSATION: ("Entendido.",),
    }

    def choose_class(self, *, style_class: str | None = None, intent: str | None = None) -> ResponseStyleClass:
        if style_class:
            try:
                return ResponseStyleClass(style_class)
            except ValueError:
                pass
        mapping = {
            "app.open": ResponseStyleClass.COMMAND,
            "app.close_safe": ResponseStyleClass.COMMAND,
            "window.focus": ResponseStyleClass.COMMAND,
            "audio.volume.set": ResponseStyleClass.COMMAND,
            "sleep": ResponseStyleClass.COMMAND,
            "stop": ResponseStyleClass.COMMAND,
            "audio.stop": ResponseStyleClass.COMMAND,
        }
        if intent in mapping:
            return mapping[intent]
        return ResponseStyleClass.CONVERSATION

    def verbosity(self, style_class: ResponseStyleClass) -> ResponseStyle:
        if style_class == ResponseStyleClass.COMMAND:
            return ResponseStyle.TERSE
        if style_class in {ResponseStyleClass.RESEARCH, ResponseStyleClass.DEVELOPER}:
            return ResponseStyle.DETAILED
        return ResponseStyle.NORMAL

    def acknowledge(self, style_class: ResponseStyleClass) -> str:
        opts = self.acknowledgements.get(style_class) or ("Listo.",)
        return opts[0]

    def prompt_hint(self, style_class: ResponseStyleClass) -> str:
        hints = {
            ResponseStyleClass.COMMAND: "Estilo: una sola frase corta de acuse tras ejecutar (p. ej. «Listo.»).",
            ResponseStyleClass.FACTUAL: "Estilo: 1 a 3 frases hablables con el hecho pedido.",
            ResponseStyleClass.RESEARCH: "Estilo: resumen claro basado en evidencia; menciona la fuente.",
            ResponseStyleClass.DEVELOPER: "Estilo: técnico y preciso, sin markdown hablado.",
            ResponseStyleClass.ERROR: "Estilo: causa concreta y accionable; nunca digas que no puedes controlar Windows si la tool existe.",
            ResponseStyleClass.CONVERSATION: "Estilo: 2 a 5 frases hablables.",
        }
        return hints[style_class]

    # Back-compat for earlier API
    def choose(self, *, intent: str | None = None, transcript: str | None = None) -> ResponseStyle:
        cls = self.choose_class(intent=intent)
        if transcript:
            low = transcript.lower()
            if any(h in low for h in ("explica", "por qué", "cómo funciona", "detalla")):
                return ResponseStyle.DETAILED
        return self.verbosity(cls)
