"""Retention-aware cleanup for developer sessions and worktrees."""

from __future__ import annotations

from datetime import timedelta
from pathlib import Path
from typing import Any

from jarvis_developer_contracts.errors import DeveloperError, DeveloperErrorCode
from jarvis_developer_contracts.models import (
    DeveloperSession,
    DeveloperSessionStatus,
    utc_now,
)
from jarvis_core.developer.workspace import AgentWorkspaceService, DeveloperWorkspaceService


class DeveloperSessionCleanup:
    """Cleanup policy: candidates manual; CLOSED 24h; FAILED 72h."""

    CLOSED_TTL = timedelta(hours=24)
    FAILED_TTL = timedelta(hours=72)

    def __init__(
        self,
        workspace: DeveloperWorkspaceService,
        agent_workspace: AgentWorkspaceService,
        *,
        git: Any | None = None,
        repo_root_resolver: Any | None = None,
    ) -> None:
        self.workspace = workspace
        self.agent_workspace = agent_workspace
        self.git = git
        self.repo_root_resolver = repo_root_resolver

    def startup_scan(self, sessions: list[DeveloperSession]) -> list[dict[str, Any]]:
        """Non-destructive inventory on startup. Never deletes."""
        report: list[dict[str, Any]] = []
        for session in sessions:
            report.append(
                {
                    "session_id": session.session_id,
                    "status": session.status.value,
                    "worktree_path": session.worktree_path,
                    "has_candidate": session.candidate is not None,
                    "eligible": False,
                    "reason": "startup_non_destructive",
                }
            )
        return report

    def _has_unpreserved_changes(self, session: DeveloperSession) -> bool:
        if not session.worktree_path:
            return False
        path = Path(session.worktree_path)
        if not path.exists() or self.git is None:
            return False
        try:
            dirty = bool(self.git.is_dirty(path))
        except Exception:
            dirty = False
        if dirty and session.candidate is None and session.candidate_change_set_id is None:
            return True
        return False

    def is_eligible(self, session: DeveloperSession, *, force: bool = False) -> tuple[bool, str]:
        if force:
            return True, "force"
        now = utc_now()
        status = session.status

        if status == DeveloperSessionStatus.READY_FOR_USER or session.candidate is not None:
            return False, "manual_retention_candidate"

        if status == DeveloperSessionStatus.CLOSED:
            closed_at = session.expires_at  # fallback anchor
            # Prefer created_at + infer; CLOSED sessions use expires_at as upper bound.
            age_anchor = session.created_at
            if now - age_anchor < self.CLOSED_TTL and (now < session.expires_at):
                # Allow cleanup if explicitly older than 24h from created_at for CLOSED
                pass
            if now - age_anchor < self.CLOSED_TTL:
                return False, "closed_retention_24h"
            if self._has_unpreserved_changes(session):
                return False, DeveloperErrorCode.WORKTREE_HAS_UNPRESERVED_CHANGES.value
            return True, "closed_expired"

        if status == DeveloperSessionStatus.FAILED:
            if now - session.created_at < self.FAILED_TTL:
                return False, "failed_retention_72h"
            if self._has_unpreserved_changes(session):
                return False, DeveloperErrorCode.WORKTREE_HAS_UNPRESERVED_CHANGES.value
            return True, "failed_expired"

        # CANCELLED / REJECTED follow closed-like short retention
        if status in {
            DeveloperSessionStatus.CANCELLED,
            DeveloperSessionStatus.REJECTED,
        }:
            if now - session.created_at < self.CLOSED_TTL:
                return False, "terminal_retention_24h"
            if self._has_unpreserved_changes(session):
                return False, DeveloperErrorCode.WORKTREE_HAS_UNPRESERVED_CHANGES.value
            return True, "terminal_expired"

        return False, "active_session"

    def cleanup_session(
        self,
        session: DeveloperSession,
        *,
        force: bool = False,
        repo_root: Path | None = None,
    ) -> dict[str, Any]:
        ok, reason = self.is_eligible(session, force=force)
        if not ok:
            if reason == DeveloperErrorCode.WORKTREE_HAS_UNPRESERVED_CHANGES.value:
                raise DeveloperError(
                    DeveloperErrorCode.WORKTREE_HAS_UNPRESERVED_CHANGES,
                    "worktree has uncommitted changes without candidate metadata",
                )
            return {
                "session_id": session.session_id,
                "cleaned": False,
                "reason": reason,
            }

        if self._has_unpreserved_changes(session) and not force:
            raise DeveloperError(
                DeveloperErrorCode.WORKTREE_HAS_UNPRESERVED_CHANGES,
                "worktree has uncommitted changes without candidate metadata",
            )

        removed_worktree = False
        if session.worktree_path and repo_root is not None:
            try:
                self.workspace.remove_worktree(
                    repo_root, Path(session.worktree_path), force=force
                )
                removed_worktree = True
            except Exception as exc:
                return {
                    "session_id": session.session_id,
                    "cleaned": False,
                    "reason": str(exc),
                }

        self.agent_workspace.cleanup(session.session_id)
        return {
            "session_id": session.session_id,
            "cleaned": True,
            "reason": reason,
            "removed_worktree": removed_worktree,
        }
