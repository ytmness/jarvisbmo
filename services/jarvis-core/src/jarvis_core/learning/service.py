"""LearnedSkillService — facade for Phase 11 learning plane."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from jarvis_core.learning.adaptive import AdaptiveAssistant
from jarvis_core.learning.app_enrollment import ApplicationEnrollmentService
from jarvis_core.learning.classifier import LearningIntentClassifier
from jarvis_core.learning.compiler import SkillCompiler
from jarvis_core.learning.contracts import LearningIntent, LearningLimits, SkillMatchKind
from jarvis_core.learning.correction import CorrectionHandler
from jarvis_core.learning.executor import SkillExecutor
from jarvis_core.learning.persona_learning import PersonaLearningService
from jarvis_core.learning.repository import LearnedSkillRepository
from jarvis_core.learning.resolver import LearnedBehaviorResolver
from jarvis_core.learning.risk import SkillRiskAggregator
from jarvis_core.learning.teach_session import TeachSessionManager
from jarvis_core.learning.ui_enrollment import UIAutomationEnrollmentService
from jarvis_core.learning.validator import SkillValidator
from jarvis_core.learning.vocabulary import UserVocabulary


_CONFIRM_YES = re.compile(r"^(?:s[ií]|sí|confirmo|ok|vale|guarda(?:lo)?)$", re.I)
_CONFIRM_NO = re.compile(r"^(?:no|niego|cancel(?:a|ar))$", re.I)
_APP_ENROLL_NAME = re.compile(r"aprende\s+a\s+abrir\s+(.+)$", re.I)


class LearnedSkillService:
    def __init__(
        self,
        *,
        repository: LearnedSkillRepository,
        resolver: LearnedBehaviorResolver,
        executor: SkillExecutor,
        teach: TeachSessionManager,
        corrections: CorrectionHandler,
        enrollment: ApplicationEnrollmentService,
        adaptive: AdaptiveAssistant,
        persona: PersonaLearningService,
        classifier: LearningIntentClassifier | None = None,
        vocabulary: UserVocabulary | None = None,
        compiler: SkillCompiler | None = None,
        limits: LearningLimits | None = None,
        ui_enrollment: UIAutomationEnrollmentService | None = None,
    ) -> None:
        self.repository = repository
        self.resolver = resolver
        self.executor = executor
        self.teach = teach
        self.corrections = corrections
        self.enrollment = enrollment
        self.adaptive = adaptive
        self.persona = persona
        self.classifier = classifier or LearningIntentClassifier()
        self.vocabulary = vocabulary or UserVocabulary(repository)
        self.compiler = compiler or SkillCompiler(
            resolve_app=self.resolver.resolve_application_alias,
        )
        self.limits = limits or LearningLimits()
        self.ui_enrollment = ui_enrollment
        self.pending_skill_execution: dict[str, Any] | None = None
        self.last_learning: dict[str, Any] = {}

    @classmethod
    def create(
        cls,
        *,
        root: Path,
        data_dir: Path,
        db: Any,
        tool_ids: list[str],
        risk_map: dict,
        executable_registry: Any,
        limits: LearningLimits | None = None,
    ) -> LearnedSkillService:
        limits = limits or LearningLimits()
        validator = SkillValidator(known_tool_ids=tool_ids, limits=limits)
        risk = SkillRiskAggregator(risk_map)
        repo = LearnedSkillRepository(
            data_dir / "skills",
            db,
            validator=validator,
            risk=risk,
        )
        repo.load_all()
        vocab = UserVocabulary(repo)
        resolver = LearnedBehaviorResolver(repo, vocab)
        executor = SkillExecutor(repo, risk=risk)
        compiler = SkillCompiler(resolve_app=resolver.resolve_application_alias)
        teach = TeachSessionManager(repo, compiler)
        corrections = CorrectionHandler(repo, vocab, resolve_app=resolver.resolve_application_alias)
        enrollment = ApplicationEnrollmentService(
            data_apps_dir=data_dir / "windows" / "apps",
            db=db,
            executable_registry=executable_registry,
        )
        # load learned apps into registry
        if hasattr(executable_registry, "load_learned"):
            executable_registry.load_learned(data_dir / "windows" / "apps")
        adaptive = AdaptiveAssistant(db, limits=limits)
        persona = PersonaLearningService(db)
        ui_enrollment = UIAutomationEnrollmentService(
            manifests_dir=root / "config" / "windows" / "manifests",
            learned_apps_dir=data_dir / "windows" / "apps",
        )
        return cls(
            repository=repo,
            resolver=resolver,
            executor=executor,
            teach=teach,
            corrections=corrections,
            enrollment=enrollment,
            adaptive=adaptive,
            persona=persona,
            vocabulary=vocab,
            compiler=compiler,
            limits=limits,
            ui_enrollment=ui_enrollment,
        )

    def handle_turn(
        self,
        text: str,
        *,
        last_routing: dict[str, Any] | None = None,
        conversation_session_id: str | None = None,
        authority_ok: bool = True,
    ) -> dict[str, Any] | None:
        """Handle learning-related turns. Returns None if not a learning turn."""
        if not authority_ok:
            # Web/Memory/Vision cannot create learning
            return None

        normalized = self.vocabulary.normalize_transcript(text)
        t = " ".join(normalized.strip().split())

        # Pending confirmations for corrections / enrollment / persona / adaptive
        if self.corrections.pending is not None and (_CONFIRM_YES.match(t) or _CONFIRM_NO.match(t)):
            result = self.corrections.confirm(yes=bool(_CONFIRM_YES.match(t)))
            self.last_learning = {"kind": "correction_confirm", **result}
            return {**result, "route": "learning", "intent": "CORRECTION"}

        if self.enrollment.pending is not None and (_CONFIRM_YES.match(t) or _CONFIRM_NO.match(t)):
            result = self.enrollment.confirm(yes=bool(_CONFIRM_YES.match(t)))
            self.last_learning = {"kind": "enrollment_confirm", **result}
            return {**result, "route": "learning", "intent": "APPLICATION_ENROLLMENT"}

        if self.persona.pending is not None and (_CONFIRM_YES.match(t) or _CONFIRM_NO.match(t)):
            result = self.persona.confirm(yes=bool(_CONFIRM_YES.match(t)))
            self.last_learning = {"kind": "persona_confirm", **result}
            return {**result, "route": "learning", "intent": "PERSONA_PREFERENCE"}

        if self.adaptive.pending is not None and (_CONFIRM_YES.match(t) or _CONFIRM_NO.match(t)):
            result = self.adaptive.resolve(accept=bool(_CONFIRM_YES.match(t)))
            self.last_learning = {"kind": "adaptive_confirm", **result}
            return {**result, "route": "learning", "intent": "IMPROVEMENT_SUGGESTION"}

        # Active teach session commands / naming
        if self.teach.is_active():
            teach_result = self.teach.handle_command(t)
            if teach_result is not None:
                self.last_learning = {"kind": "teach", **teach_result}
                return {**teach_result, "route": "learning", "intent": "TEACH_COMMAND"}

        intent = self.classifier.classify(t)

        if intent == LearningIntent.INSPECT_SKILLS:
            lines = self.resolver.inspect()
            speak = "No he aprendido nada todavía." if not lines else "He aprendido: " + "; ".join(lines)
            # dry-run style detail for "qué haces cuando digo X"
            m = re.search(r"cuando\s+digo\s+(.+)$", t, re.I)
            if m:
                dry = self.resolver.dry_run(m.group(1).strip())
                if dry:
                    speak = dry["speak_text"]
            self.last_learning = {"kind": "inspect", "lines": lines}
            return {"handled": True, "speak_text": speak, "route": "learning", "intent": intent.value}

        if intent == LearningIntent.DRY_RUN:
            m = re.search(r"(?:si\s+digo|diga)\s+(.+)$", t, re.I)
            target = m.group(1).strip() if m else t
            dry = self.resolver.dry_run(target)
            if dry is None:
                match = self.resolver.resolve(target)
                if match.skill:
                    dry = self.resolver.dry_run(match.skill.skill_id)
            speak = dry["speak_text"] if dry else "No tengo una rutina con ese nombre."
            self.last_learning = {"kind": "dry_run", "result": dry}
            return {"handled": True, "speak_text": speak, "route": "learning", "intent": intent.value, "dry_run": True}

        if intent == LearningIntent.APPLICATION_ENROLLMENT:
            m = _APP_ENROLL_NAME.search(t)
            name = m.group(1).strip() if m else t
            proposal = self.enrollment.propose(name)
            speak = self.enrollment.speak_ask(proposal)
            self.last_learning = {"kind": "enrollment", "proposal": proposal.model_dump(mode="json")}
            return {
                "handled": True,
                "speak_text": speak,
                "route": "learning",
                "intent": intent.value,
                "awaiting_confirmation": proposal.status == "pending",
            }

        if intent == LearningIntent.CORRECTION:
            proposal = self.corrections.parse(t, last_routing=last_routing)
            if proposal is None:
                return None
            speak = self.corrections.speak_ask(proposal)
            self.last_learning = {"kind": "correction", "proposal": proposal.model_dump(mode="json")}
            return {
                "handled": True,
                "speak_text": speak,
                "route": "learning",
                "intent": intent.value,
                "awaiting_confirmation": True,
            }

        if intent == LearningIntent.PERSONA_PREFERENCE:
            proposal = self.persona.parse(t)
            if proposal is None:
                return None
            self.last_learning = {"kind": "persona", "proposal": proposal.model_dump(mode="json")}
            return {
                "handled": True,
                "speak_text": proposal.speak_preview,
                "route": "learning",
                "intent": intent.value,
                "awaiting_confirmation": True,
            }

        if intent == LearningIntent.SKILL_CREATE:
            # Direct instruction?
            skill = self.compiler.compile_direct(
                t,
                created_via="voice",
                source_session=conversation_session_id,
            )
            if skill is not None:
                # Ensure application exists for app.open steps
                for step in skill.steps:
                    if step.tool == "app.open":
                        exe = step.args.get("executable_id")
                        if exe and self.enrollment.registry.get(exe) is None:
                            # try enroll flow for that name
                            proposal = self.enrollment.propose(exe)
                            if proposal.status == "not_found":
                                return {
                                    "handled": True,
                                    "speak_text": self.enrollment.speak_ask(proposal),
                                    "route": "learning",
                                    "intent": LearningIntent.APPLICATION_ENROLLMENT.value,
                                }
                            return {
                                "handled": True,
                                "speak_text": (
                                    f"Primero necesito registrar {exe}. "
                                    + self.enrollment.speak_ask(proposal)
                                ),
                                "route": "learning",
                                "intent": LearningIntent.APPLICATION_ENROLLMENT.value,
                                "awaiting_confirmation": True,
                            }
                result = self.teach.preview_direct_skill(skill)
                self.last_learning = {"kind": "skill_create_direct", **result}
                return {**result, "route": "learning", "intent": intent.value}

            # Start demonstration session
            session = self.teach.start(
                created_via="voice",
                conversation_session_id=conversation_session_id,
            )
            self.last_learning = {"kind": "teach_start", "session": session.model_dump(mode="json")}
            return {
                "handled": True,
                "speak_text": "Claro. ¿Cómo quieres llamarla?",
                "route": "learning",
                "intent": intent.value,
                "teach_state": session.state.value,
            }

        if intent == LearningIntent.SKILL_DELETE:
            # Extract name roughly
            m = re.search(r"olvida\s+(?:la\s+)?(?:rutina\s+)?(.+)$", t, re.I)
            name = m.group(1).strip() if m else ""
            target = None
            for s in self.repository.list_skills(include_disabled=True):
                if name and (name.lower() in s.name.lower() or any(name.lower() in tr for tr in s.trigger_phrases)):
                    target = s
                    break
            if target is None:
                # alias forget: "cuando digo X ya no"
                m2 = re.search(r"cuando\s+digo\s+(.+?)\s+ya\s+no", t, re.I)
                if m2:
                    phrase = m2.group(1).strip()
                    ok = self.vocabulary.forget_application(phrase)
                    return {
                        "handled": True,
                        "speak_text": "Olvidado." if ok else "No tenía ese alias.",
                        "route": "learning",
                        "intent": intent.value,
                    }
                return {"handled": True, "speak_text": "No encontré esa rutina.", "route": "learning", "intent": intent.value}
            disabled = self.repository.disable(target.skill_id)
            return {
                "handled": True,
                "speak_text": f"Desactivé {target.name}." if disabled else "No pude desactivarla.",
                "route": "learning",
                "intent": intent.value,
            }

        if intent == LearningIntent.MEMORY_FACT:
            # leave to existing memory path
            return None

        return None

    def try_resolve_skill(self, text: str) -> dict[str, Any] | None:
        match = self.resolver.resolve(text)
        if match.kind == SkillMatchKind.AMBIGUOUS:
            names = ", ".join(s.name for s in match.candidates)
            self.last_learning = {"kind": "ambiguous", "candidates": names}
            return {
                "route": "learned_skill",
                "ambiguity": True,
                "speak_text": f"¿Te refieres a {names}?",
                "candidates": [s.skill_id for s in match.candidates],
            }
        if match.kind in {SkillMatchKind.EXACT, SkillMatchKind.HIGH_CONFIDENCE} and match.skill is not None:
            self.last_learning = {
                "kind": "skill_match",
                "skill_id": match.skill.skill_id,
                "confidence": match.confidence,
                "match_kind": match.kind.value,
            }
            return {
                "route": "learned_skill",
                "skill_id": match.skill.skill_id,
                "skill": match.skill,
                "confidence": match.confidence,
                "match_kind": match.kind.value,
            }
        if match.alias is not None:
            app_id = match.alias.application_id or match.alias.target_value
            return {
                "route": "fast_path",
                "tool_id": "app.open",
                "arguments": {"executable_id": app_id},
                "confidence": match.confidence,
                "from_alias": True,
            }
        return None

    def status(self) -> dict[str, Any]:
        stats = self.adaptive.stats()
        return {
            "skills": [s.model_dump(mode="json") for s in self.repository.list_skills(include_disabled=True)],
            "aliases": [a.model_dump(mode="json") for a in self.repository.list_aliases()],
            "vocabulary": self.vocabulary.list_all(),
            "teach_active": self.teach.is_active(),
            "teach_state": self.teach.active.state.value if self.teach.active else None,
            "stats": stats.model_dump(mode="json"),
            "last_learning": self.last_learning,
            "adaptive_suggestions_enabled": self.limits.adaptive_suggestions_enabled,
        }
