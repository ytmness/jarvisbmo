"""Post-STT salvage for common Spanish ASR errors (esp. Whisper es-MX).

Does not retrain Whisper. Applies deterministic phrase/word fixes before
IntentRouter and Cursor. Product vocabulary corrections (UserVocabulary)
layer on top when learning is enabled.
"""

from __future__ import annotations

import re

# Order matters: longer / more specific first.
_PHRASE_FIXES: list[tuple[re.Pattern[str], str]] = [
    # "y tú abre / y tu quebra" fillers before open verbs
    (
        re.compile(r"\b(?:y\s+)?t[uú]\s+(?:quebra|quierbra|apre|abrel|abrete|abre)\b", re.I),
        "abre",
    ),
    (
        re.compile(r"\b(?:quebra|quierbra|quiebra|apre|abrel|abrete)\b", re.I),
        "abre",
    ),
    (
        re.compile(r"\b(?:cuada|cuadrda|cuadrada?|cudadra)\b", re.I),
        "cuadrada",
    ),
    (re.compile(r"\braiz\b", re.I), "raíz"),
    (
        re.compile(r"\bcalcu(?:la)?dor[ao]s?\b", re.I),
        "calculadora",
    ),
    (re.compile(r"\bcalcurador[ao]\b", re.I), "calculadora"),
    (re.compile(r"\bnotapad\b", re.I), "notepad"),
    (re.compile(r"\bbloc\s+de\s+nota\b", re.I), "bloc de notas"),
    (re.compile(r"\bme\s+puedo\s+cerrar\b", re.I), "puedes cerrar"),
    (re.compile(r"\bpuedes\s+que\s+puedas\b", re.I), "puedes"),
    (re.compile(r"\bme\s+puedo\s+(?:ir|decir)\b", re.I), "me digas"),
    (re.compile(r"\bme\s+puedes\s+ir\b", re.I), "me digas"),
    (re.compile(r"\bspotifye?\b", re.I), "spotify"),
    (re.compile(r"\bexploradr\b", re.I), "explorador"),
    # Common STT: "puedo" when user said "puedes"
    (re.compile(r"\bme\s+puedo\s+sacar\b", re.I), "me puedes sacar"),
    (re.compile(r"\bpuedes\s+ampliarlo\b", re.I), "puedes ampliar"),
]

# Keep decoder biased toward Jarvis command lexicon (Spanish).
JARVIS_STT_PROMPT = (
    "Jarvis asistente Windows. Comandos en español mexicano: "
    "abre la calculadora, cierra notepad, multiplica 25 por 30, "
    "raíz cuadrada, sube el volumen, detente, puedes dormir, "
    "ventana activa, bloc de notas."
)


def salvage_transcript(text: str) -> str:
    """Return transcript with common Whisper/es mishearings repaired."""
    out = " ".join((text or "").strip().split())
    if not out:
        return out
    for pattern, repl in _PHRASE_FIXES:
        out = pattern.sub(repl, out)
    return " ".join(out.split())
