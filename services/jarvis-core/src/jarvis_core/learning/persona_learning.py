"""Persona preference learning — proposals before mutating local overrides."""

from __future__ import annotations

import re
from typing import Any

from jarvis_contracts.ids import new_id
from jarvis_core.learning.contracts import LearningAuthority, PersonaPreferenceProposal
from jarvis_core.learning.security import assert_local_user_authority


_CASUAL = re.compile(r"\b(?:m[aá]s\s+casual|menos\s+formal)\b", re.I)
_FORMAL = re.compile(r"\b(?:m[aá]s\s+formal)\b", re.I)
_SHORT = re.compile(r"\b(?:m[aá]s\s+corto|menos\s+verboso|m[aacute]s\s+breve)\b", re.I)
_LONG = re.compile(r"\b(?:m[aá]s\s+largo|m[aacute]s\s+detalle)\b", re.I)
_NO_LISTO = re.compile(r"\bno\s+me\s+digas\s+['\"]?listo", re.I)


class PersonaLearningService:
    def __init__(self, db: Any) -> None:
        self.db = db
        self._pending: PersonaPreferenceProposal | None = None

    @property
    def pending(self) -> PersonaPreferenceProposal | None:
        return self._pending

    def parse(self, text: str) -> PersonaPreferenceProposal | None:
        t = text or ""
        if _NO_LISTO.search(t):
            proposal = PersonaPreferenceProposal(
                proposal_id=new_id("persona"),
                key="acknowledgement_style",
                value="silent_ok",
                speak_preview="Dejaré de decir 'Listo' en cada acción. ¿Lo aplico?",
            )
            self._pending = proposal
            return proposal
        if _CASUAL.search(t):
            proposal = PersonaPreferenceProposal(
                proposal_id=new_id("persona"),
                key="formality",
                value="casual",
                speak_preview="Hablaré más casual. ¿Lo aplico?",
            )
            self._pending = proposal
            return proposal
        if _FORMAL.search(t):
            proposal = PersonaPreferenceProposal(
                proposal_id=new_id("persona"),
                key="formality",
                value="formal",
                speak_preview="Hablaré más formal. ¿Lo aplico?",
            )
            self._pending = proposal
            return proposal
        if _SHORT.search(t):
            proposal = PersonaPreferenceProposal(
                proposal_id=new_id("persona"),
                key="default_verbosity",
                value="terse",
                speak_preview="Responderé más corto. ¿Lo aplico?",
            )
            self._pending = proposal
            return proposal
        if _LONG.search(t):
            proposal = PersonaPreferenceProposal(
                proposal_id=new_id("persona"),
                key="default_verbosity",
                value="detailed",
                speak_preview="Responderé con más detalle. ¿Lo aplico?",
            )
            self._pending = proposal
            return proposal
        return None

    def confirm(self, *, yes: bool) -> dict[str, Any]:
        if self._pending is None:
            return {"handled": True, "speak_text": "No hay preferencia pendiente."}
        proposal = self._pending
        self._pending = None
        if not yes:
            return {"handled": True, "speak_text": "No la aplico."}
        assert_local_user_authority(LearningAuthority.LOCAL_USER_EXPLICIT)
        self.db.upsert_persona_override(proposal.key, proposal.value, confirmation_id=proposal.proposal_id)
        return {"handled": True, "speak_text": "Preferencia guardada.", "key": proposal.key, "value": proposal.value}

    def overrides(self) -> dict[str, Any]:
        return self.db.list_persona_overrides()
