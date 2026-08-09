"""TeachSessionManager — conversational skill teaching state machine."""

from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Any

from jarvis_contracts.ids import new_id
from jarvis_core.learning.compiler import SkillCompiler
from jarvis_core.learning.contracts import (
    LearnedSkill,
    SkillStep,
    TeachSession,
    TeachSessionState,
)
from jarvis_core.learning.matcher import normalize_phrase
from jarvis_core.learning.repository import LearnedSkillRepository
from jarvis_core.learning.security import assert_local_user_authority
from jarvis_core.learning.contracts import LearningAuthority


_CANCEL = re.compile(r"^(?:cancela|cancelar|olv[ií]dalo)$", re.I)
_UNDO_STEP = re.compile(r"^(?:quita\s+el\s+[uú]ltimo\s+paso|deshaz\s+el\s+[uú]ltimo)$", re.I)
_STATUS = re.compile(r"^(?:qu[eé]\s+llevamos|c[oó]mo\s+vamos|estado)$", re.I)
_RESTART = re.compile(r"^(?:empieza\s+de\s+nuevo|reinicia)$", re.I)
_DONE = re.compile(r"^(?:termin[eé]|eso\s+es\s+todo|listo)$", re.I)
_SAVE_AS = re.compile(r"^(?:gu[aá]rdalo(?:\s+como\s+(.+))?)$", re.I)
_CONFIRM_YES = re.compile(r"^(?:s[ií]|sí|confirmo|guarda(?:lo)?|ok|vale)$", re.I)
_CONFIRM_NO = re.compile(r"^(?:no|niego|cancel(?:a|ar))$", re.I)
_NAME_HINT = re.compile(r"^(?:se\s+llama|ll[aá]mala|nombre)\s+(.+)$", re.I)


class TeachSessionManager:
    def __init__(
        self,
        repository: LearnedSkillRepository,
        compiler: SkillCompiler | None = None,
    ) -> None:
        self.repo = repository
        self.compiler = compiler or SkillCompiler()
        self._active: TeachSession | None = None
        self._pending_skill: LearnedSkill | None = None

    @property
    def active(self) -> TeachSession | None:
        return self._active

    def is_active(self) -> bool:
        return self._active is not None and self._active.state not in {
            TeachSessionState.SAVED,
            TeachSessionState.CANCELLED,
            TeachSessionState.FAILED,
        }

    def start(
        self,
        *,
        created_via: str = "voice",
        conversation_session_id: str | None = None,
        name: str | None = None,
    ) -> TeachSession:
        self._active = TeachSession(
            session_id=new_id("teach"),
            state=TeachSessionState.LISTENING if name is None else TeachSessionState.BUILDING,
            name=normalize_phrase(name) if name else None,
            created_via=created_via,  # type: ignore[arg-type]
            conversation_session_id=conversation_session_id,
        )
        self._pending_skill = None
        return self._active

    def handle_command(self, text: str) -> dict[str, Any] | None:
        """Return response dict if consumed as teach-session command."""
        if not self.is_active() or self._active is None:
            return None
        t = " ".join((text or "").strip().split())
        if _CANCEL.match(t):
            self._active.state = TeachSessionState.CANCELLED
            self._active.updated_at = datetime.now(timezone.utc)
            return {"handled": True, "speak_text": "Enseñanza cancelada.", "state": self._active.state.value}
        if _UNDO_STEP.match(t):
            if self._active.recorded_steps:
                self._active.recorded_steps.pop()
            return {
                "handled": True,
                "speak_text": f"Quité el último paso. Quedan {len(self._active.recorded_steps)}.",
                "state": self._active.state.value,
            }
        if _STATUS.match(t):
            return {
                "handled": True,
                "speak_text": self._status_text(),
                "state": self._active.state.value,
            }
        if _RESTART.match(t):
            self._active.recorded_steps = []
            self._active.state = TeachSessionState.LISTENING
            return {"handled": True, "speak_text": "Empezamos de nuevo. Te escucho.", "state": self._active.state.value}

        if self._active.state == TeachSessionState.WAITING_CONFIRMATION:
            if _CONFIRM_YES.match(t):
                return self._confirm_save()
            if _CONFIRM_NO.match(t):
                self._active.state = TeachSessionState.CANCELLED
                return {"handled": True, "speak_text": "No lo guardé.", "state": self._active.state.value}

        m_save = _SAVE_AS.match(t)
        if m_save or _DONE.match(t):
            if m_save and m_save.group(1):
                self._active.name = normalize_phrase(m_save.group(1))
            return self._enter_preview()

        m_name = _NAME_HINT.match(t)
        if m_name and self._active.state in {TeachSessionState.LISTENING, TeachSessionState.CREATED}:
            self._active.name = normalize_phrase(m_name.group(1))
            self._active.state = TeachSessionState.BUILDING
            return {
                "handled": True,
                "speak_text": f"De acuerdo. Te escucho para {self._active.name}.",
                "state": self._active.state.value,
            }

        # Name as first reply when listening without name
        if self._active.state == TeachSessionState.LISTENING and not self._active.name:
            # If it looks like an action, start recording instead
            if not re.search(r"\b(?:abre|pon|volumen|lanza|inicia)\b", t, re.I):
                self._active.name = normalize_phrase(t)
                self._active.state = TeachSessionState.BUILDING
                return {
                    "handled": True,
                    "speak_text": "Te escucho.",
                    "state": self._active.state.value,
                }
        return None

    def record_canonical_action(self, tool_id: str, arguments: dict[str, Any]) -> TeachSession | None:
        if not self.is_active() or self._active is None:
            return None
        if self._active.state in {TeachSessionState.LISTENING, TeachSessionState.CREATED}:
            self._active.state = TeachSessionState.BUILDING
        if self._active.state != TeachSessionState.BUILDING:
            return None
        self._active.recorded_steps.append(SkillStep(tool=tool_id, args=dict(arguments)))
        self._active.updated_at = datetime.now(timezone.utc)
        return self._active

    def preview_direct_skill(self, skill: LearnedSkill) -> dict[str, Any]:
        self._pending_skill = skill
        self._active = TeachSession(
            session_id=new_id("teach"),
            state=TeachSessionState.WAITING_CONFIRMATION,
            name=skill.name,
            recorded_steps=list(skill.steps),
            trigger_phrases=list(skill.trigger_phrases),
            preview_text=self._preview_from_skill(skill),
        )
        return {
            "handled": True,
            "speak_text": f"{self._active.preview_text} ¿Lo guardo?",
            "state": self._active.state.value,
            "pending_skill": skill.model_dump(mode="json"),
        }

    def _enter_preview(self) -> dict[str, Any]:
        assert self._active is not None
        if not self._active.recorded_steps:
            self._active.state = TeachSessionState.FAILED
            return {"handled": True, "speak_text": "No hay pasos para guardar.", "state": self._active.state.value}
        name = self._active.name or "rutina aprendida"
        skill = self.compiler.compile_from_steps(
            name,
            self._active.recorded_steps,
            created_via=self._active.created_via,
            source_session=self._active.conversation_session_id,
        )
        self._pending_skill = skill
        self._active.state = TeachSessionState.WAITING_CONFIRMATION
        self._active.preview_text = self._preview_from_skill(skill)
        return {
            "handled": True,
            "speak_text": f"{self._active.preview_text} ¿Lo guardo?",
            "state": self._active.state.value,
            "pending_skill": skill.model_dump(mode="json"),
        }

    def _confirm_save(self) -> dict[str, Any]:
        assert self._active is not None
        skill = self._pending_skill
        if skill is None:
            self._active.state = TeachSessionState.FAILED
            return {"handled": True, "speak_text": "No hay rutina pendiente.", "state": self._active.state.value}
        assert_local_user_authority(LearningAuthority.LOCAL_USER_EXPLICIT)
        saved = self.repo.save(skill, confirm=True)
        self._active.state = TeachSessionState.SAVED
        self._pending_skill = None
        return {
            "handled": True,
            "speak_text": "Guardado.",
            "state": self._active.state.value,
            "skill_id": saved.skill_id,
            "skill": saved.model_dump(mode="json"),
        }

    def _preview_from_skill(self, skill: LearnedSkill) -> str:
        n = len(skill.steps)
        parts = []
        for step in skill.steps:
            if step.tool == "app.open":
                parts.append(f"abrir {step.args.get('executable_id')}")
            elif step.tool == "audio.volume.set":
                parts.append(f"poner el volumen al {step.args.get('level')}%")
            else:
                parts.append(step.tool)
        joined = ", ".join(parts)
        trigger = skill.trigger_phrases[0] if skill.trigger_phrases else skill.name
        return f"Cuando digas '{trigger}' haré {n} cosa{'s' if n != 1 else ''}: {joined}."

    def _status_text(self) -> str:
        assert self._active is not None
        n = len(self._active.recorded_steps)
        name = self._active.name or "sin nombre"
        return f"Rutina '{name}' con {n} paso{'s' if n != 1 else ''}."
