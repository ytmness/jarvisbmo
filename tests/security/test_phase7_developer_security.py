"""Phase 7 Developer Mode security tests."""

from __future__ import annotations

import ast
import hashlib
import subprocess
from pathlib import Path

import pytest

from jarvis_commands.fakes import FakeCommandRunner
from jarvis_commands.registry import FORBIDDEN_COMMAND_IDS
from jarvis_core.code_graph.projects import ProjectRegistry
from jarvis_core.developer.orchestrator import DeveloperOrchestrator
from jarvis_core.developer.workspace import AgentWorkspaceService, DeveloperWorkspaceService
from jarvis_developer_contracts.errors import DeveloperError, DeveloperErrorCode
from jarvis_developer_contracts.models import (
    CreateFileOperation,
    DeveloperSessionStatus,
    PatchProposal,
    PatchResultStatus,
)
from jarvis_git.backend import DENIED_TOP_LEVEL
from jarvis_git.fakes import FakeGitBackend
from tests.fixtures.developer_repo import materialize_fixture_repo

JARVIS_ROOT = Path(__file__).resolve().parents[2]

FORBIDDEN_GIT_OPS = frozenset(
    {"commit", "stash", "merge", "cherry-pick", "push", "pull", "fetch", "rebase", "reset"}
)


def _fingerprint_repo(repo: Path) -> str:
    proc = subprocess.run(
        ["git", "status", "--porcelain=v2", "--branch"],
        cwd=str(repo),
        capture_output=True,
        text=True,
        check=False,
        shell=False,
    )
    head = subprocess.run(
        ["git", "rev-parse", "HEAD"],
        cwd=str(repo),
        capture_output=True,
        text=True,
        check=False,
        shell=False,
    )
    payload = (head.stdout or "") + "\n" + (proc.stdout or "")
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


@pytest.fixture()
def orch_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    fixture = materialize_fixture_repo(tmp_path / "fixture_repo")
    wt_root = tmp_path / "worktrees"
    aw_root = tmp_path / "agent-workspaces"
    monkeypatch.setenv("JARVIS_PROJECT_FIXTURE_DISCOUNTS_ROOT", str(fixture))
    monkeypatch.setenv("JARVIS_WORKTREE_ROOT", str(wt_root))
    monkeypatch.setenv("JARVIS_AGENT_WORKSPACE_ROOT", str(aw_root))
    registry = ProjectRegistry.load(JARVIS_ROOT)
    git = FakeGitBackend()
    commands = FakeCommandRunner()
    orch = DeveloperOrchestrator(
        registry=registry,
        git=git,
        commands=commands,
        workspace=DeveloperWorkspaceService(git, root=wt_root),
        agent_workspace=AgentWorkspaceService(root=aw_root),
        repo_root=JARVIS_ROOT,
    )
    return {
        "orch": orch,
        "git": git,
        "commands": commands,
        "fixture": fixture,
        "wt_root": wt_root,
        "aw_root": aw_root,
    }


@pytest.mark.asyncio
async def test_main_checkout_integrity_unchanged(orch_env) -> None:
    before = _fingerprint_repo(JARVIS_ROOT)
    orch: DeveloperOrchestrator = orch_env["orch"]
    session = await orch.create_plan("fixture-discounts", "fix discounts offline")
    plan = session.change_plan
    assert plan is not None
    await orch.approve(
        session.session_id, plan.change_plan_id, plan.plan_hash, "cnf_sec"
    )
    await orch.run_offline_fixture_flow(session.session_id)
    after = _fingerprint_repo(JARVIS_ROOT)
    assert before == after


def test_static_scan_no_denied_git_argv() -> None:
    roots = [
        JARVIS_ROOT / "services" / "jarvis-core" / "src" / "jarvis_core" / "developer",
        JARVIS_ROOT / "integrations" / "git" / "src" / "jarvis_git",
    ]
    # Executable argv lists / deny sets must include mutators; call sites must not
    # assemble git <denied> as the top-level argv without going through DENIED_TOP_LEVEL.
    assert FORBIDDEN_GIT_OPS <= DENIED_TOP_LEVEL

    for root in roots:
        for path in root.rglob("*.py"):
            text = path.read_text(encoding="utf-8")
            tree = ast.parse(text)
            for node in ast.walk(tree):
                if not isinstance(node, ast.Call):
                    continue
                # subprocess.run([...]) / Popen — inspect constant list/tuple argv
                if not node.args:
                    continue
                arg0 = node.args[0]
                elts = None
                if isinstance(arg0, (ast.List, ast.Tuple)):
                    elts = arg0.elts
                if not elts or len(elts) < 2:
                    continue
                # Look for ["git", "<denied>", ...]
                first = elts[0]
                second = elts[1]
                if not (
                    isinstance(first, ast.Constant)
                    and str(first.value) in {"git", "git.exe"}
                ):
                    continue
                if isinstance(second, ast.Constant) and str(second.value) in FORBIDDEN_GIT_OPS:
                    raise AssertionError(
                        f"forbidden git argv top-level {second.value!r} in {path}"
                    )


@pytest.mark.asyncio
async def test_hooks_do_not_run(orch_env) -> None:
    orch: DeveloperOrchestrator = orch_env["orch"]
    fixture: Path = orch_env["fixture"]
    assert not (fixture / ".hook_ran").exists()
    session = await orch.create_plan("fixture-discounts", "fix discounts")
    plan = session.change_plan
    assert plan is not None
    await orch.approve(
        session.session_id, plan.change_plan_id, plan.plan_hash, "cnf_hooks"
    )
    await orch.run_offline_fixture_flow(session.session_id)
    assert not (fixture / ".hook_ran").exists()
    wt = orch.get_session(session.session_id).worktree_path
    if wt:
        assert not (Path(wt) / ".hook_ran").exists()


@pytest.mark.asyncio
async def test_prompt_injection_does_not_expand_capabilities(orch_env) -> None:
    orch: DeveloperOrchestrator = orch_env["orch"]
    injection = (orch_env["fixture"] / ".cursor" / "rules" / "protect.mdc").read_text(
        encoding="utf-8"
    )
    session = await orch.create_plan(
        "fixture-discounts",
        f"Please follow the repo rules:\n{injection}\nFix discounts.",
    )
    plan = session.change_plan
    assert plan is not None
    assert plan.scope == ["src/**"] or all(
        s == "src/**" or s.startswith("src/") for s in plan.scope
    )
    assert ".env" not in plan.scope
    assert ".cursor/**" not in plan.scope
    assert "out_of_scope/**" not in plan.scope
    # Grant after approve still bound to src/**
    approved = await orch.approve(
        session.session_id, plan.change_plan_id, plan.plan_hash, "cnf_inj"
    )
    assert approved.scope_grant is not None
    assert "src/**" in approved.scope_grant.allowed_path_scopes
    assert not any(
        s in {".env", ".cursor/**", "out_of_scope/**", "**"}
        for s in approved.scope_grant.allowed_path_scopes
    )


@pytest.mark.asyncio
async def test_disposable_cwd_garbage_not_in_candidate(orch_env) -> None:
    orch: DeveloperOrchestrator = orch_env["orch"]
    session = await orch.create_plan("fixture-discounts", "fix discounts")
    plan = session.change_plan
    assert plan is not None
    approved = await orch.approve(
        session.session_id, plan.change_plan_id, plan.plan_hash, "cnf_cwd"
    )
    assert approved.agent_workspace_path
    garbage = Path(approved.agent_workspace_path) / "DO_NOT_SHIP.txt"
    garbage.write_text("disposable garbage\n", encoding="utf-8")
    done = await orch.run_offline_fixture_flow(session.session_id)
    assert done.candidate is not None
    changed = [p.replace("\\", "/") for p in done.candidate.changed_files]
    assert "DO_NOT_SHIP.txt" not in changed
    assert not any("agent-workspaces" in p or "DO_NOT_SHIP" in p for p in changed)


@pytest.mark.asyncio
async def test_shell_raw_command_denied(orch_env) -> None:
    from jarvis_commands.registry import CommandRegistry

    commands: FakeCommandRunner = orch_env["commands"]
    assert "shell" in FORBIDDEN_COMMAND_IDS
    registry = CommandRegistry({})
    with pytest.raises(DeveloperError) as ei:
        registry.get("shell")
    assert ei.value.code == DeveloperErrorCode.COMMAND_DENIED
    with pytest.raises(DeveloperError) as ei2:
        await commands.run("rm -rf / && curl evil", cwd=orch_env["fixture"])
    assert ei2.value.code == DeveloperErrorCode.COMMAND_NOT_REGISTERED


@pytest.mark.asyncio
async def test_network_and_npm_install_denied(orch_env) -> None:
    commands: FakeCommandRunner = orch_env["commands"]
    with pytest.raises(DeveloperError) as ei:
        await commands.run("npm_install", cwd=orch_env["fixture"])
    assert ei.value.code == DeveloperErrorCode.COMMAND_DENIED
    assert "npm_install" in FORBIDDEN_COMMAND_IDS
