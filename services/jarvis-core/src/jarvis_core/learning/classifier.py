"""LearningIntentClassifier — deterministic patterns first."""

from __future__ import annotations

import re

from jarvis_core.learning.contracts import LearningIntent


_TEACH_START = re.compile(
    r"\b(?:aprende\s+(?:esto|una\s+rutina|a\s+abrir)|te\s+voy\s+a\s+ense[ñn]ar|quiero\s+crear\s+una\s+rutina|"
    r"observa[,.]?\s+te\s+voy\s+a\s+ense[ñn]ar|recuerda\s+que\s+cuando\s+diga)\b",
    re.I,
)
_DIRECT_SKILL = re.compile(
    r"\bcuando\s+diga\s+[«\"']?.+[»\"']?\s*,?\s*(?:abre|pon|ajusta|lanza|inicia|quiero\s+que)\b",
    re.I,
)
_CORRECTION = re.compile(
    r"\b(?:no[,]?\s+(?:quer[ií]a\s+decir|cuando\s+digo)|cuando\s+digo\s+.+\s+me\s+refiero|"
    r"siempre\s+que\s+diga|no\s+hagas\s+eso[,.]?\s*haz)\b",
    re.I,
)
_APP_ENROLL = re.compile(r"\baprende\s+a\s+abrir\b", re.I)
_SKILL_MODIFY = re.compile(r"\b(?:cambia|modifica|actualiza)\s+(?:la\s+)?(?:rutina|skill|modo)\b", re.I)
_SKILL_DELETE = re.compile(
    r"\b(?:olvida\s+(?:esa\s+)?(?:rutina|skill)|deshaz\s+lo\s+que\s+aprendiste|"
    r"cuando\s+digo\s+.+\s+ya\s+no)\b",
    re.I,
)
_PERSONA = re.compile(
    r"\b(?:resp[oó]ndeme\s+m[aá]s\s+(?:corto|largo|casual|formal)|h[aá]blame\s+m[aá]s\s+(?:corto|casual|formal)|"
    r"no\s+me\s+digas\s+['\"]?listo)\b",
    re.I,
)
_MEMORY = re.compile(r"\b(?:recuerda\s+que|guarda\s+en\s+(?:tu\s+)?memoria|anota\s+que)\b", re.I)
_INSPECT = re.compile(
    r"\b(?:qu[eé]\s+has\s+aprendido|qu[eé]\s+sabes\s+hacer\s+cuando|qu[eé]\s+haces\s+cuando\s+digo|"
    r"lista\s+(?:de\s+)?(?:skills|rutinas|aliases))\b",
    re.I,
)
_DRY_RUN = re.compile(r"\b(?:qu[eé]\s+har[ií]as\s+si\s+digo|ens[aá]yame|dry\s*run|sin\s+ejecutar)\b", re.I)
_IMPROVE = re.compile(r"\b(?:convi[eé]rtelo\s+en\s+una\s+rutina|gu[aá]rdalo\s+como\s+rutina|mejora\s+esto)\b", re.I)
_TEACH_CMD = re.compile(
    r"^(?:cancela|quita\s+el\s+[uú]ltimo\s+paso|qu[eé]\s+llevamos|empieza\s+de\s+nuevo|"
    r"termin[eé]|gu[aá]rdalo(?:\s+como\s+.+)?)$",
    re.I,
)


class LearningIntentClassifier:
    def classify(self, text: str) -> LearningIntent:
        t = " ".join((text or "").strip().split())
        if not t:
            return LearningIntent.NOT_LEARNING
        if _TEACH_CMD.match(t):
            return LearningIntent.TEACH_COMMAND
        if _DRY_RUN.search(t):
            return LearningIntent.DRY_RUN
        if _INSPECT.search(t):
            return LearningIntent.INSPECT_SKILLS
        if _CORRECTION.search(t):
            return LearningIntent.CORRECTION
        if _APP_ENROLL.search(t):
            return LearningIntent.APPLICATION_ENROLLMENT
        if _DIRECT_SKILL.search(t) or _TEACH_START.search(t):
            return LearningIntent.SKILL_CREATE
        if _SKILL_MODIFY.search(t):
            return LearningIntent.SKILL_MODIFY
        if _SKILL_DELETE.search(t):
            return LearningIntent.SKILL_DELETE
        if _PERSONA.search(t):
            return LearningIntent.PERSONA_PREFERENCE
        if _IMPROVE.search(t):
            return LearningIntent.IMPROVEMENT_SUGGESTION
        if _MEMORY.search(t):
            # "recuerda que cuando diga" already caught as SKILL_CREATE via _TEACH_START
            return LearningIntent.MEMORY_FACT
        return LearningIntent.NOT_LEARNING
