from __future__ import annotations

from pathlib import Path
from typing import Any, Protocol, runtime_checkable


@runtime_checkable
class GitBackend(Protocol):
    def rev_parse(self, repo: Path, ref: str = "HEAD") -> str: ...

    def status_porcelain(self, repo: Path) -> str: ...

    def is_dirty(self, repo: Path) -> bool: ...

    def current_branch(self, repo: Path) -> str: ...

    def diff(
        self,
        repo: Path,
        *,
        cached: bool = False,
        check: bool = False,
        paths: list[str] | None = None,
    ) -> str: ...

    def ls_files(self, repo: Path) -> list[str]: ...

    def hash_object(self, repo: Path, path: Path) -> str: ...

    def worktree_add(
        self, repo: Path, path: Path, branch: str, *, base_commit: str
    ) -> None: ...

    def worktree_list(self, repo: Path) -> list[dict[str, str]]: ...

    def worktree_remove(self, repo: Path, path: Path, *, force: bool = False) -> None: ...


@runtime_checkable
class WorktreeBackend(Protocol):
    def create(
        self,
        *,
        project_id: str,
        session_id: str,
        repo_root: Path,
        base_commit: str,
        branch: str,
    ) -> Path: ...

    def remove(self, *, project_id: str, session_id: str, path: Path) -> None: ...

    def resolve_root(self) -> Path: ...


@runtime_checkable
class CommandRunner(Protocol):
    async def run(
        self,
        command_id: str,
        *,
        cwd: Path,
        env_extra: dict[str, str] | None = None,
    ) -> dict[str, Any]: ...
