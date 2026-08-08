from __future__ import annotations

import re
import unicodedata


CONFIRM_PHRASES = frozenset(
    {
        "confirmar",
        "sí confirmar",
        "si confirmar",
        "confirma",
    }
)

REJECT_PHRASES = frozenset(
    {
        "cancelar",
        "no cancelar",
        "rechazar",
    }
)

# Full-utterance stop commands for barge-in (keyword mode). Keep "para" exact-only —
# it is too common as a normal Spanish word to match as a substring.
STOP_EXACT = frozenset(
    {
        "para",
        "detente",
        "stop",
        "basta",
        "calla",
        "callate",
        "silencio",
        "cancela",
        "cancelar",
        "para ya",
        "detente ya",
        "stop ya",
        "basta ya",
        "oye para",
        "oye detente",
        "ok para",
        "ok detente",
    }
)

STOP_SUBSTRINGS = (
    "detente",
    "deja de hablar",
    "callate",
    "para ya",
)

SLEEP_SUBSTRINGS = (
    "gracias jarvis",
    "puedes dormir",
    "eso es todo",
    "descansa",
    "ya no te necesito",
    "cierra conversacion",
    "cierra la conversacion",
    "duerme",
    "duermete",
)


def normalize_voice_text(text: str) -> str:
    text = unicodedata.normalize("NFKC", text).strip().lower()
    text = text.replace("á", "a").replace("é", "e").replace("í", "i").replace("ó", "o").replace("ú", "u")
    # Keep ñ distinction but strip other punctuation
    text = re.sub(r"[^\w\sñü]", " ", text, flags=re.UNICODE)
    text = re.sub(r"\s+", " ", text).strip()
    return text


class VoiceConfirmationMatcher:
    """Deterministic grammar for diagnostic voice confirmations. No LLM involved."""

    def classify(self, transcript: str) -> str:
        normalized = normalize_voice_text(transcript)
        if normalized in CONFIRM_PHRASES:
            return "accept"
        if normalized in REJECT_PHRASES:
            return "reject"
        return "ambiguous"


class VoiceStopMatcher:
    """Keyword barge-in: only intentional stop phrases cut TTS (not speaker bleed)."""

    def is_stop(self, transcript: str) -> bool:
        normalized = normalize_voice_text(transcript)
        if not normalized:
            return False
        if normalized in STOP_EXACT:
            return True
        return any(phrase in normalized for phrase in STOP_SUBSTRINGS)


class VoiceSleepMatcher:
    """Explicit end-of-conversation phrases → return to DORMANT."""

    def is_sleep(self, transcript: str) -> bool:
        normalized = normalize_voice_text(transcript)
        if not normalized:
            return False
        return any(phrase in normalized for phrase in SLEEP_SUBSTRINGS)

