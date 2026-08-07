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
