"""Intent classification for Conversation Runtime."""

from __future__ import annotations

import re
from enum import StrEnum
from typing import Any, Callable

from pydantic import BaseModel, ConfigDict, Field


class IntentCategory(StrEnum):
    LOCAL_CONTROL = "LOCAL_CONTROL"
    MEMORY = "MEMORY"
    WEB = "WEB"
    VISION = "VISION"
    DEVELOPER = "DEVELOPER"
    CONVERSATION = "CONVERSATION"
    SYSTEM = "SYSTEM"
    SLEEP = "SLEEP"
    INTERRUPT = "INTERRUPT"
    LEARNED = "LEARNED"
    DESKTOP_PLAN = "DESKTOP_PLAN"
    UNKNOWN = "UNKNOWN"


class IntentDecision(BaseModel):
    model_config = ConfigDict(extra="forbid")

    intent: IntentCategory
    confidence: float = Field(ge=0.0, le=1.0)
    route: str  # fast_path | cursor | sleep | stop | conversation | learned_skill
    tool_id: str | None = None
    arguments: dict[str, Any] = Field(default_factory=dict)
    parsed_arguments: dict[str, Any] = Field(default_factory=dict)
    needs_ai: bool = False
    ambiguity: bool = False
    reason_code: str = "ok"
    speak: str | None = None
    style_class: str = "command"  # command | factual | research | developer | error | conversation
    skill_id: str | None = None
    plan_id: str | None = None
    desktop_plan: dict[str, Any] | None = None


_APP_ALIASES = {
    "calculadora": "calculator",
    "calculator": "calculator",
    "notepad": "notepad",
    "bloc de notas": "notepad",
    "explorador": "explorer",
    "explorer": "explorer",
    "cursor": "cursor",
}

_OPEN_RE = re.compile(
    r"\b(?:abre|abrir|abre(?:me)?|lanza|inicia|quebra|quierbra|quiebra|apre|abrel)\s+(?:la\s+|el\s+)?(.+)$",
    re.I,
)
_CLOSE_RE = re.compile(r"\b(?:cierra|cerrar)\s+(?:la\s+|el\s+)?(.+)$", re.I)
_FOCUS_RE = re.compile(r"\b(?:cambia(?:te)?\s+a|enfoca|foco(?:\s+en)?|ve\s+a)\s+(.+)$", re.I)
_VOLUME_SET_RE = re.compile(
    r"\b(?:(?:pon|pon(?:me)?|ajusta)\s+(?:el\s+)?volumen(?:\s+al|\s+a)?\s*|volumen(?:\s+al|\s+a)\s*)(\d{1,3})\s*%?",
    re.I,
)
_VOLUME_UP_RE = re.compile(r"\b(?:sube|aumenta|alza)\s+(?:el\s+)?volumen(?:\s+(\d{1,3})\s*%?)?\b", re.I)
_VOLUME_DOWN_RE = re.compile(r"\b(?:baja|reduce|disminuye)\s+(?:el\s+)?volumen(?:\s+(\d{1,3})\s*%?)?\b", re.I)
_VOLUME_GET_RE = re.compile(r"\b(?:qu[eé]\s+volumen|volumen\s+tengo|volumen\s+actual)\b", re.I)
_SYSTEM_RE = re.compile(
    r"\b(?:estado\s+del?\s+sistema|system\s+status|"
    r"est[aá]s\s+(?:listo|activo)|"
    r"runtime\s+status|qu[eé]\s+backends|modo\s+de\s+arranque)\b",
    re.I,
)
_GREETING_RE = re.compile(
    r"^(?:hola(?:\s+jarvis)?|qu[eé]\s+tal(?:\s+jarvis)?|"
    r"c[oó]mo\s+est[aá]s(?:\s+jarvis)?|"
    r"buenos?\s+d[ií]as(?:\s+jarvis)?|buenas(?:\s+tardes|\s+noches)?(?:\s+jarvis)?)"
    r"(?:\s*[?.!]*)?$",
    re.I,
)
# Also catch compounds like "qué tal Jarvis cómo estás"
_GREETING_LOOSE_RE = re.compile(
    r"\b(?:hola|qu[eé]\s+tal|c[oó]mo\s+est[aá]s|buenos?\s+d[ií]as|buenas(?:\s+tardes|\s+noches)?)\b",
    re.I,
)
_ACTIVE_RE = re.compile(r"\b(?:qu[eé]\s+ventana|ventana\s+activa|estoy\s+usando|foreground)\b", re.I)
_LIST_WIN_RE = re.compile(r"\b(?:qu[eé]\s+ventanas|ventanas\s+abiertas|lista(?:r)?\s+ventanas)\b", re.I)
_MEMORY_WRITE_RE = re.compile(
    r"\b(?:recuerda|guarda|anota|guarda\s+en\s+(?:tu\s+)?memoria|gu[aá]rdalo)\b",
    re.I,
)
_MEMORY_READ_RE = re.compile(
    r"\b(?:qu[eé]\s+recuerdas|qu[eé]\s+sabes\s+de|hab[ií]amos\s+(?:elegido|decidido)|busca(?:\s+en)?\s+(?:la\s+)?(?:nota|notas|memoria))\b",
    re.I,
)
_WEB_RE = re.compile(r"\b(?:busca|versi[oó]n\s+actual|actual(?:mente)?|en\s+internet|playwright)\b", re.I)
_VISION_RE = re.compile(
    r"\b(?:"
    r"qu[eé]\s+(?:est[aá]s\s+)?viendo|inspecciona(?:\s+esta)?\s+ventana|qu[eé]\s+aparece|captura|"
    r"qu[eé]\s+(?:dice|muestra|hay\s+en)\s+(?:mi\s+)?ventana|"
    r"ventana\s+de\s+cursor|files?\s+change|"
    r"archivos?\s+cambi|"
    r"reconocimiento\s+(?:de\s+)?escritorio|"
    r"lee(?:r)?\s+(?:la\s+)?ventana|"
    r"qu[eé]\s+archivos|"
    r"c[oó]mo\s+se\s+ve|miniatura|thumbnail|"
    r"youtube|pantalla|"
    r"describ[eí]|qu[eé]\s+hay\s+en\s+(?:la\s+)?(?:pantalla|ventana)"
    r")\b",
    re.I,
)
_VISION_PIXEL_RE = re.compile(
    r"(?i)\b("
    r"c[oó]mo\s+se\s+ve|miniatura|thumbnail|describ|"
    r"color|aspecto|imagen|foto|foto|"
    r"qu[eé]\s+aparece\s+en|veo\s+en\s+(?:la\s+)?pantalla"
    r")\b"
)
_DEV_RE = re.compile(
    r"\b(?:"
    r"c[oó]mo\s+se\s+conecta|arquitectura|graphify|refactor|implementa|patch|worktree|"
    r"race(?:\s+condition)?|condici[oó]n\s+de\s+carrera|browserservice|concurren\w*"
    r")\b",
    re.I,
)
_STOP_RE = re.compile(
    r"(?:^|\b)(?:oye\s+|ok\s+|jarvis\s+)?(?:detente|basta|stop|c[aá]llate|calla|silencio|cancela|cancelar)"
    r"(?:\s+ya)?\b|"
    r"\b(?:para\s+ya|deja\s+de\s+hablar)\b|"
    r"^(?:para)$",
    re.I,
)
_SLEEP_RE = re.compile(
    r"(?:"
    r"gracias\s+jarvis|"
    r"puedes\s+(?:dormir(?:te)?|descansar)|"
    r"eso\s+es\s+todo|"
    r"descansa(?:r)?|"
    r"descanse|"
    r"ya\s+no\s+te\s+necesito|"
    r"cierra\s+(?:la\s+)?conversaci[oó]n|"
    r"cerrar\s+conversaci[oó]n|"
    r"duerme(?:te)?|"
    r"duerma(?:s)?|"
    r"dormir(?:te|se|me)?|"
    r"(?:vete|ve)\s+a\s+dormir|"
    r"a\s+dormir|"
    r"(?:entra(?:r)?|ponte|ponerte|modo)\s+(?:en\s+)?reposo|"
    r"\breposo\b"
    r")",
    re.I,
)
_PRONOUN_RE = re.compile(
    r"\b(?:pulsa|presiona|haz\s+clic\s+en|invoca|activa)\s+(?:ese|esa|eso|aquel|aquella)(?:\s+\w+)?\b",
    re.I,
)
_CALC_RESULT_RE = re.compile(
    r"\b(?:dime|diga|di(?:me)?|cu[aá]l\s+es|cu[aá]nto\s+(?:dio|da|es|fue)|"
    r"leer|lee|decirme|decir)\b.*\bresultado\b|"
    r"\b(?:el\s+)?resultado\b|"
    r"\bqu[eé]\s+(?:dio|sali[oó]|result[oó])\b",
    re.I,
)
_DESKTOP_HINT_RE = re.compile(
    r"\b(?:calcula|calcular|calculadora|multiplica(?:r)?|suma(?:r)?|resta(?:r)?|divide(?:r)?|"
    r"limpia\s+calculadora|pulsa\s+(?:el\s+)?igual|"
    r"escribe\s+.+\s+en\s+(?:el\s+)?(?:bloc|notepad)|"
    r"abre\s+(?:la\s+)?calculadora\s+y\s+)\b",
    re.I,
)


def _resolve_app_builtin(raw: str) -> str | None:
    s = " ".join(raw.strip().lower().split())
    s = re.sub(r"[.!?]+$", "", s)
    for alias, exe in _APP_ALIASES.items():
        if alias in s:
            return exe
    return None


class IntentRouter:
    """Hybrid deterministic rules → typed decision; ambiguous → AI fallback.

    Routing order:
      1. safety / explicit system intents
      2. deterministic built-in intents
      3. learned aliases / skills (via injected resolvers)
      4. AI fallback
    """

    confidence_threshold: float = 0.85

    def __init__(
        self,
        *,
        app_resolver: Callable[[str], str | None] | None = None,
        learned_skill_resolver: Callable[[str], dict[str, Any] | None] | None = None,
        desktop_planner: Any | None = None,
        pronoun_resolver: Callable[[str], dict[str, Any] | None] | None = None,
        last_calc_result_getter: Callable[[], str | None] | None = None,
    ) -> None:
        self.app_resolver = app_resolver
        self.learned_skill_resolver = learned_skill_resolver
        self.desktop_planner = desktop_planner
        self.pronoun_resolver = pronoun_resolver
        self.last_calc_result_getter = last_calc_result_getter

    def _resolve_app(self, raw: str) -> str | None:
        app = _resolve_app_builtin(raw)
        if app:
            return app
        if self.app_resolver is not None:
            return self.app_resolver(raw)
        return None

    def route(self, transcript: str) -> IntentDecision:
        text = " ".join((transcript or "").strip().split())
        if not text:
            return IntentDecision(
                intent=IntentCategory.UNKNOWN,
                confidence=1.0,
                route="cursor",
                needs_ai=True,
                ambiguity=True,
                reason_code="empty",
                style_class="conversation",
            )

        if _STOP_RE.search(text):
            return IntentDecision(
                intent=IntentCategory.INTERRUPT,
                confidence=1.0,
                route="stop",
                tool_id="audio.stop",
                needs_ai=False,
                speak="De acuerdo.",
                reason_code="stop",
                style_class="command",
            )

        if _SLEEP_RE.search(text):
            return IntentDecision(
                intent=IntentCategory.SLEEP,
                confidence=0.98,
                route="sleep",
                needs_ai=False,
                speak="Descanso.",
                reason_code="sleep",
                style_class="command",
            )

        if _CALC_RESULT_RE.search(text) and self.last_calc_result_getter is not None:
            value = self.last_calc_result_getter()
            if value:
                return IntentDecision(
                    intent=IntentCategory.LOCAL_CONTROL,
                    confidence=0.95,
                    route="fast_path",
                    tool_id=None,
                    needs_ai=False,
                    speak=f"El resultado es {value}.",
                    reason_code="calc_result_recall",
                    style_class="factual",
                )

        # Greetings: local friendly ack — do NOT map "cómo estás" to system diagnostics.
        if _GREETING_RE.match(text) or (
            _GREETING_LOOSE_RE.search(text)
            and len(text.split()) <= 10
            and not _OPEN_RE.search(text)
            and not _VOLUME_SET_RE.search(text)
            and not _DESKTOP_HINT_RE.search(text)
        ):
            return IntentDecision(
                intent=IntentCategory.CONVERSATION,
                confidence=0.95,
                route="fast_path",
                tool_id=None,
                needs_ai=False,
                speak="Bien, aquí estoy. ¿En qué te ayudo?",
                reason_code="greeting",
                style_class="conversation",
            )

        m = _VOLUME_UP_RE.search(text)
        if m:
            delta = int(m.group(1)) if m.group(1) else 10
            return IntentDecision(
                intent=IntentCategory.LOCAL_CONTROL,
                confidence=0.95,
                route="fast_path",
                tool_id="audio.volume.set",
                arguments={"delta": delta, "relative": "up"},
                parsed_arguments={"delta": delta, "relative": "up"},
                needs_ai=False,
                speak="Subo el volumen.",
                reason_code="volume_up",
                style_class="command",
            )
        m = _VOLUME_DOWN_RE.search(text)
        if m:
            delta = int(m.group(1)) if m.group(1) else 10
            return IntentDecision(
                intent=IntentCategory.LOCAL_CONTROL,
                confidence=0.95,
                route="fast_path",
                tool_id="audio.volume.set",
                arguments={"delta": delta, "relative": "down"},
                parsed_arguments={"delta": delta, "relative": "down"},
                needs_ai=False,
                speak="Bajo el volumen.",
                reason_code="volume_down",
                style_class="command",
            )
        m = _VOLUME_SET_RE.search(text)
        if m:
            level = max(0, min(100, int(m.group(1))))
            return IntentDecision(
                intent=IntentCategory.LOCAL_CONTROL,
                confidence=0.96,
                route="fast_path",
                tool_id="audio.volume.set",
                arguments={"level": level},
                parsed_arguments={"level": level},
                needs_ai=False,
                speak=f"Volumen al {level} por ciento.",
                reason_code="volume_set",
                style_class="command",
            )
        if _VOLUME_GET_RE.search(text):
            return IntentDecision(
                intent=IntentCategory.LOCAL_CONTROL,
                confidence=0.94,
                route="fast_path",
                tool_id="audio.volume.get",
                arguments={},
                needs_ai=False,
                reason_code="volume_get",
                style_class="factual",
            )

        if _SYSTEM_RE.search(text):
            return IntentDecision(
                intent=IntentCategory.SYSTEM,
                confidence=0.92,
                route="fast_path",
                tool_id="system.get_status",
                arguments={},
                needs_ai=False,
                reason_code="system_status",
                style_class="factual",
            )

        if _ACTIVE_RE.search(text):
            return IntentDecision(
                intent=IntentCategory.LOCAL_CONTROL,
                confidence=0.92,
                route="fast_path",
                tool_id="window.active",
                arguments={},
                needs_ai=False,
                reason_code="window_active",
                style_class="factual",
            )

        if _LIST_WIN_RE.search(text):
            return IntentDecision(
                intent=IntentCategory.LOCAL_CONTROL,
                confidence=0.9,
                route="fast_path",
                tool_id="window.list",
                arguments={},
                needs_ai=False,
                reason_code="window_list",
                style_class="factual",
            )

        m = _OPEN_RE.search(text)
        # Prefer multi-step desktop plans over bare app.open when the utterance
        # includes an operation (e.g. "abre la calculadora y calcula 25 por 4").
        if self.desktop_planner is not None and (
            _DESKTOP_HINT_RE.search(text)
            or re.search(r"\b\d+\s*(?:por|x|\*|veces|m[aá]s|\+|menos|\-|entre|/|÷)\s*\d+\b", text, re.I)
        ):
            plan = self.desktop_planner.try_plan(text)
            if plan is not None:
                if plan.status == "rejected":
                    return IntentDecision(
                        intent=IntentCategory.DESKTOP_PLAN,
                        confidence=0.95,
                        route="desktop_plan",
                        needs_ai=False,
                        ambiguity=False,
                        speak="Esa secuencia es demasiado compleja.",
                        reason_code="desktop_plan_too_complex",
                        style_class="error",
                        plan_id=plan.plan_id,
                        desktop_plan=plan.to_dict(),
                    )
                speak = plan.steps[0].speak if plan.steps else "Listo."
                return IntentDecision(
                    intent=IntentCategory.DESKTOP_PLAN,
                    confidence=0.94,
                    route="desktop_plan",
                    needs_ai=False,
                    speak=speak,
                    reason_code="desktop_plan",
                    style_class="command",
                    plan_id=plan.plan_id,
                    desktop_plan=plan.to_dict(),
                )

        if _PRONOUN_RE.search(text) and self.pronoun_resolver is not None:
            grounded = self.pronoun_resolver(text)
            if grounded is None or grounded.get("ambiguous"):
                return IntentDecision(
                    intent=IntentCategory.LOCAL_CONTROL,
                    confidence=0.9,
                    route="fast_path",
                    needs_ai=False,
                    ambiguity=True,
                    speak="¿A cuál te refieres?",
                    reason_code="AMBIGUOUS_DESKTOP_REFERENCE",
                    style_class="conversation",
                )
            return IntentDecision(
                intent=IntentCategory.LOCAL_CONTROL,
                confidence=float(grounded.get("confidence") or 0.9),
                route="fast_path",
                tool_id=grounded.get("tool_id") or "ui.invoke",
                arguments=dict(grounded.get("arguments") or {}),
                parsed_arguments=dict(grounded.get("arguments") or {}),
                needs_ai=False,
                speak="Listo.",
                reason_code="pronoun_grounded",
                style_class="command",
            )

        if m:
            app = self._resolve_app(m.group(1))
            if app:
                return IntentDecision(
                    intent=IntentCategory.LOCAL_CONTROL,
                    confidence=0.93,
                    route="fast_path",
                    tool_id="app.open",
                    arguments={"executable_id": app},
                    parsed_arguments={"executable_id": app},
                    needs_ai=False,
                    speak="Listo.",
                    reason_code="app_open",
                    style_class="command",
                )
            return IntentDecision(
                intent=IntentCategory.LOCAL_CONTROL,
                confidence=0.55,
                route="cursor",
                needs_ai=True,
                ambiguity=True,
                reason_code="app_unresolved",
                style_class="error",
            )

        m = _CLOSE_RE.search(text)
        if m:
            app = self._resolve_app(m.group(1))
            if app:
                return IntentDecision(
                    intent=IntentCategory.LOCAL_CONTROL,
                    confidence=0.9,
                    route="fast_path",
                    tool_id="app.close_safe",
                    arguments={
                        "executable_id": app,
                        "target": {"kind": "executable_id", "executable_id": app},
                    },
                    parsed_arguments={
                        "executable_id": app,
                        "target": {"kind": "executable_id", "executable_id": app},
                    },
                    needs_ai=False,
                    speak="De acuerdo.",
                    reason_code="app_close",
                    style_class="command",
                )

        m = _FOCUS_RE.search(text)
        if m:
            app = self._resolve_app(m.group(1))
            if app:
                return IntentDecision(
                    intent=IntentCategory.LOCAL_CONTROL,
                    confidence=0.86,
                    route="fast_path",
                    tool_id="window.focus",
                    arguments={"title_contains": app},
                    parsed_arguments={"title_contains": app},
                    needs_ai=False,
                    speak="Listo.",
                    reason_code="window_focus",
                    style_class="command",
                )

        if _MEMORY_WRITE_RE.search(text):
            return IntentDecision(
                intent=IntentCategory.MEMORY,
                confidence=0.8,
                route="cursor",
                needs_ai=True,
                reason_code="memory_write",
                style_class="conversation",
            )
        if _MEMORY_READ_RE.search(text):
            q = re.sub(_MEMORY_READ_RE, "", text).strip(" .,")
            if len(q) >= 3:
                return IntentDecision(
                    intent=IntentCategory.MEMORY,
                    confidence=0.88,
                    route="fast_path",
                    tool_id="obsidian.search",
                    arguments={"query": q[:200]},
                    parsed_arguments={"query": q[:200]},
                    needs_ai=False,
                    reason_code="memory_search",
                    style_class="factual",
                )
            return IntentDecision(
                intent=IntentCategory.MEMORY,
                confidence=0.75,
                route="cursor",
                needs_ai=True,
                reason_code="memory_read",
                style_class="factual",
            )

        if _VISION_RE.search(text):
            needs_pixels = bool(_VISION_PIXEL_RE.search(text))
            args: dict[str, Any] = {
                "purpose": text[:480],
                "include_uia": True,
                # Thumbnail / "cómo se ve" needs pixels; UIA cannot describe YouTube art.
                "release_to_ai": needs_pixels,
                "run_grounding": False,
            }
            low = text.lower()
            if "cursor" in low:
                args["process_name"] = "Cursor.exe"
            # "estoy viendo" / YouTube: leave target empty → ventana activa
            speak = (
                "Miro la imagen."
                if needs_pixels
                else "Miro la ventana."
            )
            return IntentDecision(
                intent=IntentCategory.VISION,
                confidence=0.9,
                route="fast_path",
                tool_id="vision.inspect",
                arguments=args,
                parsed_arguments=dict(args),
                needs_ai=False,
                speak=speak,
                reason_code="vision_inspect_pixels" if needs_pixels else "vision_inspect",
                style_class="factual",
            )

        if _DEV_RE.search(text):
            return IntentDecision(
                intent=IntentCategory.DEVELOPER,
                confidence=0.8,
                route="cursor",
                needs_ai=True,
                reason_code="developer",
                style_class="developer",
            )

        if _WEB_RE.search(text):
            return IntentDecision(
                intent=IntentCategory.WEB,
                confidence=0.8,
                route="cursor",
                needs_ai=True,
                reason_code="web_research",
                style_class="research",
            )

        # 3. learned skills/aliases before AI fallback
        if self.learned_skill_resolver is not None:
            learned = self.learned_skill_resolver(text)
            if learned is not None:
                if learned.get("ambiguity"):
                    return IntentDecision(
                        intent=IntentCategory.LEARNED,
                        confidence=0.5,
                        route="learned_skill",
                        needs_ai=False,
                        ambiguity=True,
                        speak=learned.get("speak_text"),
                        reason_code="learned_ambiguous",
                        style_class="conversation",
                        skill_id=None,
                    )
                if learned.get("route") == "learned_skill" and learned.get("skill_id"):
                    return IntentDecision(
                        intent=IntentCategory.LEARNED,
                        confidence=float(learned.get("confidence") or 0.95),
                        route="learned_skill",
                        needs_ai=False,
                        speak=None,
                        reason_code="learned_skill",
                        style_class="command",
                        skill_id=learned["skill_id"],
                    )
                if learned.get("route") == "fast_path" and learned.get("tool_id"):
                    return IntentDecision(
                        intent=IntentCategory.LEARNED,
                        confidence=float(learned.get("confidence") or 0.92),
                        route="fast_path",
                        tool_id=learned["tool_id"],
                        arguments=dict(learned.get("arguments") or {}),
                        parsed_arguments=dict(learned.get("arguments") or {}),
                        needs_ai=False,
                        speak="Listo.",
                        reason_code="learned_alias",
                        style_class="command",
                    )

        return IntentDecision(
            intent=IntentCategory.CONVERSATION,
            confidence=0.4,
            route="cursor",
            needs_ai=True,
            ambiguity=True,
            reason_code="conversational_fallback",
            style_class="conversation",
        )
