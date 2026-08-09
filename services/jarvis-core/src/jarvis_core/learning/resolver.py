"""LearnedBehaviorResolver — consulted by IntentRouter before AI fallback."""

from __future__ import annotations

from jarvis_core.learning.contracts import SkillMatchKind, SkillMatchResult
from jarvis_core.learning.matcher import SkillMatcher, normalize_phrase
from jarvis_core.learning.repository import LearnedSkillRepository
from jarvis_core.learning.vocabulary import UserVocabulary


class LearnedBehaviorResolver:
    def __init__(
        self,
        repository: LearnedSkillRepository,
        vocabulary: UserVocabulary | None = None,
        matcher: SkillMatcher | None = None,
    ) -> None:
        self.repo = repository
        self.vocabulary = vocabulary or UserVocabulary(repository)
        self.matcher = matcher or SkillMatcher()

    def normalize(self, text: str) -> str:
        return self.vocabulary.normalize_transcript(text)

    def resolve(self, text: str) -> SkillMatchResult:
        normalized = self.normalize(text)
        # Prefer skill match on full phrase
        skill_match = self.matcher.match_skill(normalized, self.repo.list_skills())
        if skill_match.kind in {SkillMatchKind.EXACT, SkillMatchKind.HIGH_CONFIDENCE, SkillMatchKind.AMBIGUOUS}:
            if skill_match.kind == SkillMatchKind.AMBIGUOUS:
                self.repo.db.bump_adaptation_stat("ambiguous_matches", delta=1)
            return skill_match
        # Alias fallback (application shortcut)
        alias_match = self.matcher.match_alias(normalized, self.repo.list_aliases())
        if alias_match.kind in {SkillMatchKind.EXACT, SkillMatchKind.HIGH_CONFIDENCE}:
            return alias_match
        return SkillMatchResult(kind=SkillMatchKind.NO_MATCH, reason_code="no_learned_match")

    def resolve_application_alias(self, raw_app: str) -> str | None:
        return self.vocabulary.resolve_application(raw_app)

    def inspect(self) -> list[str]:
        return self.repo.inspect_summary()

    def dry_run(self, skill_id: str) -> dict | None:
        skill = self.repo.get(skill_id)
        if skill is None:
            # try match by name/trigger
            for s in self.repo.list_skills(include_disabled=True):
                if normalize_phrase(s.name) == normalize_phrase(skill_id):
                    skill = s
                    break
                if any(normalize_phrase(t) == normalize_phrase(skill_id) for t in s.trigger_phrases):
                    skill = s
                    break
        if skill is None:
            return None
        steps = [{"index": i + 1, "tool": st.tool, "args": st.args} for i, st in enumerate(skill.steps)]
        speak = "; ".join(
            f"{i + 1}. {st.tool} {st.args}" for i, st in enumerate(skill.steps)
        )
        return {
            "skill_id": skill.skill_id,
            "name": skill.name,
            "version": skill.version,
            "steps": steps,
            "risk_summary": skill.risk_summary.model_dump(mode="json"),
            "speak_text": speak or "Sin pasos.",
        }
