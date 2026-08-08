"""Unit tests for Git backend deny-list."""

from __future__ import annotations

from pathlib import Path

import pytest

from jarvis_developer_contracts.errors import DeveloperError, DeveloperErrorCode
from jarvis_git.backend import DENIED_TOP_LEVEL, GitCommandBackend
from jarvis_git.fakes import FakeGitBackend


@pytest.mark.parametrize(
    "op",
    sorted(DENIED_TOP_LEVEL & {"commit", "push", "merge", "stash", "cherry-pick", "reset"}),
)
def test_denied_top_level_includes_mutators(op: str) -> None:
    assert op in DENIED_TOP_LEVEL


def test_fake_git_deny_raises() -> None:
    git = FakeGitBackend()
    with pytest.raises(DeveloperError) as ei:
        git.deny("commit")
    assert ei.value.code == DeveloperErrorCode.GIT_OPERATION_DENIED
    assert "commit" in git.denied_calls


def test_git_command_backend_denies_commit(tmp_path: Path) -> None:
    backend = GitCommandBackend()
    with pytest.raises(DeveloperError) as ei:
        backend._run(tmp_path, ["commit", "-m", "nope"])
    assert ei.value.code == DeveloperErrorCode.GIT_OPERATION_DENIED


@pytest.mark.parametrize("op", ["push", "merge", "stash", "cherry-pick", "pull", "fetch"])
def test_git_command_backend_denies_ops(tmp_path: Path, op: str) -> None:
    backend = GitCommandBackend()
    with pytest.raises(DeveloperError) as ei:
        backend._run(tmp_path, [op])
    assert ei.value.code == DeveloperErrorCode.GIT_OPERATION_DENIED
    assert op in ei.value.message
