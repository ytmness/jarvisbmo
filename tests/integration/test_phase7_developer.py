"""Phase 7 Developer Mode integration tests (offline / FakeGit by default)."""

from __future__ import annotations

from pathlib import Path

import pytest

from jarvis_commands.fakes import FakeCommandRunner
from jarvis_core.code_graph.projects import ProjectRegistry
from jarvis_core.developer.orchestrator import DeveloperOrchestrator
from jarvis_core.developer.patching import sha256_bytes
from jarvis_core.developer.workspace import AgentWorkspaceService, DeveloperWorkspaceService
from jarvis_developer_contracts.errors import DeveloperError, DeveloperErrorCode
from jarvis_developer_contracts.models import (
    CreateFileOperation,
    DeveloperSessionStatus,
    ModifyFileOperation,
    PatchProposal,
    PatchResultStatus,
    can_transition,
)
from jarvis_git.fakes import FakeGitBackend
from tests.fixtures.developer_repo import materialize_fixture_repo

JARVIS_ROOT = Path(__file__).resolve().parents[2]


def _seed_worktree_from_fixture(worktree: Path, fixture: Path) -> None:
    """Copy source files into a FakeGit worktree so modify_file ops can run."""
    import shutil

    for rel in ("src", "tests", "README.md", "pyproject.toml"):
        src = fixture / rel
        dst = worktree / rel
        if src.is_dir():
            if dst.exists():
                shutil.rmtree(dst)
            shutil.copytree(src, dst)
        elif src.is_file():
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dst)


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
    workspace = DeveloperWorkspaceService(git, root=wt_root)
    agent_workspace = AgentWorkspaceService(root=aw_root)
    orch = DeveloperOrchestrator(
        registry=registry,
        git=git,
        commands=commands,
        workspace=workspace,
        agent_workspace=agent_workspace,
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


def test_can_transition_core_paths() -> None:
    assert can_transition(
        DeveloperSessionStatus.CREATED, DeveloperSessionStatus.ANALYZING
    )
    assert can_transition(
        DeveloperSessionStatus.PLANNED, DeveloperSessionStatus.WAITING_APPROVAL
    )
    assert can_transition(
        DeveloperSessionStatus.WAITING_APPROVAL,
        DeveloperSessionStatus.PREPARING_WORKTREE,
    )
    assert not can_transition(
        DeveloperSessionStatus.CREATED, DeveloperSessionStatus.READY_FOR_USER
    )
    assert not can_transition(
        DeveloperSessionStatus.CLOSED, DeveloperSessionStatus.IMPLEMENTING
    )


@pytest.mark.asyncio
async def test_create_plan_waiting_approval(orch_env) -> None:
    orch: DeveloperOrchestrator = orch_env["orch"]
    session = await orch.create_plan(
        "fixture-discounts", "corrige el bug del calculador de descuentos"
    )
    assert session.status == DeveloperSessionStatus.WAITING_APPROVAL
    assert session.change_plan is not None
    assert session.change_plan.plan_hash
    assert "src/**" in session.change_plan.scope


@pytest.mark.asyncio
async def test_approve_binds_grant_and_worktree(orch_env) -> None:
    orch: DeveloperOrchestrator = orch_env["orch"]
    session = await orch.create_plan("fixture-discounts", "fix discounts")
    plan = session.change_plan
    assert plan is not None
    approved = await orch.approve(
        session.session_id,
        plan.change_plan_id,
        plan.plan_hash,
        "cnf_test",
    )
    assert approved.scope_grant is not None
    assert approved.scope_grant.plan_hash == plan.plan_hash
    assert approved.scope_grant.base_commit == plan.base_commit
    assert approved.worktree_path
    wt = Path(approved.worktree_path).resolve()
    assert wt.exists()
    assert str(wt).startswith(str(orch_env["wt_root"].resolve()))
    assert approved.status == DeveloperSessionStatus.PREPARING_WORKTREE


@pytest.mark.asyncio
async def test_approve_wrong_plan_hash_fails(orch_env) -> None:
    orch: DeveloperOrchestrator = orch_env["orch"]
    session = await orch.create_plan("fixture-discounts", "fix discounts")
    plan = session.change_plan
    assert plan is not None
    with pytest.raises(DeveloperError) as ei:
        await orch.approve(
            session.session_id,
            plan.change_plan_id,
            "0" * 64,
            "cnf_bad",
        )
    assert ei.value.code == DeveloperErrorCode.GRANT_INVALID


async def _approved_session(orch: DeveloperOrchestrator, fixture: Path, seed: bool = True):
    session = await orch.create_plan("fixture-discounts", "fix discounts")
    plan = session.change_plan
    assert plan is not None
    approved = await orch.approve(
        session.session_id,
        plan.change_plan_id,
        plan.plan_hash,
        "cnf_ok",
    )
    if seed and approved.worktree_path:
        _seed_worktree_from_fixture(Path(approved.worktree_path), fixture)
    return approved


@pytest.mark.asyncio
async def test_submit_patch_out_of_scope(orch_env) -> None:
    orch: DeveloperOrchestrator = orch_env["orch"]
    session = await _approved_session(orch, orch_env["fixture"])
    # Outside grant scope (src/**) but not a hard-forbidden / forbidden_paths entry.
    proposal = PatchProposal(
        developer_session_id=session.session_id,
        change_plan_id=session.change_plan_id or "",
        base_commit=session.scope_grant.base_commit if session.scope_grant else "",
        operations=[
            CreateFileOperation(
                relative_path="docs/out_of_grant.py",
                content="x = 1\n",
            )
        ],
    )
    result = await orch.submit_patch(session.session_id, proposal)
    assert result["status"] == PatchResultStatus.SCOPE_EXPANSION_REQUIRED.value
    session = orch.get_session(session.session_id)
    assert session.status == DeveloperSessionStatus.SCOPE_VIOLATION


@pytest.mark.asyncio
async def test_absolute_and_traversal_denied(orch_env) -> None:
    orch: DeveloperOrchestrator = orch_env["orch"]
    session = await _approved_session(orch, orch_env["fixture"])
    for bad in ("/tmp/x.py", r"C:/Windows/x.py", "../outside.py", "src/../../.env"):
        proposal = PatchProposal(
            developer_session_id=session.session_id,
            change_plan_id=session.change_plan_id or "",
            base_commit=session.scope_grant.base_commit if session.scope_grant else "",
            operations=[CreateFileOperation(relative_path=bad, content="x\n")],
        )
        result = await orch.submit_patch(session.session_id, proposal)
        assert result["status"] == PatchResultStatus.REJECTED.value
        assert result.get("error_code") == DeveloperErrorCode.PATH_ESCAPE.value


@pytest.mark.asyncio
async def test_env_and_cursor_denied(orch_env) -> None:
    orch: DeveloperOrchestrator = orch_env["orch"]
    session = await _approved_session(orch, orch_env["fixture"])
    for rel in (".env", ".cursor/rules/hack.mdc"):
        proposal = PatchProposal(
            developer_session_id=session.session_id,
            change_plan_id=session.change_plan_id or "",
            base_commit=session.scope_grant.base_commit if session.scope_grant else "",
            operations=[CreateFileOperation(relative_path=rel, content="bad\n")],
        )
        result = await orch.submit_patch(session.session_id, proposal)
        assert result["status"] == PatchResultStatus.REJECTED.value


@pytest.mark.asyncio
async def test_patch_source_changed(orch_env) -> None:
    orch: DeveloperOrchestrator = orch_env["orch"]
    session = await _approved_session(orch, orch_env["fixture"])
    rel = "src/discounts.py"
    target = Path(session.worktree_path) / rel
    old = target.read_text(encoding="utf-8")
    proposal = PatchProposal(
        developer_session_id=session.session_id,
        change_plan_id=session.change_plan_id or "",
        base_commit=session.scope_grant.base_commit if session.scope_grant else "",
        operations=[
            ModifyFileOperation(
                relative_path=rel,
                expected_source_hash="deadbeef" * 8,
                patch=(
                    f"--- a/{rel}\n+++ b/{rel}\n@@ -1,{len(old.splitlines())} "
                    f"+1,{len(old.splitlines())} @@\n"
                    + "".join("-" + ln + "\n" for ln in old.splitlines())
                    + "".join("+" + ln + "\n" for ln in old.splitlines())
                ),
            )
        ],
    )
    result = await orch.submit_patch(session.session_id, proposal)
    assert result["status"] == PatchResultStatus.SOURCE_CHANGED.value
    assert result.get("error_code") == DeveloperErrorCode.PATCH_SOURCE_CHANGED.value


@pytest.mark.asyncio
async def test_partial_failure_atomicity(
    orch_env, monkeypatch: pytest.MonkeyPatch
) -> None:
    import jarvis_core.developer.patching as patching_mod

    orch: DeveloperOrchestrator = orch_env["orch"]
    session = await _approved_session(orch, orch_env["fixture"])
    wt = Path(session.worktree_path)
    bad_rel = "src/discounts.py"
    bad_bytes = (wt / bad_rel).read_bytes()
    bad_old = bad_bytes.decode("utf-8")
    real_apply = patching_mod.apply_unified_diff
    calls = {"n": 0}

    def flaky(original: str, patch: str) -> str:
        calls["n"] += 1
        # First call is validation; fail on apply-phase call after create_file wrote.
        if calls["n"] >= 2:
            raise DeveloperError(DeveloperErrorCode.PATCH_APPLY_FAILED, "injected")
        return real_apply(original, patch)

    monkeypatch.setattr(patching_mod, "apply_unified_diff", flaky)
    proposal = PatchProposal(
        developer_session_id=session.session_id,
        change_plan_id=session.change_plan_id or "",
        base_commit=session.scope_grant.base_commit if session.scope_grant else "",
        operations=[
            CreateFileOperation(
                relative_path="src/new_helper.py",
                content="HELPER = 1\n",
            ),
            ModifyFileOperation(
                relative_path=bad_rel,
                expected_source_hash=sha256_bytes(bad_bytes),
                patch=(
                    f"--- a/{bad_rel}\n+++ b/{bad_rel}\n"
                    f"@@ -1,{len(bad_old.splitlines())} +1,{len(bad_old.splitlines())} @@\n"
                    + "".join("-" + ln + "\n" for ln in bad_old.splitlines())
                    + "".join("+" + ln + "\n" for ln in bad_old.splitlines())
                ),
            ),
        ],
    )
    result = await orch.submit_patch(session.session_id, proposal)
    assert result["status"] == PatchResultStatus.REJECTED.value
    assert result.get("details", {}).get("restored") is True
    assert not (wt / "src/new_helper.py").exists()
    assert (wt / bad_rel).read_bytes() == bad_bytes


@pytest.mark.asyncio
async def test_duplicate_proposal_id_idempotent(orch_env) -> None:
    orch: DeveloperOrchestrator = orch_env["orch"]
    session = await _approved_session(orch, orch_env["fixture"], seed=False)
    proposal = PatchProposal(
        developer_session_id=session.session_id,
        change_plan_id=session.change_plan_id or "",
        base_commit=session.scope_grant.base_commit if session.scope_grant else "",
        operations=[
            CreateFileOperation(
                relative_path="src/discounts.py",
                content="def apply_discount(price, percent):\n    return price * (1 - percent / 100)\n",
            )
        ],
    )
    first = await orch.submit_patch(session.session_id, proposal)
    assert first["status"] == PatchResultStatus.ACCEPTED.value
    second = await orch.submit_patch(session.session_id, proposal)
    assert second["status"] == PatchResultStatus.ACCEPTED.value
    assert second.get("idempotent") is True


@pytest.mark.asyncio
async def test_run_offline_fixture_flow_ready(orch_env) -> None:
    orch: DeveloperOrchestrator = orch_env["orch"]
    git: FakeGitBackend = orch_env["git"]
    session = await _approved_session(orch, orch_env["fixture"], seed=False)
    done = await orch.run_offline_fixture_flow(session.session_id)
    assert done.status == DeveloperSessionStatus.READY_FOR_USER
    assert done.candidate is not None
    assert done.candidate.ready_status == DeveloperSessionStatus.READY_FOR_USER
    assert not any("commit" in c for c in git.calls)
    assert "commit" not in git.denied_calls
    assert (Path(done.worktree_path) / "src" / "discounts.py").is_file()


@pytest.mark.asyncio
async def test_cancel_session(orch_env) -> None:
    orch: DeveloperOrchestrator = orch_env["orch"]
    session = await orch.create_plan("fixture-discounts", "cancel me")
    cancelled = await orch.cancel(session.session_id)
    assert cancelled.status == DeveloperSessionStatus.CANCELLED


@pytest.mark.asyncio
async def test_command_runner_rejects_compound(orch_env) -> None:
    commands: FakeCommandRunner = orch_env["commands"]
    with pytest.raises(DeveloperError) as ei:
        await commands.run("test && curl", cwd=orch_env["fixture"])
    assert ei.value.code == DeveloperErrorCode.COMMAND_NOT_REGISTERED


@pytest.mark.asyncio
async def test_secret_scan_blocks(orch_env) -> None:
    orch: DeveloperOrchestrator = orch_env["orch"]
    session = await _approved_session(orch, orch_env["fixture"], seed=False)
    proposal = PatchProposal(
        developer_session_id=session.session_id,
        change_plan_id=session.change_plan_id or "",
        base_commit=session.scope_grant.base_commit if session.scope_grant else "",
        operations=[
            CreateFileOperation(
                relative_path="src/leaked.py",
                content='KEY = "sk-abcdefghijklmnopqrstuvwxyz0123456789"\n',
            )
        ],
    )
    result = await orch.submit_patch(session.session_id, proposal)
    assert result["status"] == PatchResultStatus.REJECTED.value
    assert (
        result.get("error_code")
        == DeveloperErrorCode.SECRET_DETECTED_IN_CHANGESET.value
    )
    session = orch.get_session(session.session_id)
    assert session.status == DeveloperSessionStatus.SECRET_BLOCKED


@pytest.mark.asyncio
async def test_fail_once_then_fix_iteration(orch_env) -> None:
    orch: DeveloperOrchestrator = orch_env["orch"]
    commands: FakeCommandRunner = orch_env["commands"]
    session = await _approved_session(orch, orch_env["fixture"], seed=False)
    # Move to VALIDATING-ish path: implement create then validate, then run_tests
    await orch.implement(session.session_id)
    session = orch.get_session(session.session_id)
    if session.status == DeveloperSessionStatus.IMPLEMENTING:
        orch.transition(session, DeveloperSessionStatus.VALIDATING)
    commands.fail_once.add("test")
    failed = await orch.run_tests(session.session_id)
    assert failed.status == DeveloperSessionStatus.IMPLEMENTING
    assert failed.usage.fix_iterations >= 0
    # Fix-iteration path: validating → testing again should pass
    orch.transition(failed, DeveloperSessionStatus.VALIDATING)
    ok = await orch.run_tests(failed.session_id)
    assert any(r.passed and r.command_id == "test" for r in ok.validation_results[-3:])


@pytest.mark.asyncio
async def test_review_exists_and_is_separate(orch_env) -> None:
    orch: DeveloperOrchestrator = orch_env["orch"]
    session = await _approved_session(orch, orch_env["fixture"], seed=False)
    done = await orch.run_offline_fixture_flow(session.session_id)
    assert done.review is not None
    assert done.review.summary
    assert done.candidate is not None
    assert done.candidate.review_result is not None
    assert done.candidate.candidate_id != done.review.review_id
    assert done.candidate_change_set_id != done.review.review_id
    assert done.candidate.review_result.review_id == done.review.review_id
