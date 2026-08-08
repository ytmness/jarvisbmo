"""Developer Mode orchestrator — owns session SM, grants, and offline fixture flow."""

from __future__ import annotations

import hashlib
import json
from datetime import timedelta
from pathlib import Path
from typing import Any, Awaitable, Callable

from jarvis_contracts.hashing import canonicalize
from jarvis_contracts.ids import new_id
from jarvis_developer_contracts.errors import DeveloperError, DeveloperErrorCode
from jarvis_developer_contracts.models import (
    CandidateChangeSet,
    ChangePlan,
    CodeReviewFinding,
    CodeReviewResult,
    CreateFileOperation,
    DeveloperProjectManifest,
    DeveloperSession,
    DeveloperSessionStatus,
    DevelopmentScopeGrant,
    ModifyFileOperation,
    PatchProposal,
    PatchResultStatus,
    ReviewSeverity,
    ValidationResult,
    can_transition,
    utc_now,
)
from jarvis_developer_contracts.ports import CommandRunner, GitBackend

from jarvis_core.code_graph.projects import ProjectConfig, ProjectRegistry
from jarvis_core.developer.cleanup import DeveloperSessionCleanup
from jarvis_core.developer.graph_delta import GraphDeltaService
from jarvis_core.developer.patching import (
    PatchApplier,
    normalize_relative_path,
    sha256_text,
)
from jarvis_core.developer.validation import ValidationPipeline
from jarvis_core.developer.workspace import AgentWorkspaceService, DeveloperWorkspaceService

EmitFn = Callable[[str, dict[str, Any]], Awaitable[None]]


def _plan_hash(plan: ChangePlan) -> str:
    payload = plan.model_dump(mode="json", exclude={"plan_hash", "created_at", "change_plan_id"})
    canonical = json.dumps(canonicalize(payload), separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _fixture_discount_fix_content() -> str:
    return (
        '"""Discount calculator."""\n\n'
        "def apply_discount(price: float, percent: float) -> float:\n"
        '    """Return price after percentage discount."""\n'
        "    if percent < 0 or percent > 100:\n"
        "        raise ValueError('percent out of range')\n"
        "    return price * (1.0 - (percent / 100.0))\n"
    )


def _unified_replace_file_patch(path: str, old: str, new: str) -> str:
    old_lines = old.splitlines()
    new_lines = new.splitlines()
    body = [f"--- a/{path}", f"+++ b/{path}", f"@@ -1,{len(old_lines)} +1,{len(new_lines)} @@"]
    for line in old_lines:
        body.append("-" + line)
    for line in new_lines:
        body.append("+" + line)
    return "\n".join(body) + "\n"


class DeveloperOrchestrator:
    def __init__(
        self,
        *,
        registry: ProjectRegistry,
        git: GitBackend,
        commands: CommandRunner,
        workspace: DeveloperWorkspaceService | None = None,
        agent_workspace: AgentWorkspaceService | None = None,
        code_graph: Any | None = None,
        emit: EmitFn | None = None,
        ai_adapter: Any | None = None,
        graph_delta: GraphDeltaService | None = None,
        repo_root: Path | None = None,
    ) -> None:
        self.registry = registry
        self.git = git
        self.commands = commands
        self.workspace = workspace or DeveloperWorkspaceService(git)
        self.agent_workspace = agent_workspace or AgentWorkspaceService()
        self.code_graph = code_graph
        self._emit = emit
        self.ai_adapter = ai_adapter
        self.repo_root = Path(repo_root) if repo_root else Path(".")
        self.graph_delta = graph_delta or GraphDeltaService(repo_root=self.repo_root)
        self.patch_applier = PatchApplier(self.workspace, git)
        self.validation = ValidationPipeline(commands)
        self.cleanup = DeveloperSessionCleanup(
            self.workspace, self.agent_workspace, git=git
        )
        self._sessions: dict[str, DeveloperSession] = {}
        self._pending_patches: dict[str, PatchProposal] = {}

    async def emit(self, event_type: str, payload: dict[str, Any]) -> None:
        if self._emit is None:
            return
        await self._emit(event_type, payload)

    def _project(self, project_id: str) -> ProjectConfig:
        # Prefer public list; fall back to internal map for disabled graph projects.
        for item in self.registry.list():
            if item.project_id == project_id:
                return item
        project = getattr(self.registry, "_projects", {}).get(project_id)
        if project is None or not project.enabled:
            raise DeveloperError(DeveloperErrorCode.PROJECT_NOT_REGISTERED, project_id)
        return project

    def _manifest(self, project: ProjectConfig) -> DeveloperProjectManifest:
        if project.developer is None:
            raise DeveloperError(
                DeveloperErrorCode.DEVELOPMENT_DISABLED,
                f"no developer manifest for {project.project_id}",
            )
        if not project.developer.development_enabled:
            raise DeveloperError(
                DeveloperErrorCode.DEVELOPMENT_DISABLED,
                project.project_id,
            )
        return project.developer

    def list_projects(self) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        for project in self.registry.list():
            man = project.developer
            if man is None or not man.development_enabled:
                continue
            out.append(
                {
                    "project_id": project.project_id,
                    "display_name": project.display_name,
                    "development_enabled": man.development_enabled,
                    "write_enabled": man.write_enabled,
                    "worktree_enabled": man.worktree_enabled,
                    "commit_policy": man.commit_policy.value,
                    "test_commands": list(man.test_commands),
                    "max_fix_iterations": man.max_fix_iterations,
                    "max_runs": man.max_runs,
                }
            )
        return out

    def status(self) -> dict[str, Any]:
        by_status: dict[str, int] = {}
        for session in self._sessions.values():
            by_status[session.status.value] = by_status.get(session.status.value, 0) + 1
        return {
            "sessions": len(self._sessions),
            "by_status": by_status,
            "projects": self.list_projects(),
        }

    def get_session(self, session_id: str) -> DeveloperSession:
        session = self._sessions.get(session_id)
        if session is None:
            raise DeveloperError(DeveloperErrorCode.SESSION_NOT_FOUND, session_id)
        return session

    def list_sessions(self) -> list[DeveloperSession]:
        return list(self._sessions.values())

    def transition(
        self, session: DeveloperSession, target: DeveloperSessionStatus
    ) -> DeveloperSession:
        if not can_transition(session.status, target):
            raise DeveloperError(
                DeveloperErrorCode.INVALID_TRANSITION,
                f"{session.status.value} -> {target.value}",
            )
        session.status = target
        return session

    async def create_plan(
        self,
        project_id: str,
        request: str,
        *,
        planner_model: str | None = None,
    ) -> DeveloperSession:
        project = self._project(project_id)
        manifest = self._manifest(project)
        session = DeveloperSession(
            project_id=project_id,
            user_request=request,
            base_branch=manifest.default_branch,
            planner_model=planner_model,
            expires_at=utc_now() + timedelta(hours=manifest.session_ttl_hours),
            write_scope=["src/**"] if project_id == "fixture-discounts" else [],
            command_policy=list(manifest.test_commands),
        )
        self._sessions[session.session_id] = session
        await self.emit(
            "developer.plan.started",
            {"session_id": session.session_id, "project_id": project_id},
        )
        self.transition(session, DeveloperSessionStatus.ANALYZING)
        session.usage.planner_runs += 1
        session.usage.total_runs += 1

        base_commit = self.git.rev_parse(project.repo_root, "HEAD")
        session.base_commit = base_commit
        session.source_dirty = bool(self.git.is_dirty(project.repo_root))

        graph_evidence: list[str] = []
        predicted_files: list[str] = []
        predicted_new: list[str] = []
        tests_required: list[str] = list(manifest.test_commands)
        affected: list[str] = []

        if self.code_graph is not None and hasattr(self.code_graph, "handle"):
            try:
                from jarvis_graph_contracts.models import GraphOperation, GraphQuery

                handled = await self.code_graph.handle(
                    GraphQuery(
                        project_id=project_id,
                        operation=GraphOperation("query"),
                        query=request[:500],
                        max_nodes=24,
                        max_edges=40,
                        budget_chars=4000,
                        allow_stale=True,
                    )
                )
                if handled.get("ok"):
                    result = handled.get("result") or {}
                    nodes = result.get("nodes") or []
                    for node in nodes[:12]:
                        nid = node.get("id") if isinstance(node, dict) else getattr(node, "id", None)
                        path = None
                        if isinstance(node, dict):
                            path = (node.get("source") or {}).get("path") if isinstance(node.get("source"), dict) else node.get("path")
                        if nid:
                            graph_evidence.append(str(nid))
                        if path:
                            predicted_files.append(str(path).replace("\\", "/"))
                    affected = list(dict.fromkeys(predicted_files))[:12]
            except Exception:
                graph_evidence = []

        if project_id == "fixture-discounts" and not predicted_files:
            predicted_files = ["src/discounts.py", "tests/test_discounts.py"]
            predicted_new = []
            affected = ["discounts"]
            graph_evidence = graph_evidence or ["fixture:discounts.apply_discount"]

        if not predicted_files and not graph_evidence:
            predicted_files = ["README.md"]
            affected = [project_id]

        scope = list(session.write_scope) or (
            ["src/**"] if project_id == "fixture-discounts" else list(dict.fromkeys(predicted_files))
        )

        plan = ChangePlan(
            objective=request[:500],
            interpretation=f"Offline plan for {project_id}",
            project_id=project_id,
            base_commit=base_commit,
            graph_evidence=graph_evidence,
            predicted_files=predicted_files,
            predicted_new_files=predicted_new,
            affected_components=affected,
            expected_behavior="Tests green; no secrets; within write scope",
            tests_required=tests_required,
            commands_required=list(manifest.test_commands)
            + list(manifest.lint_commands)
            + list(manifest.typecheck_commands),
            scope=scope,
            acceptance_criteria=[
                "Patch stays within DevelopmentScopeGrant",
                "Validation and registered tests pass",
                "No secrets introduced",
            ],
            rollback_concept="Discard worktree; no commit was created",
            unknowns=[],
        )
        plan.plan_hash = _plan_hash(plan)
        session.change_plan = plan
        session.change_plan_id = plan.change_plan_id

        self.transition(session, DeveloperSessionStatus.PLANNED)
        self.transition(session, DeveloperSessionStatus.WAITING_APPROVAL)
        await self.emit(
            "developer.plan.completed",
            {
                "session_id": session.session_id,
                "change_plan_id": plan.change_plan_id,
                "plan_hash": plan.plan_hash,
            },
        )
        return session

    async def approve(
        self,
        session_id: str,
        change_plan_id: str,
        plan_hash: str,
        confirmation_id: str,
        command_ids: list[str] | None = None,
        *,
        auto_implement: bool = False,
    ) -> DeveloperSession:
        session = self.get_session(session_id)
        project = self._project(session.project_id)
        manifest = self._manifest(project)
        plan = session.change_plan
        if plan is None or plan.change_plan_id != change_plan_id:
            raise DeveloperError(DeveloperErrorCode.GRANT_INVALID, "change_plan mismatch")
        if plan.plan_hash != plan_hash or _plan_hash(plan) != plan_hash:
            raise DeveloperError(DeveloperErrorCode.GRANT_INVALID, "plan_hash mismatch")
        if session.status != DeveloperSessionStatus.WAITING_APPROVAL:
            raise DeveloperError(
                DeveloperErrorCode.INVALID_TRANSITION,
                f"approve from {session.status.value}",
            )

        cmds = list(command_ids or plan.commands_required or manifest.test_commands)
        grant = DevelopmentScopeGrant(
            session_id=session.session_id,
            change_plan_id=plan.change_plan_id,
            project_id=session.project_id,
            base_commit=plan.base_commit,
            allowed_path_scopes=list(plan.scope) or ["src/**"],
            forbidden_scopes=list(manifest.forbidden_paths),
            max_files=manifest.max_changed_files,
            max_diff_lines=manifest.max_diff_lines,
            allowed_command_ids=cmds,
            expires_at=utc_now() + timedelta(hours=1),
            confirmation_id=confirmation_id or new_id("cnf"),
            plan_hash=plan_hash,
        )
        session.scope_grant = grant
        session.command_policy = cmds
        self.transition(session, DeveloperSessionStatus.PREPARING_WORKTREE)
        await self.emit(
            "developer.session.approved",
            {
                "session_id": session.session_id,
                "grant_id": grant.grant_id,
                "confirmation_id": grant.confirmation_id,
            },
        )

        if not manifest.worktree_enabled:
            raise DeveloperError(DeveloperErrorCode.WRITE_DISABLED, "worktree_enabled=false")
        if not manifest.write_enabled and auto_implement:
            raise DeveloperError(DeveloperErrorCode.WRITE_DISABLED, session.project_id)

        prep = self.workspace.prepare(session.session_id, session.project_id, project.repo_root)
        session.source_dirty = bool(prep["source_dirty"])
        session.base_commit = str(prep["base_commit"])
        # Re-bind grant base if HEAD moved — reject inconsistency
        if session.base_commit != grant.base_commit:
            raise DeveloperError(DeveloperErrorCode.GRANT_INVALID, "base_commit drift")

        wt = self.workspace.create_worktree(
            session.session_id,
            session.project_id,
            project.repo_root,
            base_commit=grant.base_commit,
            branch=str(prep["branch"]),
        )
        session.worktree_path = str(wt)
        session.worktree_branch = str(prep["branch"])
        agent_path = self.agent_workspace.create(session.session_id)
        session.agent_workspace_path = str(agent_path)
        await self.emit(
            "developer.worktree.created",
            {
                "session_id": session.session_id,
                "worktree_path": session.worktree_path,
                "branch": session.worktree_branch,
            },
        )

        if auto_implement:
            await self.implement(session.session_id)
        return session

    async def implement(self, session_id: str) -> DeveloperSession:
        session = self.get_session(session_id)
        project = self._project(session.project_id)
        manifest = self._manifest(project)
        if not manifest.write_enabled:
            raise DeveloperError(DeveloperErrorCode.WRITE_DISABLED, session.project_id)
        if session.scope_grant is None or session.scope_grant.is_expired():
            raise DeveloperError(DeveloperErrorCode.APPROVAL_EXPIRED, session_id)
        if session.usage.total_runs >= manifest.max_runs:
            raise DeveloperError(DeveloperErrorCode.BUDGET_EXCEEDED, "max_runs")
        if session.usage.fix_iterations > manifest.max_fix_iterations:
            raise DeveloperError(DeveloperErrorCode.BUDGET_EXCEEDED, "max_fix_iterations")

        if session.status == DeveloperSessionStatus.PREPARING_WORKTREE:
            self.transition(session, DeveloperSessionStatus.IMPLEMENTING)
        elif session.status in {
            DeveloperSessionStatus.VALIDATING,
            DeveloperSessionStatus.TESTING,
            DeveloperSessionStatus.TESTS_FAILED,
        }:
            # fix iteration path when already past implement once
            if can_transition(session.status, DeveloperSessionStatus.IMPLEMENTING):
                self.transition(session, DeveloperSessionStatus.IMPLEMENTING)
            session.usage.fix_iterations += 1
        elif session.status != DeveloperSessionStatus.IMPLEMENTING:
            if can_transition(session.status, DeveloperSessionStatus.IMPLEMENTING):
                self.transition(session, DeveloperSessionStatus.IMPLEMENTING)
            else:
                raise DeveloperError(
                    DeveloperErrorCode.INVALID_TRANSITION,
                    f"implement from {session.status.value}",
                )

        session.usage.implementer_runs += 1
        session.usage.total_runs += 1
        await self.emit(
            "developer.implementation.started",
            {"session_id": session.session_id},
        )

        pending = self._pending_patches.pop(session_id, None)
        if pending is not None:
            result = await self.submit_patch(session_id, pending)
            await self.emit(
                "developer.implementation.completed",
                {"session_id": session.session_id, "result": result.get("status")},
            )
            return session

        if self.ai_adapter is not None and hasattr(self.ai_adapter, "implement"):
            await self.ai_adapter.implement(session)
            await self.emit(
                "developer.implementation.completed",
                {"session_id": session.session_id, "mode": "adapter"},
            )
            return session

        # Simulated offline fixture fix
        if session.project_id == "fixture-discounts":
            proposal = self._build_fixture_fix_proposal(session)
            result = await self.submit_patch(session_id, proposal)
            await self.emit(
                "developer.implementation.completed",
                {"session_id": session.session_id, "result": result.get("status")},
            )
            return session

        await self.emit(
            "developer.implementation.completed",
            {"session_id": session.session_id, "mode": "awaiting_patch"},
        )
        return session

    def _build_fixture_fix_proposal(self, session: DeveloperSession) -> PatchProposal:
        assert session.change_plan is not None
        assert session.scope_grant is not None
        worktree = Path(session.worktree_path)
        rel = "src/discounts.py"
        target = worktree / rel
        new_content = _fixture_discount_fix_content()
        ops: list[ModifyFileOperation | CreateFileOperation]
        if target.is_file():
            old = target.read_text(encoding="utf-8")
            ops = [
                ModifyFileOperation(
                    relative_path=rel,
                    expected_source_hash=sha256_text(old),
                    patch=_unified_replace_file_patch(rel, old, new_content),
                )
            ]
        else:
            ops = [
                CreateFileOperation(
                    relative_path=rel,
                    content=new_content,
                    expected_absent=True,
                )
            ]
        return PatchProposal(
            developer_session_id=session.session_id,
            change_plan_id=session.change_plan.change_plan_id,
            base_commit=session.scope_grant.base_commit,
            operations=ops,
            reason="offline fixture fix for discounts",
        )

    async def submit_source_request(
        self, session_id: str, paths: list[str]
    ) -> list[dict[str, Any]]:
        session = self.get_session(session_id)
        project = self._project(session.project_id)
        manifest = self._manifest(project)
        if session.usage.tool_calls >= manifest.max_source_requests_per_run * max(
            1, session.usage.implementer_runs
        ):
            raise DeveloperError(DeveloperErrorCode.BUDGET_EXCEEDED, "max_source_requests")

        root = Path(session.worktree_path) if session.worktree_path else project.repo_root
        snippets: list[dict[str, Any]] = []
        total = 0
        for raw in paths[: manifest.max_source_files]:
            rel = normalize_relative_path(raw)
            path = (root / rel).resolve()
            try:
                path.relative_to(root.resolve())
            except ValueError as exc:
                raise DeveloperError(DeveloperErrorCode.PATH_ESCAPE, rel) from exc
            if not path.is_file():
                continue
            text = path.read_text(encoding="utf-8", errors="replace")
            if len(text) > manifest.max_source_chars:
                text = text[: manifest.max_source_chars]
            if total + len(text) > manifest.max_source_chars:
                break
            total += len(text)
            snippets.append({"path": rel, "text": text, "chars": len(text)})
        session.usage.tool_calls += 1
        return snippets

    async def submit_patch(
        self, session_id: str, proposal: PatchProposal
    ) -> dict[str, Any]:
        session = self.get_session(session_id)
        project = self._project(session.project_id)
        manifest = self._manifest(project)
        grant = session.scope_grant
        if grant is None:
            raise DeveloperError(DeveloperErrorCode.GRANT_INVALID, "missing grant")
        if not session.worktree_path:
            raise DeveloperError(DeveloperErrorCode.INTERNAL_ERROR, "missing worktree")
        if len(session.applied_proposal_ids) >= manifest.max_patch_proposals and (
            proposal.proposal_id not in session.applied_proposal_ids
        ):
            raise DeveloperError(DeveloperErrorCode.BUDGET_EXCEEDED, "max_patch_proposals")

        if session.status == DeveloperSessionStatus.PREPARING_WORKTREE:
            self.transition(session, DeveloperSessionStatus.IMPLEMENTING)
        elif session.status != DeveloperSessionStatus.IMPLEMENTING:
            if can_transition(session.status, DeveloperSessionStatus.IMPLEMENTING):
                self.transition(session, DeveloperSessionStatus.IMPLEMENTING)

        result = self.patch_applier.apply(
            session,
            proposal,
            grant,
            Path(session.worktree_path),
            manifest=manifest,
        )
        await self.emit(
            "developer.implementation.patch_result",
            {
                "session_id": session_id,
                "proposal_id": proposal.proposal_id,
                "status": result.get("status"),
                "error_code": result.get("error_code"),
            },
        )
        if result.get("status") == PatchResultStatus.SCOPE_EXPANSION_REQUIRED.value:
            self.transition(session, DeveloperSessionStatus.SCOPE_VIOLATION)
        elif result.get("error_code") == DeveloperErrorCode.SECRET_DETECTED_IN_CHANGESET.value:
            self.transition(session, DeveloperSessionStatus.SECRET_BLOCKED)
        return result

    def queue_patch(self, session_id: str, proposal: PatchProposal) -> None:
        self._pending_patches[session_id] = proposal

    async def validate(self, session_id: str) -> DeveloperSession:
        session = self.get_session(session_id)
        project = self._project(session.project_id)
        manifest = self._manifest(project)
        grant = session.scope_grant
        if grant is None or not session.worktree_path:
            raise DeveloperError(DeveloperErrorCode.GRANT_INVALID, session_id)

        if session.status == DeveloperSessionStatus.IMPLEMENTING:
            self.transition(session, DeveloperSessionStatus.VALIDATING)
        elif not can_transition(session.status, DeveloperSessionStatus.VALIDATING):
            if session.status != DeveloperSessionStatus.VALIDATING:
                raise DeveloperError(
                    DeveloperErrorCode.INVALID_TRANSITION,
                    f"validate from {session.status.value}",
                )

        await self.emit("developer.validation.started", {"session_id": session_id})
        # validation commands exclude tests (tests run separately)
        non_test = [
            c
            for c in grant.allowed_command_ids
            if c not in set(manifest.test_commands)
        ]
        changeset, results = await self.validation.run(
            Path(session.worktree_path),
            self.git,
            grant,
            manifest,
            command_ids=non_test,
        )
        session.validation_results = list(session.validation_results) + results

        if any(
            (not r.passed) and r.summary == DeveloperErrorCode.CHANGESET_TOO_LARGE.value
            for r in results
        ):
            session.last_error = DeveloperErrorCode.CHANGESET_TOO_LARGE.value
            self.transition(session, DeveloperSessionStatus.FAILED)
            await self.emit(
                "developer.validation.completed",
                {"session_id": session_id, "passed": False, "diff_hash": changeset.diff_hash},
            )
            return session

        if changeset.scope_violations or changeset.sensitive_files:
            self.transition(session, DeveloperSessionStatus.SCOPE_VIOLATION)
            await self.emit(
                "developer.validation.completed",
                {"session_id": session_id, "passed": False},
            )
            return session

        if any(
            (not r.passed)
            and r.summary == DeveloperErrorCode.SECRET_DETECTED_IN_CHANGESET.value
            for r in results
        ):
            self.transition(session, DeveloperSessionStatus.SECRET_BLOCKED)
            await self.emit(
                "developer.validation.completed",
                {"session_id": session_id, "passed": False},
            )
            return session

        failed = [r for r in results if not r.passed]
        await self.emit(
            "developer.validation.completed",
            {
                "session_id": session_id,
                "passed": not failed,
                "diff_hash": changeset.diff_hash,
            },
        )
        if failed:
            if session.usage.fix_iterations < manifest.max_fix_iterations:
                self.transition(session, DeveloperSessionStatus.IMPLEMENTING)
            else:
                session.last_error = DeveloperErrorCode.VALIDATION_FAILED.value
                self.transition(session, DeveloperSessionStatus.FAILED)
        return session

    async def run_tests(self, session_id: str) -> DeveloperSession:
        session = self.get_session(session_id)
        project = self._project(session.project_id)
        manifest = self._manifest(project)
        grant = session.scope_grant
        if grant is None or not session.worktree_path:
            raise DeveloperError(DeveloperErrorCode.GRANT_INVALID, session_id)

        if session.status == DeveloperSessionStatus.VALIDATING or can_transition(
            session.status, DeveloperSessionStatus.TESTING
        ):
            if session.status != DeveloperSessionStatus.TESTING:
                self.transition(session, DeveloperSessionStatus.TESTING)

        await self.emit("developer.tests.started", {"session_id": session_id})
        results: list[ValidationResult] = []
        for cid in manifest.test_commands or grant.allowed_command_ids:
            try:
                out = await self.commands.run(cid, cwd=Path(session.worktree_path))
                results.append(
                    ValidationResult(
                        step=f"test:{cid}",
                        passed=bool(out.get("passed")),
                        exit_code=out.get("exit_code"),
                        summary=(out.get("stdout") or "")[:300],
                        command_id=cid,
                        duration_ms=int(out.get("duration_ms") or 0),
                    )
                )
            except DeveloperError as exc:
                results.append(
                    ValidationResult(
                        step=f"test:{cid}",
                        passed=False,
                        summary=exc.message,
                        command_id=cid,
                    )
                )
        session.validation_results = list(session.validation_results) + results
        passed = all(r.passed for r in results) if results else True
        await self.emit(
            "developer.tests.completed",
            {"session_id": session_id, "passed": passed},
        )
        if not passed:
            if session.usage.fix_iterations < manifest.max_fix_iterations:
                self.transition(session, DeveloperSessionStatus.IMPLEMENTING)
            else:
                self.transition(session, DeveloperSessionStatus.TESTS_FAILED)
        return session

    async def review(self, session_id: str) -> DeveloperSession:
        session = self.get_session(session_id)
        project = self._project(session.project_id)
        manifest = self._manifest(project)
        if session.usage.reviewer_runs >= manifest.max_reviewer_passes:
            raise DeveloperError(DeveloperErrorCode.BUDGET_EXCEEDED, "max_reviewer_passes")

        if can_transition(session.status, DeveloperSessionStatus.REVIEWING):
            self.transition(session, DeveloperSessionStatus.REVIEWING)
        elif session.status != DeveloperSessionStatus.REVIEWING:
            raise DeveloperError(
                DeveloperErrorCode.INVALID_TRANSITION,
                f"review from {session.status.value}",
            )

        session.usage.reviewer_runs += 1
        session.usage.total_runs += 1
        await self.emit("developer.review.started", {"session_id": session_id})

        if self.ai_adapter is not None and hasattr(self.ai_adapter, "review"):
            review = await self.ai_adapter.review(session)
            session.review = review
        else:
            findings = [
                CodeReviewFinding(
                    severity=ReviewSeverity.INFO,
                    title="Offline synthetic review",
                    detail="No blocking issues detected in simulated reviewer",
                )
            ]
            session.review = CodeReviewResult(
                findings=findings,
                blocking=False,
                summary="Synthetic review passed",
            )

        await self.emit(
            "developer.review.completed",
            {
                "session_id": session_id,
                "blocking": bool(session.review and session.review.blocking),
            },
        )
        if session.review and session.review.blocking:
            self.transition(session, DeveloperSessionStatus.REVIEW_BLOCKED)
        return session

    async def build_candidate(self, session_id: str) -> DeveloperSession:
        session = self.get_session(session_id)
        project = self._project(session.project_id)
        manifest = self._manifest(project)
        grant = session.scope_grant
        if grant is None or not session.worktree_path:
            raise DeveloperError(DeveloperErrorCode.GRANT_INVALID, session_id)
        if session.review and session.review.blocking:
            self.transition(session, DeveloperSessionStatus.REVIEW_BLOCKED)
            await self.emit(
                "developer.candidate.blocked",
                {"session_id": session_id, "reason": "review_blocking"},
            )
            return session

        changeset, _ = await self.validation.run(
            Path(session.worktree_path),
            self.git,
            grant,
            manifest,
            command_ids=[],
        )
        if changeset.scope_violations:
            self.transition(session, DeveloperSessionStatus.SCOPE_VIOLATION)
            await self.emit(
                "developer.candidate.blocked",
                {"session_id": session_id, "reason": "scope"},
            )
            return session

        candidate = CandidateChangeSet(
            project_id=session.project_id,
            developer_session_id=session.session_id,
            base_commit=grant.base_commit,
            worktree_branch=session.worktree_branch,
            worktree_identity=session.worktree_path,
            changed_files=list(changeset.changed_files),
            diff_hash=changeset.diff_hash,
            change_plan_id=grant.change_plan_id,
            validation_summary=[
                r for r in session.validation_results if not str(r.step).startswith("test:")
            ],
            tests=[r for r in session.validation_results if str(r.step).startswith("test:")],
            graph_delta=session.graph_delta,
            review_result=session.review,
            blocking_findings=[],
            workspace_status="dirty_uncommitted",
            ready_status=DeveloperSessionStatus.READY_FOR_USER,
        )
        session.candidate = candidate
        session.candidate_change_set_id = candidate.candidate_id
        if session.status != DeveloperSessionStatus.READY_FOR_USER:
            if can_transition(session.status, DeveloperSessionStatus.READY_FOR_USER):
                self.transition(session, DeveloperSessionStatus.READY_FOR_USER)
            elif session.status == DeveloperSessionStatus.REVIEWING:
                self.transition(session, DeveloperSessionStatus.READY_FOR_USER)
        await self.emit(
            "developer.candidate.ready",
            {
                "session_id": session_id,
                "candidate_id": candidate.candidate_id,
                "diff_hash": candidate.diff_hash,
            },
        )
        return session

    async def run_offline_fixture_flow(self, session_id: str) -> DeveloperSession:
        """Apply fix → validate → fake tests → graph delta → synthetic review → candidate.

        Never creates a git commit.
        """
        session = self.get_session(session_id)
        if session.project_id != "fixture-discounts":
            raise DeveloperError(
                DeveloperErrorCode.UNSUPPORTED_OPERATION,
                "offline fixture flow only for fixture-discounts",
            )
        await self.implement(session_id)
        session = self.get_session(session_id)
        if session.status == DeveloperSessionStatus.IMPLEMENTING:
            self.transition(session, DeveloperSessionStatus.VALIDATING)
        await self.validate(session_id)
        session = self.get_session(session_id)
        if session.status in {
            DeveloperSessionStatus.SCOPE_VIOLATION,
            DeveloperSessionStatus.SECRET_BLOCKED,
            DeveloperSessionStatus.FAILED,
        }:
            await self.emit(
                "developer.candidate.blocked",
                {"session_id": session_id, "status": session.status.value},
            )
            return session

        # Fake tests: mark TESTING and inject passing ValidationResult without failing SM
        if session.status == DeveloperSessionStatus.VALIDATING or can_transition(
            session.status, DeveloperSessionStatus.TESTING
        ):
            if session.status != DeveloperSessionStatus.TESTING:
                self.transition(session, DeveloperSessionStatus.TESTING)
        await self.emit("developer.tests.started", {"session_id": session_id})
        fake = ValidationResult(
            step="test:test",
            passed=True,
            exit_code=0,
            summary="offline fake tests passed",
            command_id="test",
            duration_ms=1,
        )
        session.validation_results = list(session.validation_results) + [fake]
        await self.emit(
            "developer.tests.completed",
            {"session_id": session_id, "passed": True, "fake": True},
        )

        # Graph delta (offline empty compare)
        before_nodes: list[str] = []
        before_edges: list[str] = []
        if session.worktree_path:
            self.graph_delta.build_worktree_graph(
                session.session_id,
                Path(session.worktree_path),
                project_id=session.project_id,
            )
        delta = self.graph_delta.compare(
            before_nodes,
            before_edges,
            ["fixture:discounts.apply_discount"],
            ["fixture:discounts->tests"],
        )
        session.graph_delta = delta
        await self.emit(
            "developer.graph_delta.completed",
            {"session_id": session_id, "summary": delta.summary},
        )

        if can_transition(session.status, DeveloperSessionStatus.REVIEWING):
            self.transition(session, DeveloperSessionStatus.REVIEWING)
        await self.review(session_id)
        session = await self.build_candidate(session_id)
        return session

    async def cancel(self, session_id: str) -> DeveloperSession:
        session = self.get_session(session_id)
        if session.status == DeveloperSessionStatus.CLOSED:
            return session
        if can_transition(session.status, DeveloperSessionStatus.CANCELLED):
            self.transition(session, DeveloperSessionStatus.CANCELLED)
        elif can_transition(session.status, DeveloperSessionStatus.CLOSED):
            self.transition(session, DeveloperSessionStatus.CLOSED)
        else:
            raise DeveloperError(
                DeveloperErrorCode.INVALID_TRANSITION,
                f"cancel from {session.status.value}",
            )
        await self.emit(
            "developer.session.cancelled",
            {"session_id": session_id},
        )
        return session

    async def close(self, session_id: str) -> DeveloperSession:
        session = self.get_session(session_id)
        if session.status != DeveloperSessionStatus.CLOSED:
            if can_transition(session.status, DeveloperSessionStatus.CLOSED):
                self.transition(session, DeveloperSessionStatus.CLOSED)
            else:
                raise DeveloperError(
                    DeveloperErrorCode.INVALID_TRANSITION,
                    f"close from {session.status.value}",
                )
        await self.emit("developer.session.closed", {"session_id": session_id})
        return session
