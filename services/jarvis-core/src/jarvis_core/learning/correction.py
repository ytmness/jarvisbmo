"""Teaching by correction — proposals before persistence."""

from __future__ import annotations

import re
from typing import Any, Callable

from jarvis_contracts.ids import new_id
from jarvis_core.learning.contracts import BehaviorCorrectionProposal, LearningAuthority
from jarvis_core.learning.matcher import normalize_phrase
from jarvis_core.learning.repository import LearnedSkillRepository
from jarvis_core.learning.security import assert_local_user_authority
from jarvis_core.learning.vocabulary import UserVocabulary


_REFERS = re.compile(
    r"cuando\s+digo\s+[«\"']?(.+?)[»\"']?\s+me\s+refiero\s+a\s+(.+)$",
    re.I,
)
_ALWAYS = re.compile(
    r"siempre\s+que\s+diga\s+[«\"']?(.+?)[»\"']?\s+(?:haz|abre|pon)\s+(.+)$",
    re.I,
)
_NO_MEAN = re.compile(
    r"no[,]?\s+(?:quer[ií]a\s+decir|era)\s+(.+)$",
    re.I,
)


class CorrectionHandler:
    def __init__(
        self,
        repository: LearnedSkillRepository,
        vocabulary: UserVocabulary,
        *,
        resolve_app: Callable[[str], str | None] | None = None,
    ) -> None:
        self.repo = repository
        self.vocabulary = vocabulary
        self.resolve_app = resolve_app
        self._pending: BehaviorCorrectionProposal | None = None

    @property
    def pending(self) -> BehaviorCorrectionProposal | None:
        return self._pending

    def parse(
        self,
        text: str,
        *,
        last_routing: dict[str, Any] | None = None,
    ) -> BehaviorCorrectionProposal | None:
        t = " ".join((text or "").strip().split())
        m = _REFERS.search(t) or _ALWAYS.search(t)
        if m:
            trigger = normalize_phrase(m.group(1))
            target_raw = m.group(2).strip()
            app_id = self.resolve_app(target_raw) if self.resolve_app else None
            if app_id is None:
                app_id = normalize_phrase(target_raw).replace(" ", "_")
            proposal = BehaviorCorrectionProposal(
                proposal_id=new_id("corr"),
                trigger_phrase=trigger,
                old_interpretation=dict(last_routing or {}),
                proposed_interpretation={
                    "tool_id": "app.open",
                    "arguments": {"executable_id": app_id},
                    "alias_phrase": trigger,
                    "application_id": app_id,
                },
            )
            self._pending = proposal
            self.repo.db.insert_behavior_correction_proposal(
                {
                    "proposal_id": proposal.proposal_id,
                    "trigger_phrase": proposal.trigger_phrase,
                    "old_interpretation": proposal.old_interpretation,
                    "proposed_interpretation": proposal.proposed_interpretation,
                    "status": "pending",
                }
            )
            return proposal

        m2 = _NO_MEAN.search(t)
        if m2 and last_routing:
            target_raw = m2.group(1).strip()
            app_id = self.resolve_app(target_raw) if self.resolve_app else None
            if app_id is None:
                app_id = normalize_phrase(target_raw).replace(" ", "_")
            # derive trigger from last user utterance if present
            trigger = normalize_phrase(str(last_routing.get("transcript") or last_routing.get("trigger") or "comando"))
            proposal = BehaviorCorrectionProposal(
                proposal_id=new_id("corr"),
                trigger_phrase=trigger,
                old_interpretation=dict(last_routing),
                proposed_interpretation={
                    "tool_id": "app.open",
                    "arguments": {"executable_id": app_id},
                    "alias_phrase": trigger,
                    "application_id": app_id,
                },
            )
            self._pending = proposal
            self.repo.db.insert_behavior_correction_proposal(
                {
                    "proposal_id": proposal.proposal_id,
                    "trigger_phrase": proposal.trigger_phrase,
                    "old_interpretation": proposal.old_interpretation,
                    "proposed_interpretation": proposal.proposed_interpretation,
                    "status": "pending",
                }
            )
            return proposal
        return None

    def confirm(self, *, yes: bool) -> dict[str, Any]:
        if self._pending is None:
            return {"handled": True, "speak_text": "No hay corrección pendiente."}
        proposal = self._pending
        assert_local_user_authority(LearningAuthority.LOCAL_USER_EXPLICIT)
        self.repo.db.resolve_behavior_correction(proposal.proposal_id, confirmed=yes)
        self._pending = None
        if not yes:
            return {"handled": True, "speak_text": "De acuerdo, no la recuerdo."}
        interp = proposal.proposed_interpretation
        app_id = interp.get("application_id")
        phrase = interp.get("alias_phrase") or proposal.trigger_phrase
        if app_id:
            self.vocabulary.remember_application(phrase, app_id, source="correction")
            self.repo.db.bump_adaptation_stat("user_corrections", delta=1)
            return {
                "handled": True,
                "speak_text": f"Entendido. Cuando digas '{phrase}' usaré {app_id}.",
                "alias_phrase": phrase,
                "application_id": app_id,
            }
        return {"handled": True, "speak_text": "Corrección guardada."}

    def speak_ask(self, proposal: BehaviorCorrectionProposal) -> str:
        app = proposal.proposed_interpretation.get("application_id", "eso")
        return f"¿Quieres que recuerde que '{proposal.trigger_phrase}' significa {app}?"
