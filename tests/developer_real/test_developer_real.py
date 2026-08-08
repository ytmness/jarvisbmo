"""Opt-in real Git worktree tests for Developer Mode."""

from __future__ import annotations

from pathlib import Path

import pytest

from jarvis_commands.fakes import FakeCommandRunner
from jarvis_core.code_graph.projects import ProjectRegistry
from jarvis_core.developer.orchestrator import DeveloperOrchestrator
from jarvis_core.developer.workspace import AgentWorkspaceService, DeveloperWorkspaceService
from jarvis_developer_contracts.models import DeveloperSessionStatus
from jarvis_git.backend import GitCommandBackend
from tests.fixtures.developer_repo import materialize_fixture_repo

pytestmark = pytest.mark.developer_real

JARVIS_ROOT = Path(__file__).resolve().parents[2]


def _git_head(repo: Path) -> str:
    import subprocess

    proc = subprocess.run(
        ["git", "rev-parse", "HEAD"],
        cwd=str(repo),
        capture_output=True,
        text=True,
        check=True,
        shell=False,
    )
    return proc.stdout.strip()


@pytest.mark.asyncio
async def test_developer_real_offline_flow(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    fixture = materialize_fixture_repo(tmp_path / "fixture_repo")
    head_before = _git_head(fixture)
    wt_root = tmp_path / "worktrees"
    aw_root = tmp_path / "agent-workspaces"
    monkeypatch.setenv("JARVIS_PROJECT_FIXTURE_DISCOUNTS_ROOT", str(fixture))
    monkeypatch.setenv("JARVIS_WORKTREE_ROOT", str(wt_root))
    monkeypatch.setenv("JARVIS_AGENT_WORKSPACE_ROOT", str(aw_root))

    git = GitCommandBackend()
    commands = FakeCommandRunner()
    orch = DeveloperOrchestrator(
        registry=ProjectRegistry.load(JARVIS_ROOT),
        git=git,
        commands=commands,
        workspace=DeveloperWorkspaceService(git, root=wt_root),
        agent_workspace=AgentWorkspaceService(root=aw_root),
        repo_root=JARVIS_ROOT,
    )

    session = await orch.create_plan(
        "fixture-discounts", "corrige el bug del calculador de descuentos"
    )
    plan = session.change_plan
    assert plan is not None
    approved = await orch.approve(
        session.session_id, plan.change_plan_id, plan.plan_hash, "cnf_real"
    )
    assert approved.worktree_path
    wt = Path(approved.worktree_path).resolve()
    assert wt.exists()
    assert fixture.resolve() not in wt.parents and wt != fixture.resolve()
    try:
        wt.relative_to(fixture.resolve())
        raise AssertionError("worktree must be outside fixture repo")
    except ValueError:
        pass

    done = await orch.run_offline_fixture_flow(session.session_id)
    assert done.status == DeveloperSessionStatus.READY_FOR_USER
    assert done.candidate is not None
    assert _git_head(fixture) == head_before
    assert not (fixture / ".hook_ran").exists()
    # Source main unchanged; fix lives in worktree only
    src_main = (fixture / "src" / "discounts.py").read_text(encoding="utf-8")
    assert "price - percent" in src_main
    wt_fix = (wt / "src" / "discounts.py").read_text(encoding="utf-8")
    assert "percent / 100" in wt_fix or "percent/100" in wt_fix.replace(" ", "")
