"""Developer worktree and disposable agent workspace helpers."""

from __future__ import annotations

import os
import re
import shutil
from pathlib import Path

from jarvis_developer_contracts.errors import DeveloperError, DeveloperErrorCode
from jarvis_developer_contracts.ports import GitBackend


def _localappdata() -> Path:
    raw = os.environ.get("LOCALAPPDATA") or os.environ.get("HOME") or "."
    return Path(raw)


def session_short_id(session_id: str) -> str:
    """First 8 alphanumeric chars of session_id without the id prefix."""
    body = session_id.split("_", 1)[1] if "_" in session_id else session_id
    alnum = "".join(ch for ch in body if ch.isalnum())
    return (alnum[:8] or "session").lower()


class DeveloperWorkspaceService:
    """Resolves and creates Git worktrees outside the source repo."""

    def __init__(self, git: GitBackend, root: Path | None = None) -> None:
        if root is not None:
            self.root = Path(root)
        else:
            env = os.environ.get("JARVIS_WORKTREE_ROOT")
            if env:
                self.root = Path(env)
            else:
                self.root = _localappdata() / "ArchStack" / "Jarvis" / "worktrees"
        self.git = git

    def resolve_root(self) -> Path:
        return self.root.resolve()

    def resolve_worktree_path(self, project_id: str, session_id: str) -> Path:
        return (self.root / project_id / session_id).resolve()

    def ensure_outside_repo(self, worktree: Path, repo_root: Path) -> None:
        wt = worktree.resolve()
        repo = repo_root.resolve()
        try:
            wt.relative_to(repo)
        except ValueError:
            return
        raise DeveloperError(
            DeveloperErrorCode.PATH_ESCAPE,
            f"worktree path must not be inside repo_root: {wt}",
        )

    def prepare(self, session_id: str, project_id: str, repo_root: Path) -> dict:
        repo = Path(repo_root).resolve()
        base_commit = self.git.rev_parse(repo, "HEAD")
        source_dirty = bool(self.git.is_dirty(repo))
        short = session_short_id(session_id)
        branch = f"jarvis/{project_id}/{short}"
        worktree_path = self.resolve_worktree_path(project_id, session_id)
        self.ensure_outside_repo(worktree_path, repo)
        return {
            "base_commit": base_commit,
            "source_dirty": source_dirty,
            "branch": branch,
            "worktree_path": str(worktree_path),
            "session_short": short,
        }

    def create_worktree(
        self,
        session_id: str,
        project_id: str,
        repo_root: Path,
        *,
        base_commit: str | None = None,
        branch: str | None = None,
    ) -> Path:
        prep = self.prepare(session_id, project_id, repo_root)
        path = Path(prep["worktree_path"])
        commit = base_commit or str(prep["base_commit"])
        br = branch or str(prep["branch"])
        self.ensure_outside_repo(path, Path(repo_root))
        if path.exists():
            raise DeveloperError(
                DeveloperErrorCode.INTERNAL_ERROR,
                f"worktree path already exists: {path}",
            )
        self.git.worktree_add(Path(repo_root).resolve(), path, br, base_commit=commit)
        return path

    def remove_worktree(
        self,
        repo_root: Path,
        path: Path,
        *,
        force: bool = False,
    ) -> None:
        target = Path(path)
        if not target.exists():
            return
        self.git.worktree_remove(Path(repo_root).resolve(), target, force=force)
        if target.exists():
            shutil.rmtree(target, ignore_errors=True)


class AgentWorkspaceService:
    """Disposable empty workspace for Cursor Developer Mode runs."""

    def __init__(self, root: Path | None = None) -> None:
        if root is not None:
            self.root = Path(root)
        else:
            env = os.environ.get("JARVIS_AGENT_WORKSPACE_ROOT")
            if env:
                self.root = Path(env)
            else:
                self.root = _localappdata() / "ArchStack" / "Jarvis" / "agent-workspaces"

    def resolve_path(self, session_id: str) -> Path:
        # When JARVIS_AGENT_WORKSPACE_ROOT points at a specific leaf, append session.
        base = self.root
        if re.search(r"[\\/]<session_id>$", str(base).replace("\\", "/")):
            base = Path(str(base).replace("<session_id>", session_id))
            return base.resolve()
        return (base / session_id).resolve()

    def create(self, session_id: str) -> Path:
        path = self.resolve_path(session_id)
        path.mkdir(parents=True, exist_ok=True)
        # Ensure empty (Cursor may not seed files).
        for child in path.iterdir():
            if child.is_dir():
                shutil.rmtree(child, ignore_errors=True)
            else:
                try:
                    child.unlink()
                except OSError:
                    pass
        return path

    def cleanup(self, session_id: str) -> None:
        path = self.resolve_path(session_id)
        if path.exists():
            shutil.rmtree(path, ignore_errors=True)
