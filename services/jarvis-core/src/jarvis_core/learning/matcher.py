"""SkillMatcher — deterministic + normalized phrase matching for learned behavior."""

from __future__ import annotations

import re
import unicodedata

from jarvis_core.learning.contracts import (
    LearnedAlias,
    LearnedSkill,
    SkillMatchKind,
    SkillMatchResult,
)
from jarvis_core.learning.security import ReservedPhraseRegistry


def normalize_phrase(text: str) -> str:
    s = " ".join((text or "").strip().lower().split())
    s = unicodedata.normalize("NFKD", s)
    s = "".join(ch for ch in s if not unicodedata.combining(ch))
    s = re.sub(r"[.!?¿¡]+$", "", s)
    return s.strip()


class SkillMatcher:
    def __init__(
        self,
        *,
        reserved: ReservedPhraseRegistry | None = None,
    ) -> None:
        self.reserved = reserved or ReservedPhraseRegistry()

    def match_skill(self, text: str, skills: list[LearnedSkill]) -> SkillMatchResult:
        phrase = normalize_phrase(text)
        if not phrase or self.reserved.is_reserved(phrase):
            return SkillMatchResult(kind=SkillMatchKind.NO_MATCH, reason_code="reserved_or_empty")

        exact: list[LearnedSkill] = []
        high: list[tuple[LearnedSkill, float]] = []
        for skill in skills:
            if not skill.enabled:
                continue
            for trigger in skill.trigger_phrases:
                nt = normalize_phrase(trigger)
                if not nt:
                    continue
                if phrase == nt:
                    exact.append(skill)
                elif nt in phrase or phrase in nt:
                    # prefer longer trigger overlap
                    overlap = len(nt) / max(len(phrase), 1)
                    if overlap >= 0.6:
                        high.append((skill, overlap))

        # de-dupe exact by skill_id, prefer longest trigger
        if exact:
            unique = {s.skill_id: s for s in exact}
            if len(unique) == 1:
                skill = next(iter(unique.values()))
                return SkillMatchResult(
                    kind=SkillMatchKind.EXACT,
                    skill=skill,
                    confidence=1.0,
                    reason_code="exact_trigger",
                )
            return SkillMatchResult(
                kind=SkillMatchKind.AMBIGUOUS,
                candidates=list(unique.values()),
                confidence=0.5,
                reason_code="ambiguous_exact",
            )

        if high:
            # highest overlap; if top two close → ambiguous
            high.sort(key=lambda x: x[1], reverse=True)
            best_skill, best_score = high[0]
            rivals = [s for s, score in high if s.skill_id != best_skill.skill_id and score >= best_score - 0.05]
            if rivals:
                return SkillMatchResult(
                    kind=SkillMatchKind.AMBIGUOUS,
                    candidates=[best_skill, *rivals],
                    confidence=best_score,
                    reason_code="ambiguous_overlap",
                )
            if best_score >= 0.75:
                return SkillMatchResult(
                    kind=SkillMatchKind.HIGH_CONFIDENCE,
                    skill=best_skill,
                    confidence=best_score,
                    reason_code="high_confidence_overlap",
                )

        return SkillMatchResult(kind=SkillMatchKind.NO_MATCH, reason_code="no_match")

    def match_alias(self, text: str, aliases: list[LearnedAlias]) -> SkillMatchResult:
        phrase = normalize_phrase(text)
        if not phrase:
            return SkillMatchResult(kind=SkillMatchKind.NO_MATCH, reason_code="empty")
        hits: list[LearnedAlias] = []
        for alias in aliases:
            if not alias.enabled:
                continue
            na = normalize_phrase(alias.phrase)
            if na == phrase or na in phrase:
                hits.append(alias)
        if not hits:
            return SkillMatchResult(kind=SkillMatchKind.NO_MATCH, reason_code="no_alias")
        if len(hits) == 1:
            return SkillMatchResult(
                kind=SkillMatchKind.EXACT,
                alias=hits[0],
                confidence=1.0,
                reason_code="exact_alias",
            )
        # prefer longest phrase
        hits.sort(key=lambda a: len(a.phrase), reverse=True)
        if normalize_phrase(hits[0].phrase) != normalize_phrase(hits[1].phrase):
            return SkillMatchResult(
                kind=SkillMatchKind.HIGH_CONFIDENCE,
                alias=hits[0],
                confidence=0.9,
                reason_code="longest_alias",
            )
        return SkillMatchResult(kind=SkillMatchKind.AMBIGUOUS, confidence=0.5, reason_code="ambiguous_alias")
