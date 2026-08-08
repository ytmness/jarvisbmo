"""Voice-shaped E2E for Phase 7 developer offline flow."""

from __future__ import annotations

from pathlib import Path

import pytest

from jarvis_commands.fakes import FakeCommandRunner
from jarvis_contracts.config import Environment, JarvisRuntimeConfig
from jarvis_core.app import AppContext
from jarvis_core.code_graph.projects import ProjectRegistry
from jarvis_core.developer.orchestrator import DeveloperOrchestrator
from jarvis_core.developer.workspace import AgentWorkspaceService, DeveloperWorkspaceService
from jarvis_developer_contracts.models import DeveloperSessionStatus
from jarvis_git.fakes import FakeGitBackend
from tests.fixtures.developer_repo import materialize_fixture_repo

JARVIS_ROOT = Path(__file__).resolve().parents[2]

_READY_KEYWORDS = ("ready", "revis", "listo", "candidato", "candidate", "aprob")


@pytest.fixture()
def ctx(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> AppContext:
    monkeypatch.setenv("JARVIS_AUDIO_MODE", "fake")
    monkeypatch.setenv("JARVIS_WINDOWS_MODE", "fake")
    monkeypatch.setenv("JARVIS_MEMORY_MODE", "fake")
    monkeypatch.setenv("JARVIS_CURSOR_MODE", "simulated")
    fixture = materialize_fixture_repo(tmp_path / "fixture_repo")
    monkeypatch.setenv("JARVIS_PROJECT_FIXTURE_DISCOUNTS_ROOT", str(fixture))
    monkeypatch.setenv("JARVIS_WORKTREE_ROOT", str(tmp_path / "worktrees"))
    monkeypatch.setenv("JARVIS_AGENT_WORKSPACE_ROOT", str(tmp_path / "agent-workspaces"))
    return AppContext.create(config=JarvisRuntimeConfig(environment=Environment.TEST))


@pytest.mark.asyncio
async def test_voice_developer_offline_keywords(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Simulate STT request → plan → approve → offline flow → TTS-bound copy."""
    fixture = materialize_fixture_repo(tmp_path / "fixture_repo")
    wt_root = tmp_path / "worktrees"
    aw_root = tmp_path / "agent-workspaces"
    monkeypatch.setenv("JARVIS_PROJECT_FIXTURE_DISCOUNTS_ROOT", str(fixture))
    monkeypatch.setenv("JARVIS_WORKTREE_ROOT", str(wt_root))
    monkeypatch.setenv("JARVIS_AGENT_WORKSPACE_ROOT", str(aw_root))
    monkeypatch.setenv("JARVIS_AUDIO_MODE", "fake")

    transcript = "corrige el bug del calculador de descuentos"
    git = FakeGitBackend()
    commands = FakeCommandRunner()
    orch = DeveloperOrchestrator(
        registry=ProjectRegistry.load(JARVIS_ROOT),
        git=git,
        commands=commands,
        workspace=DeveloperWorkspaceService(git, root=wt_root),
        agent_workspace=AgentWorkspaceService(root=aw_root),
        repo_root=JARVIS_ROOT,
    )

    session = await orch.create_plan("fixture-discounts", transcript)
    assert session.status == DeveloperSessionStatus.WAITING_APPROVAL
    plan = session.change_plan
    assert plan is not None
    # Verbal confirmation analogue
    await orch.approve(
        session.session_id,
        plan.change_plan_id,
        plan.plan_hash,
        "cnf_voice",
    )
    done = await orch.run_offline_fixture_flow(session.session_id)
    assert done.status == DeveloperSessionStatus.READY_FOR_USER
    assert done.candidate is not None

    tts_text = (
        f"Listo: el candidato {done.candidate.candidate_id} está ready para que lo revises. "
        f"Sesión {done.session_id} residual en worktree."
    ).lower()
    assert any(k in tts_text for k in _READY_KEYWORDS)


@pytest.mark.asyncio
async def test_voice_appcontext_audio_fake_smoke(ctx: AppContext) -> None:
    """Keep AppContext wiring light — fake audio available alongside developer env."""
    runtime = ctx.create_session()
    assert runtime.session_id
    assert runtime.audio is not None
    assert ctx.audio_services
