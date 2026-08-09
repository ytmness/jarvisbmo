"""UserVocabulary — language aliases and post-STT corrections."""

from __future__ import annotations

from jarvis_contracts.ids import new_id
from jarvis_core.learning.contracts import LearnedAlias, VocabularyCorrection
from jarvis_core.learning.matcher import normalize_phrase
from jarvis_core.learning.repository import LearnedSkillRepository


class UserVocabulary:
    def __init__(self, repository: LearnedSkillRepository) -> None:
        self.repo = repository

    def resolve_application(self, phrase: str) -> str | None:
        alias = self.repo.get_alias(normalize_phrase(phrase))
        if alias is None:
            # also try substring scan across aliases
            n = normalize_phrase(phrase)
            for a in self.repo.list_aliases():
                if a.target_kind == "application_id" and normalize_phrase(a.phrase) in n:
                    return a.application_id or a.target_value
            return None
        if alias.target_kind == "application_id":
            return alias.application_id or alias.target_value
        return None

    def remember_application(self, phrase: str, application_id: str, *, source: str = "user_explicit") -> LearnedAlias:
        alias = LearnedAlias(
            alias_id=new_id("alias"),
            phrase=normalize_phrase(phrase),
            target_kind="application_id",
            target_value=application_id,
            application_id=application_id,
            source=source,
        )
        return self.repo.save_alias(alias)

    def forget_application(self, phrase: str) -> bool:
        return self.repo.delete_alias(phrase)

    def add_correction(self, recognized: str, canonical: str) -> VocabularyCorrection:
        corr = VocabularyCorrection(
            correction_id=new_id("vocab"),
            recognized=recognized.strip(),
            canonical=canonical.strip(),
        )
        return self.repo.save_vocabulary(corr)

    def normalize_transcript(self, text: str) -> str:
        return self.repo.apply_vocabulary(text)

    def list_all(self) -> dict:
        return {
            "aliases": [a.model_dump(mode="json") for a in self.repo.list_aliases()],
            "corrections": [c.model_dump(mode="json") for c in self.repo.list_vocabulary()],
        }
