"""LearnedSkillRepository — declarative YAML files + SQLite metadata."""

from __future__ import annotations

import hashlib
import json
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import yaml

from jarvis_contracts.ids import new_id
from jarvis_core.learning.contracts import (
    AssistantAdaptationStats,
    LearnedAlias,
    LearnedSkill,
    SkillExecutionReceipt,
    SkillStatus,
    VocabularyCorrection,
)
from jarvis_core.learning.risk import SkillRiskAggregator
from jarvis_core.learning.security import confine_path
from jarvis_core.learning.validator import SkillValidationError, SkillValidator


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class LearnedSkillRepository:
    """UNTRUSTED_PERSISTED_CONFIGURATION — revalidated on every load."""

    def __init__(
        self,
        skills_dir: Path,
        db: Any,
        *,
        validator: SkillValidator | None = None,
        risk: SkillRiskAggregator | None = None,
    ) -> None:
        self.skills_dir = Path(skills_dir)
        self.skills_dir.mkdir(parents=True, exist_ok=True)
        self.db = db
        self.validator = validator or SkillValidator()
        self.risk = risk or SkillRiskAggregator()
        self._skills: dict[str, LearnedSkill] = {}
        self._aliases: dict[str, LearnedAlias] = {}
        self._vocabulary: dict[str, VocabularyCorrection] = {}

    # --- skill file IO ---

    def _skill_path(self, skill_id: str) -> Path:
        safe = skill_id.replace("/", "_").replace("\\", "_")
        path = self.skills_dir / f"{safe}.yaml"
        return confine_path(path, self.skills_dir)

    def _checksum(self, data: bytes) -> str:
        return hashlib.sha256(data).hexdigest()

    def _atomic_write(self, path: Path, text: str) -> str:
        path = confine_path(path, self.skills_dir)
        data = text.encode("utf-8")
        fd, tmp_name = tempfile.mkstemp(dir=str(self.skills_dir), suffix=".tmp")
        try:
            with os.fdopen(fd, "wb") as fh:
                fh.write(data)
                fh.flush()
                os.fsync(fh.fileno())
            # backup previous
            if path.exists():
                backup = path.with_suffix(path.suffix + ".bak")
                try:
                    if backup.exists():
                        backup.unlink()
                    path.replace(backup)
                except OSError:
                    pass
            os.replace(tmp_name, path)
        except Exception:
            try:
                os.unlink(tmp_name)
            except OSError:
                pass
            raise
        return self._checksum(data)

    def load_all(self) -> list[LearnedSkill]:
        self._skills.clear()
        loaded: list[LearnedSkill] = []
        if not self.skills_dir.exists():
            return loaded
        for path in sorted(self.skills_dir.glob("*.yaml")):
            try:
                confine_path(path, self.skills_dir)
                raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
                skill = LearnedSkill.model_validate(raw)
                skill = self.validator.validate_or_disable(skill)
                if skill.status != SkillStatus.INVALID:
                    skill = self.risk.attach(skill)
                self._skills[skill.skill_id] = skill
                loaded.append(skill)
                self._sync_skill_row(skill, checksum=self._checksum(path.read_bytes()))
            except Exception as exc:  # noqa: BLE001 — untrusted config
                bad_id = path.stem
                disabled = LearnedSkill(
                    skill_id=bad_id,
                    name=bad_id,
                    trigger_phrases=["__invalid__"],
                    steps=[],
                    enabled=False,
                    status=SkillStatus.INVALID,
                    invalid_reason=f"load_error: {exc}",
                )
                # don't keep invalid without steps in matcher; skip _skills
                self.db.upsert_learned_skill_metadata(
                    skill_id=bad_id,
                    name=bad_id,
                    version=0,
                    status=SkillStatus.INVALID.value,
                    owner="local_user",
                    created_via=None,
                    created_from=None,
                    risk_effective=None,
                    file_checksum=None,
                    trigger_metadata=[],
                    step_metadata=[],
                )
        # restore aliases / vocabulary from db
        self._aliases = {a.phrase: a for a in self.db.list_learned_aliases()}
        self._vocabulary = {v.recognized: v for v in self.db.list_vocabulary_corrections()}
        return loaded

    def list_skills(self, *, include_disabled: bool = False) -> list[LearnedSkill]:
        items = list(self._skills.values())
        if not include_disabled:
            items = [s for s in items if s.enabled and s.status == SkillStatus.ENABLED]
        return sorted(items, key=lambda s: s.name.lower())

    def get(self, skill_id: str) -> LearnedSkill | None:
        return self._skills.get(skill_id)

    def save(self, skill: LearnedSkill, *, confirm: bool = True) -> LearnedSkill:
        if len(self._skills) >= self.validator.limits.max_skills and skill.skill_id not in self._skills:
            raise SkillValidationError("max_skills", "learned skill limit reached")
        skill = self.validator.validate(skill)
        skill = self.risk.attach(skill)
        now = datetime.now(timezone.utc)
        existing = self._skills.get(skill.skill_id)
        if existing is not None:
            skill = skill.model_copy(
                update={
                    "version": existing.version + 1,
                    "updated_at": now,
                    "created_at": existing.created_at,
                }
            )
            self._archive_version(existing)
        else:
            skill = skill.model_copy(update={"created_at": now, "updated_at": now, "version": 1})
        if confirm:
            skill = skill.model_copy(
                update={
                    "provenance": skill.provenance.model_copy(update={"confirmed": True}),
                }
            )
        path = self._skill_path(skill.skill_id)
        checksum = self._atomic_write(path, yaml.safe_dump(skill.to_yaml_dict(), allow_unicode=True, sort_keys=False))
        self._skills[skill.skill_id] = skill
        self._sync_skill_row(skill, checksum=checksum)
        self._archive_version(skill)
        self.db.bump_adaptation_stat("learned_skills", self.count_enabled_skills())
        return skill

    def disable(self, skill_id: str) -> LearnedSkill | None:
        skill = self._skills.get(skill_id)
        if skill is None:
            return None
        updated = skill.model_copy(
            update={
                "enabled": False,
                "status": SkillStatus.DISABLED,
                "updated_at": datetime.now(timezone.utc),
                "version": skill.version + 1,
            }
        )
        self._archive_version(skill)
        path = self._skill_path(skill_id)
        checksum = self._atomic_write(path, yaml.safe_dump(updated.to_yaml_dict(), allow_unicode=True, sort_keys=False))
        self._skills[skill_id] = updated
        self._sync_skill_row(updated, checksum=checksum)
        self._archive_version(updated)
        self.db.bump_adaptation_stat("learned_skills", self.count_enabled_skills())
        return updated

    def delete(self, skill_id: str) -> bool:
        skill = self._skills.pop(skill_id, None)
        path = self._skill_path(skill_id)
        if path.exists():
            # move to .deleted.bak rather than silent unlink for undo
            bak = path.with_suffix(".yaml.deleted")
            try:
                if bak.exists():
                    bak.unlink()
                path.replace(bak)
            except OSError:
                path.unlink(missing_ok=True)
        if skill is not None:
            self.db.mark_learned_skill_deleted(skill_id)
            self.db.bump_adaptation_stat("learned_skills", self.count_enabled_skills())
            return True
        return False

    def count_enabled_skills(self) -> int:
        return sum(1 for s in self._skills.values() if s.enabled and s.status == SkillStatus.ENABLED)

    def _archive_version(self, skill: LearnedSkill) -> None:
        self.db.insert_learned_skill_version(
            skill_id=skill.skill_id,
            version=skill.version,
            status=skill.status.value,
            snapshot=skill.to_yaml_dict(),
        )

    def _sync_skill_row(self, skill: LearnedSkill, *, checksum: str | None) -> None:
        self.db.upsert_learned_skill_metadata(
            skill_id=skill.skill_id,
            name=skill.name,
            version=skill.version,
            status=skill.status.value,
            owner=skill.owner,
            created_via=skill.provenance.created_via,
            created_from=skill.created_from,
            risk_effective=skill.risk_summary.effective.value,
            file_checksum=checksum,
            trigger_metadata=skill.trigger_phrases,
            step_metadata=[{"tool": s.tool, "args": s.args} for s in skill.steps],
        )

    # --- aliases ---

    def save_alias(self, alias: LearnedAlias) -> LearnedAlias:
        self.db.upsert_learned_alias(alias)
        self._aliases[alias.phrase] = alias
        self.db.bump_adaptation_stat("learned_aliases", len(self._aliases))
        return alias

    def list_aliases(self) -> list[LearnedAlias]:
        return [a for a in self._aliases.values() if a.enabled]

    def get_alias(self, phrase: str) -> LearnedAlias | None:
        key = " ".join(phrase.strip().lower().split())
        for a in self._aliases.values():
            if a.enabled and a.phrase == key:
                return a
        return None

    def delete_alias(self, phrase: str) -> bool:
        key = " ".join(phrase.strip().lower().split())
        alias = self._aliases.pop(key, None)
        if alias is None:
            # try match by stored phrase
            for k, a in list(self._aliases.items()):
                if a.phrase == key:
                    alias = self._aliases.pop(k)
                    break
        if alias is None:
            return False
        self.db.delete_learned_alias(alias.alias_id)
        self.db.bump_adaptation_stat("learned_aliases", len(self._aliases))
        return True

    # --- vocabulary ---

    def save_vocabulary(self, correction: VocabularyCorrection) -> VocabularyCorrection:
        self.db.upsert_vocabulary_correction(correction)
        self._vocabulary[correction.recognized] = correction
        return correction

    def list_vocabulary(self) -> list[VocabularyCorrection]:
        return list(self._vocabulary.values())

    def apply_vocabulary(self, text: str) -> str:
        out = text
        for corr in self._vocabulary.values():
            if not corr.enabled:
                continue
            if corr.recognized.lower() in out.lower():
                # case-insensitive replace
                import re

                out = re.sub(re.escape(corr.recognized), corr.canonical, out, flags=re.I)
                corr.applied_count += 1
                self.db.upsert_vocabulary_correction(corr)
        return out

    # --- receipts / stats ---

    def record_receipt(self, receipt: SkillExecutionReceipt) -> None:
        self.db.insert_skill_execution_receipt(receipt)
        skill = self._skills.get(receipt.skill_id)
        if skill is not None:
            if receipt.result == "success":
                self.db.increment_skill_counters(receipt.skill_id, success=1)
            elif receipt.result in {"partial", "failed"}:
                self.db.increment_skill_counters(receipt.skill_id, failure=1)
        self.db.bump_adaptation_stat("skill_executions", delta=1)
        if receipt.result == "success":
            self.db.bump_adaptation_stat("success_count", delta=1)
        elif receipt.result in {"partial", "failed"}:
            self.db.bump_adaptation_stat("failure_count", delta=1)

    def stats(self) -> AssistantAdaptationStats:
        return self.db.get_adaptation_stats()

    def inspect_summary(self) -> list[str]:
        lines: list[str] = []
        for alias in self.list_aliases():
            target = alias.application_id or alias.target_value
            lines.append(f"{alias.phrase} → {target}")
        for skill in self.list_skills():
            tools = " + ".join(s.tool for s in skill.steps)
            triggers = ", ".join(skill.trigger_phrases[:3])
            lines.append(f"{triggers} → {tools}")
        return lines
