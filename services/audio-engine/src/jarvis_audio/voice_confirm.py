from __future__ import annotations

import re
import unicodedata


# Short affirmations — only for diagnostic challenge "confirmar" (PERMISSIONS / VOICE_CONFIRMATIONS).
CONFIRM_PHRASES = frozenset(
    {
        "confirmar",
        "sí confirmar",
        "si confirmar",
        "confirma",
        "si",
        "sí",
        "ok",
        "vale",
        "adelante",
        "hazlo",
        "de acuerdo",
        "claro",
        "si quiero",
        "sí quiero",
        "si dale",
        "dale",
    }
)

REJECT_PHRASES = frozenset(
    {
        "cancelar",
        "no cancelar",
        "rechazar",
        "no",
        "nop",
        "mejor no",
        "no quiero",
    }
)

# Full-utterance stop commands for barge-in (keyword mode). Keep "para" exact-only —
# it is too common as a normal Spanish word to match as a substring.
STOP_EXACT = frozenset(
    {
        "para",
        "detente",
        "detenerse",
        "detenerte",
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
        "cerrate",
        "callate ya",
    }
)

STOP_SUBSTRINGS = (
    "detente",
    "detenerse",
    "detenerte",
    "deja de hablar",
    "callate",
    "para ya",
    "jarvis detente",
    "oye detente",
    "puedes parar",
    "deja de hablar",
    "callate por favor",
)

SLEEP_SUBSTRINGS = (
    "gracias jarvis",
    "puedes dormir",
    "puedes dormirte",
    "puedes descansar",
    "eso es todo",
    "descansa",
    "ya no te necesito",
    "cierra conversacion",
    "cierra la conversacion",
    "vete a dormir",
    "ve a dormir",
    "a dormir",
    "en reposo",
    "modo reposo",
    "entra en reposo",
    "ponerte en reposo",
    "ponte en reposo",
)

# Conjugations / stem — STT often yields «duerma», «duermas», «dormir», etc.
_SLEEP_STEM_RE = re.compile(
    r"(?i)\b("
    r"duerm\w*"  # duerme, duerma, duermas, duermete...
    r"|dormi\w*"  # dormir, dormirte, dormirse, dormirme...
    r"|dormir"
    r"|reposo"
    r"|descans(?:a|ar|e|en|emos)"  # not bare 'descanso' inside longer unrelated phrases only via stem
    r")\b"
)


def normalize_voice_text(text: str) -> str:
    text = unicodedata.normalize("NFKC", text).strip().lower()
    text = text.replace("á", "a").replace("é", "e").replace("í", "i").replace("ó", "o").replace("ú", "u")
    # Keep ñ distinction but strip other punctuation
    text = re.sub(r"[^\w\sñü]", " ", text, flags=re.UNICODE)
    text = re.sub(r"\s+", " ", text).strip()
    return text


class VoiceConfirmationMatcher:
    """Deterministic grammar for voice confirmations. No LLM involved.

    - Diagnostic L2 (`expected_challenge == confirmar`): short Sí / confirmar.
    - Product L2: must match the contextual Spanish challenge (e.g. ``confirmo cerrar
      calculadora``), with light STT tolerance — not a bare «sí» (PERMISSIONS.md).
    """

    def classify(self, transcript: str, *, expected_challenge: str | None = None) -> str:
        normalized = normalize_voice_text(transcript)
        if not normalized:
            return "ambiguous"
        if normalized in REJECT_PHRASES:
            return "reject"

        expected = normalize_voice_text(expected_challenge or "").replace(".", " ")
        expected = re.sub(r"\s+", " ", expected).strip()

        if expected and expected != "confirmar":
            if normalized == expected:
                return "accept"
            # STT often drops or garbles middle words; require confirmo/confirma + content overlap.
            if normalized.startswith("confirmo") or normalized.startswith("confirma"):
                exp_words = set(expected.split()) - {"confirmo", "confirma"}
                got_words = set(normalized.split()) - {"confirmo", "confirma", "confirmuap"}
                if "cerrar" in exp_words and ({"cerrar", "cierra", "close"} & got_words):
                    return "accept"
                if exp_words and exp_words <= got_words:
                    return "accept"
                if exp_words and len(exp_words & got_words) >= max(1, (len(exp_words) + 1) // 2):
                    return "accept"
            # Bare yes / ok must not confirm destructive L2 product actions.
            return "ambiguous"

        # Diagnostic / unspecified: fixed grammar.
        if normalized in CONFIRM_PHRASES:
            return "accept"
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
        if any(phrase in normalized for phrase in SLEEP_SUBSTRINGS):
            return True
        # Avoid treating casual «descanso» as sleep when it is part of unrelated talk
        # unless the utterance is short / clearly a command.
        if _SLEEP_STEM_RE.search(normalized):
            words = normalized.split()
            if len(words) <= 12:
                return True
            # Longer utterance still sleep if it addresses Jarvis explicitly
            if "jarvis" in normalized or normalized.startswith(("oye ", "ok ")):
                return True
        return False
