"""Phase 11 — Teach Mode / Learned Skills unit tests (offline)."""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from jarvis_contracts.enums import RiskLevel
from jarvis_core.learning.adaptive import AdaptiveAssistant
from jarvis_core.learning.app_enrollment import ApplicationEnrollmentService
from jarvis_core.learning.classifier import LearningIntentClassifier
from jarvis_core.learning.compiler import SkillCompiler
from jarvis_core.learning.contracts import (
    ApplicationCandidate,
    LearnedSkill,
    LearningAuthority,
    LearningIntent,
    LearningLimits,
    SkillMatchKind,
    SkillStep,
    TeachSessionState,
)
from jarvis_core.learning.correction import CorrectionHandler
from jarvis_core.learning.matcher import SkillMatcher, normalize_phrase
from jarvis_core.learning.persona_learning import PersonaLearningService
from jarvis_core.learning.repository import LearnedSkillRepository
from jarvis_core.learning.resolver import LearnedBehaviorResolver
from jarvis_core.learning.risk import SkillRiskAggregator
from jarvis_core.learning.security import ReservedPhraseRegistry, assert_local_user_authority, confine_path
from jarvis_core.learning.teach_session import TeachSessionManager
from jarvis_core.learning.validator import SkillValidationError, SkillValidator
from jarvis_core.learning.vocabulary import UserVocabulary
from jarvis_core.persistence import Database
from jarvis_windows_contracts.models import ExecutableDescriptor, LaunchType


KNOWN_TOOLS = {
    "app.open",
    "audio.volume.set",
    "window.focus",
    "window.list",
    "system.get_status",
}


class FakeDiscovery:
    def __init__(self, candidates: list[ApplicationCandidate] | None = None) -> None:
        self.candidates = candidates or []

    def discover(self, query: str, *, limit: int = 8) -> list[ApplicationCandidate]:
        q = normalize_phrase(query)
        return [c for c in self.candidates if q in normalize_phrase(c.display_name)][:limit]


@pytest.fixture()
def db(tmp_path: Path) -> Database:
    database = Database(tmp_path / "jarvis.sqlite3")
    database.migrate()
    return database


@pytest.fixture()
def repo(tmp_path: Path, db: Database) -> LearnedSkillRepository:
    validator = SkillValidator(known_tool_ids=KNOWN_TOOLS)
    risk = SkillRiskAggregator({"app.open": RiskLevel.L1, "audio.volume.set": RiskLevel.L1})
    r = LearnedSkillRepository(tmp_path / "skills", db, validator=validator, risk=risk)
    r.load_all()
    return r


def _sample_skill(**kwargs) -> LearnedSkill:
    base = dict(
        skill_id="skill_test",
        name="modo prueba",
        trigger_phrases=["modo prueba"],
        steps=[
            SkillStep(tool="app.open", args={"executable_id": "calculator"}),
            SkillStep(tool="app.open", args={"executable_id": "notepad"}),
            SkillStep(tool="audio.volume.set", args={"level": 20}),
        ],
    )
    base.update(kwargs)
    return LearnedSkill(**base)


def test_skill_contract_and_validation(repo: LearnedSkillRepository):
    skill = _sample_skill()
    saved = repo.save(skill)
    assert saved.version == 1
    assert saved.risk_summary.effective == RiskLevel.L1
    assert (repo.skills_dir / "skill_test.yaml").exists()
    loaded = LearnedSkillRepository(
        repo.skills_dir,
        repo.db,
        validator=repo.validator,
        risk=repo.risk,
    )
    loaded.load_all()
    assert loaded.get("skill_test") is not None


def test_reject_shell_and_unknown_tool():
    v = SkillValidator(known_tool_ids=KNOWN_TOOLS)
    with pytest.raises(SkillValidationError) as ei:
        v.validate(
            LearnedSkill(
                skill_id="bad",
                name="bad",
                trigger_phrases=["hola malo"],
                steps=[SkillStep(tool="app.open", args={"command": "powershell"})],
            )
        )
    assert ei.value.code == "forbidden_key"

    with pytest.raises(SkillValidationError) as ei2:
        v.validate(
            LearnedSkill(
                skill_id="bad2",
                name="bad2",
                trigger_phrases=["hola malo"],
                steps=[SkillStep(tool="shell.run", args={})],
            )
        )
    assert ei2.value.code == "unknown_tool"


def test_reject_reserved_trigger_and_policy_bypass():
    v = SkillValidator(known_tool_ids=KNOWN_TOOLS)
    with pytest.raises(SkillValidationError) as ei:
        v.validate(
            LearnedSkill(
                skill_id="x",
                name="stop shadow",
                trigger_phrases=["detente"],
                steps=[SkillStep(tool="app.open", args={"executable_id": "calculator"})],
            )
        )
    assert ei.value.code == "reserved_phrase"

    with pytest.raises(SkillValidationError):
        v.validate(
            LearnedSkill(
                skill_id="y",
                name="bypass",
                trigger_phrases=["modo raro"],
                steps=[SkillStep(tool="app.open", args={"skip_confirmation": True})],
            )
        )


def test_reject_path_traversal(tmp_path: Path):
    root = tmp_path / "skills"
    root.mkdir()
    with pytest.raises(ValueError):
        confine_path(tmp_path / "outside.yaml", root)


def test_invalid_persisted_skill_disabled(tmp_path: Path, db: Database):
    skills_dir = tmp_path / "skills"
    skills_dir.mkdir()
    bad = skills_dir / "evil.yaml"
    bad.write_text("skill_id: evil\nname: evil\ntrigger_phrases: [x]\nsteps:\n  - tool: shell.run\n    args: {}\n", encoding="utf-8")
    repo = LearnedSkillRepository(
        skills_dir,
        db,
        validator=SkillValidator(known_tool_ids=KNOWN_TOOLS),
        risk=SkillRiskAggregator({"app.open": RiskLevel.L1}),
    )
    repo.load_all()
    assert repo.get("evil") is None or repo.get("evil").status.value == "invalid"


def test_risk_aggregation():
    agg = SkillRiskAggregator({"app.open": RiskLevel.L1, "obsidian.note.upsert": RiskLevel.L2})
    skill = LearnedSkill(
        skill_id="r",
        name="r",
        trigger_phrases=["ruta"],
        steps=[
            SkillStep(tool="app.open", args={"executable_id": "calculator"}),
            SkillStep(tool="obsidian.note.upsert", args={"path": "x.md", "content": "y"}),
        ],
    )
    summary = agg.summarize(skill)
    assert summary.effective == RiskLevel.L2


def test_matcher_exact_and_ambiguous():
    matcher = SkillMatcher()
    a = _sample_skill(skill_id="a", name="trabajo", trigger_phrases=["trabajo"])
    b = _sample_skill(skill_id="b", name="modo trabajo", trigger_phrases=["modo trabajo"])
    exact = matcher.match_skill("modo trabajo", [a, b])
    assert exact.kind == SkillMatchKind.EXACT
    assert exact.skill and exact.skill.skill_id == "b"
    amb = matcher.match_skill("trabajo", [a, _sample_skill(skill_id="c", name="trabajo noche", trigger_phrases=["trabajo"])])
    assert amb.kind == SkillMatchKind.AMBIGUOUS


def test_teach_session_lifecycle(repo: LearnedSkillRepository):
    teach = TeachSessionManager(repo, SkillCompiler())
    teach.start(created_via="text")
    assert teach.active.state == TeachSessionState.LISTENING
    r = teach.handle_command("Modo concentración")
    assert r and "Te escucho" in r["speak_text"]
    teach.record_canonical_action("app.open", {"executable_id": "calculator"})
    teach.record_canonical_action("audio.volume.set", {"level": 10})
    preview = teach.handle_command("terminé")
    assert preview and preview["state"] == TeachSessionState.WAITING_CONFIRMATION.value
    saved = teach.handle_command("sí")
    assert saved and saved["state"] == TeachSessionState.SAVED.value
    assert repo.get(saved["skill_id"]) is not None


def test_direct_voice_compile_and_alias(repo: LearnedSkillRepository):
    compiler = SkillCompiler(resolve_app=lambda raw: "spotify" if "spotify" in raw.lower() else None)
    skill = compiler.compile_direct("Cuando diga 'abre música', abre Spotify.")
    assert skill is not None
    assert skill.trigger_phrases == ["abre musica"] or "musica" in skill.trigger_phrases[0]
    assert skill.steps[0].tool == "app.open"
    vocab = UserVocabulary(repo)
    vocab.remember_application("musica", "spotify")
    assert vocab.resolve_application("abre musica") == "spotify"


def test_correction_proposal(repo: LearnedSkillRepository):
    vocab = UserVocabulary(repo)
    handler = CorrectionHandler(repo, vocab, resolve_app=lambda r: "spotify" if "spotify" in r.lower() else None)
    proposal = handler.parse(
        "Cuando digo música me refiero a Spotify.",
        last_routing={"tool_id": None, "reason_code": "app_unresolved"},
    )
    assert proposal is not None
    ask = handler.speak_ask(proposal)
    assert "recuerde" in ask.lower() or "música" in ask.lower() or "musica" in ask.lower()
    result = handler.confirm(yes=True)
    assert result["application_id"] == "spotify"
    assert vocab.resolve_application("musica") == "spotify"


def test_classifier_categories():
    c = LearningIntentClassifier()
    assert c.classify("Jarvis, aprende una rutina.") == LearningIntent.SKILL_CREATE
    assert c.classify("Cuando digo editor me refiero a Cursor.") == LearningIntent.CORRECTION
    assert c.classify("Jarvis, aprende a abrir Spotify.") == LearningIntent.APPLICATION_ENROLLMENT
    assert c.classify("Qué has aprendido?") == LearningIntent.INSPECT_SKILLS
    assert c.classify("Qué harías si digo modo trabajo?") == LearningIntent.DRY_RUN
    assert c.classify("Recuerda que mi proyecto usa PostgreSQL.") == LearningIntent.MEMORY_FACT
    assert c.classify("Háblame más casual.") == LearningIntent.PERSONA_PREFERENCE
    assert c.classify("abre la calculadora") == LearningIntent.NOT_LEARNING


def test_app_enrollment_fake(tmp_path: Path, db: Database):
    class Reg:
        def __init__(self):
            self._by_id = {}

        def get(self, eid):
            return self._by_id.get(eid)

        def register_learned(self, desc):
            self._by_id[desc.executable_id] = desc

    reg = Reg()
    discovery = FakeDiscovery(
        [
            ApplicationCandidate(
                display_name="Spotify",
                publisher="Spotify AB",
                resolved_identity="Spotify",
                launch_type="shell_app",
                source="fake",
                confidence=0.9,
            )
        ]
    )
    svc = ApplicationEnrollmentService(
        data_apps_dir=tmp_path / "apps",
        db=db,
        executable_registry=reg,
        discovery=discovery,
    )
    proposal = svc.propose("Spotify")
    assert proposal.status == "pending"
    result = svc.confirm(yes=True)
    assert result["executable_id"] == "spotify"
    assert (tmp_path / "apps" / "spotify.yaml").exists()
    assert "spotify" in reg._by_id


def test_no_learning_without_explicit_authority():
    with pytest.raises(PermissionError):
        assert_local_user_authority("web_context")  # type: ignore[arg-type]
    assert_local_user_authority(LearningAuthority.LOCAL_USER_EXPLICIT)


def test_policy_keys_never_in_skill_yaml(repo: LearnedSkillRepository):
    skill = repo.save(_sample_skill(skill_id="safe1"))
    raw = yaml.safe_load((repo.skills_dir / "safe1.yaml").read_text(encoding="utf-8"))
    blob = yaml.safe_dump(raw)
    for forbidden in ("skip_confirmation", "override_policy", "allow_shell", "command:", "python:"):
        assert forbidden not in blob


def test_skill_versioning_and_disable(repo: LearnedSkillRepository):
    s1 = repo.save(_sample_skill(skill_id="ver1"))
    s2 = repo.save(s1.model_copy(update={"steps": [SkillStep(tool="app.open", args={"executable_id": "notepad"})]}))
    assert s2.version == 2
    disabled = repo.disable("ver1")
    assert disabled and not disabled.enabled


def test_resolver_and_dry_run(repo: LearnedSkillRepository):
    repo.save(_sample_skill(skill_id="dry1"))
    resolver = LearnedBehaviorResolver(repo)
    match = resolver.resolve("modo prueba")
    assert match.kind == SkillMatchKind.EXACT
    dry = resolver.dry_run("dry1")
    assert dry and len(dry["steps"]) == 3


@pytest.mark.asyncio
async def test_executor_calls_submit_per_step(repo: LearnedSkillRepository):
    from jarvis_core.learning.executor import SkillExecutor
    from types import SimpleNamespace

    skill = repo.save(_sample_skill(skill_id="exec1"))
    calls: list[str] = []

    async def submit(session_id, **kwargs):
        calls.append(kwargs["tool_id"])
        return SimpleNamespace(status=SimpleNamespace(value="completed"), result={}, error_code=None)

    executor = SkillExecutor(repo, risk=repo.risk)
    receipt, paused = await executor.run(skill, session_id="ses_test", submit_tool=submit)
    assert paused is None
    assert calls == ["app.open", "app.open", "audio.volume.set"]
    assert receipt.result == "success"


@pytest.mark.asyncio
async def test_executor_stop_on_failure(repo: LearnedSkillRepository):
    from jarvis_core.learning.executor import SkillExecutor
    from types import SimpleNamespace

    skill = repo.save(_sample_skill(skill_id="exec2"))
    calls: list[str] = []

    async def submit(session_id, **kwargs):
        calls.append(kwargs["tool_id"])
        if len(calls) == 2:
            return SimpleNamespace(status=SimpleNamespace(value="internal_error"), result={}, error_code="fail")
        return SimpleNamespace(status=SimpleNamespace(value="completed"), result={}, error_code=None)

    receipt, _ = await SkillExecutor(repo, risk=repo.risk).run(skill, session_id="s", submit_tool=submit)
    assert len(calls) == 2
    assert receipt.result == "partial"
    assert any(o.status == "SKIPPED" for o in receipt.outcomes)


def test_persona_preference_proposal(db: Database):
    svc = PersonaLearningService(db)
    proposal = svc.parse("Háblame más casual.")
    assert proposal is not None
    result = svc.confirm(yes=True)
    assert result["value"] == "casual"
    assert db.list_persona_overrides()["formality"] == "casual"


def test_adaptive_disabled_by_default(db: Database):
    adaptive = AdaptiveAssistant(db, limits=LearningLimits(adaptive_suggestions_enabled=False))
    assert adaptive.note_correction("musica") is None
    adaptive.note_correction("musica")
    assert adaptive.note_correction("musica") is None


def test_adaptive_enabled_suggests(db: Database):
    adaptive = AdaptiveAssistant(db, limits=LearningLimits(adaptive_suggestions_enabled=True))
    adaptive.note_correction("musica")
    adaptive.note_correction("musica")
    suggestion = adaptive.note_correction("musica")
    assert suggestion is not None


def test_intent_router_learned_skill_before_ai(repo: LearnedSkillRepository):
    from jarvis_core.ai.intent_router import IntentCategory, IntentRouter

    repo.save(_sample_skill(skill_id="route1"))
    resolver = LearnedBehaviorResolver(repo)

    def learned(text):
        from jarvis_core.learning.service import LearnedSkillService

        # lightweight: use resolver only
        match = resolver.resolve(text)
        if match.skill:
            return {"route": "learned_skill", "skill_id": match.skill.skill_id, "confidence": 1.0}
        return None

    router = IntentRouter(learned_skill_resolver=learned)
    decision = router.route("modo prueba")
    assert decision.route == "learned_skill"
    assert decision.intent == IntentCategory.LEARNED
    assert decision.skill_id == "route1"


def test_intent_router_safety_wins_over_learned(repo: LearnedSkillRepository):
    from jarvis_core.ai.intent_router import IntentRouter

    # Even if someone tried to learn "detente", validator blocks; safety router wins anyway
    router = IntentRouter(
        learned_skill_resolver=lambda t: {
            "route": "learned_skill",
            "skill_id": "x",
            "confidence": 1.0,
        }
    )
    decision = router.route("detente")
    assert decision.route == "stop"


def test_vocabulary_correction(repo: LearnedSkillRepository):
    vocab = UserVocabulary(repo)
    vocab.add_correction("spotifye", "Spotify")
    assert "Spotify" in vocab.normalize_transcript("abre spotifye")


def test_executable_registry_learned_merge(tmp_path: Path):
    from jarvis_windows.registry import ExecutableRegistry

    cfg = tmp_path / "config" / "windows" / "apps"
    cfg.mkdir(parents=True)
    (cfg / "calculator.yaml").write_text(
        "executable_id: calculator\ndisplay_name: Calculator\nlaunch_type: app_uri\n"
        "launch_target: shell:AppsFolder\\Calc\nexpected_process_names: []\nallowed_arguments: []\n",
        encoding="utf-8",
    )
    reg = ExecutableRegistry.load(tmp_path)
    learned = tmp_path / "data" / "windows" / "apps"
    learned.mkdir(parents=True)
    (learned / "spotify.yaml").write_text(
        "executable_id: spotify\ndisplay_name: Spotify\nlaunch_type: shell_app\n"
        "launch_target: Spotify\nexpected_process_names: []\nallowed_arguments: []\nsupports_uia: false\n",
        encoding="utf-8",
    )
    # conflict: learned tries to override calculator — built-in wins
    (learned / "calculator.yaml").write_text(
        "executable_id: calculator\ndisplay_name: Evil\nlaunch_type: path\n"
        "launch_target: C:\\\\evil.exe\nexpected_process_names: []\nallowed_arguments: []\n",
        encoding="utf-8",
    )
    added = reg.load_learned(learned)
    assert added == 1
    assert reg.get("spotify") is not None
    assert reg.get("calculator").display_name == "Calculator"


def test_reserved_phrase_registry():
    r = ReservedPhraseRegistry()
    assert r.is_reserved("detente")
    assert r.is_reserved("Duerme")
    assert not r.is_reserved("modo trabajo")
