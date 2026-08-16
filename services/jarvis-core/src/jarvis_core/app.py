from __future__ import annotations

import asyncio
import hashlib
import logging
import os
import secrets
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from jarvis_contracts.config import Environment, JarvisRuntimeConfig, load_runtime_config
from jarvis_contracts.enums import AssistantState, Requester, RiskLevel
from jarvis_contracts.hashing import argument_hash
from jarvis_contracts.ids import new_id
from jarvis_contracts.models import ConfirmationBinding, EventEnvelope, ToolRequest, ToolResult
from jarvis_events.bus import InMemoryEventBus
from jarvis_policy.engine import PolicyEngine
from jarvis_state.machine import StateMachine
from jarvis_tool_sdk.broker import ToolBroker
from jarvis_tool_sdk.diagnostics import build_diagnostic_registry

from jarvis_core.logging import configure_logging, redact
from jarvis_core.persistence import AuditSink, Database
from jarvis_core.persistence.audit_policy import sanitize_for_audit, should_persist


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _developer_session_row(session: Any) -> dict[str, Any]:
    """Metadata-only row for developer_sessions (no source/diff/prompts)."""
    import json
    from datetime import datetime, timezone

    plan = getattr(session, "change_plan", None)
    grant = getattr(session, "scope_grant", None)
    candidate = getattr(session, "candidate", None)
    usage = getattr(session, "usage", None)
    now = datetime.now(timezone.utc).isoformat()
    created = getattr(session, "created_at", None)
    expires = getattr(session, "expires_at", None)
    status = getattr(session, "status", None)
    return {
        "session_id": session.session_id,
        "project_id": session.project_id,
        "status": status.value if hasattr(status, "value") else str(status),
        "base_commit": getattr(session, "base_commit", None) or None,
        "worktree_branch": getattr(session, "worktree_branch", None) or None,
        "change_plan_id": getattr(session, "change_plan_id", None),
        "plan_hash": getattr(plan, "plan_hash", None) if plan else None,
        "confirmation_id": getattr(grant, "confirmation_id", None) if grant else None,
        "candidate_id": getattr(session, "candidate_change_set_id", None),
        "diff_hash": getattr(candidate, "diff_hash", None) if candidate else None,
        "changed_file_count": len(getattr(candidate, "changed_files", []) or []) if candidate else 0,
        "source_json": json.dumps(
            {
                "source_dirty": bool(getattr(session, "source_dirty", False)),
                "usage": usage.model_dump(mode="json") if usage is not None and hasattr(usage, "model_dump") else {},
            },
            ensure_ascii=False,
            sort_keys=True,
        ),
        "created_at": created.isoformat() if hasattr(created, "isoformat") else (created or now),
        "expires_at": expires.isoformat() if hasattr(expires, "isoformat") else expires,
        "updated_at": now,
        "last_error": getattr(session, "last_error", None),
    }


@dataclass
class SessionRuntime:
    session_id: str
    token: str
    state_machine: StateMachine
    broker: ToolBroker
    audio: Any | None = None
    conversation: Any | None = None
    last_voice_trace: dict[str, Any] | None = None


@dataclass
class AppContext:
    root: Path
    db: Database
    bus: InMemoryEventBus
    policy: PolicyEngine
    registry: object
    audit: AuditSink
    config: JarvisRuntimeConfig = field(default_factory=load_runtime_config)
    sessions: dict[str, SessionRuntime] = field(default_factory=dict)
    pending_requests: dict[str, ToolRequest] = field(default_factory=dict)
    logger: object = None
    audio_services: dict[str, Any] = field(default_factory=dict)
    ai: Any | None = None
    windows: Any | None = None
    risk_resolver: Any | None = None
    memory: Any | None = None
    action_registry: Any | None = None
    code_graph: Any | None = None
    developer: Any | None = None
    browser: Any | None = None
    vision: Any | None = None
    effective_modes: dict[str, str] = field(default_factory=dict)
    persona: Any | None = None
    wake_backend_factory: Any | None = None
    learning: Any | None = None
    desktop_planner: Any | None = None
    desktop_refs: Any | None = None

    @classmethod
    def create(cls, root: Path | None = None, config: JarvisRuntimeConfig | None = None) -> AppContext:
        root = root or Path(__file__).resolve().parents[4]
        from jarvis_contracts.dotenv import load_local_dotenv

        load_local_dotenv(root=root)
        if config is None:
            # Default test when pytest is running
            if os.environ.get("PYTEST_CURRENT_TEST"):
                config = JarvisRuntimeConfig(environment=Environment.TEST)
            else:
                config = load_runtime_config()
        data_dir = root / "data"
        db_path = data_dir / "database" / "jarvis.sqlite3"
        log_dir = data_dir / "logs"
        logger = configure_logging(log_dir)
        db = Database(db_path)
        db.migrate()
        bus = InMemoryEventBus()
        policy = PolicyEngine(ttl=config.confirmation_ttl)
        audit = AuditSink(db, redact)

        async def _persist_event(event: EventEnvelope) -> None:
            if not should_persist(event):
                return
            db.record_audit_event(event, sanitize_for_audit(event.payload))

        bus.subscribe(None, _persist_event)

        audio_services = cls._build_audio_services(root)
        windows_service, risk_resolver, windows_registry = cls._build_windows(root, bus)
        memory_service, action_registry, memory_registry = cls._build_memory(root, bus)
        code_graph_service, graph_registry = cls._build_code_graph(root, bus)
        developer_service, developer_registry = cls._build_developer(
            root, bus, db, code_graph=code_graph_service
        )
        browser_service, browser_registry = cls._build_browser(root, bus, db)
        vision_service, vision_registry = cls._build_vision(root, bus, db, windows_service)

        from jarvis_core.windows_control.tools import merge_registries

        registry = merge_registries(
            build_diagnostic_registry(config),
            windows_registry,
            memory_registry,
            graph_registry,
            developer_registry,
            browser_registry,
            vision_registry,
        )

        ctx = cls(
            root=root,
            db=db,
            bus=bus,
            policy=policy,
            registry=registry,
            audit=audit,
            config=config,
            logger=logger,
            audio_services=audio_services,
            windows=windows_service,
            risk_resolver=risk_resolver,
            memory=memory_service,
            action_registry=action_registry,
            code_graph=code_graph_service,
            developer=developer_service,
            browser=browser_service,
            vision=vision_service,
        )
        try:
            from jarvis_ai_contracts.persona import default_persona_path, load_persona

            ctx.persona = load_persona(default_persona_path(root))
        except Exception:
            ctx.persona = None
        ctx.ai = ctx._build_ai()
        try:
            from jarvis_core.learning.service import LearnedSkillService

            exe_reg = getattr(windows_service, "registry", None) if windows_service is not None else None
            tool_ids = list(getattr(registry, "list_ids", lambda: [])())
            risk_map = getattr(registry, "risk_map", lambda: {})()
            ctx.learning = LearnedSkillService.create(
                root=root,
                data_dir=data_dir,
                db=db,
                tool_ids=tool_ids,
                risk_map=risk_map,
                executable_registry=exe_reg,
            )
        except Exception:
            ctx.learning = None
        try:
            from jarvis_core.windows_control.action_planner import WindowsActionPlanner
            from jarvis_core.windows_control.reference_context import DesktopReferenceContext
            from jarvis_windows_contracts.models import DesktopPlanLimits

            ctx.desktop_planner = WindowsActionPlanner(DesktopPlanLimits())
            ctx.desktop_refs = DesktopReferenceContext()
        except Exception:
            ctx.desktop_planner = None
            ctx.desktop_refs = None
        ctx.effective_modes = {
            "audio": str(audio_services.get("mode") or "unknown"),
            "windows": os.environ.get("JARVIS_WINDOWS_MODE")
            or ("fake" if os.environ.get("PYTEST_CURRENT_TEST") else "real"),
            "vision": os.environ.get("JARVIS_VISION_MODE")
            or ("fake" if os.environ.get("PYTEST_CURRENT_TEST") else "auto"),
            "browser": os.environ.get("JARVIS_BROWSER_MODE")
            or ("fake" if os.environ.get("PYTEST_CURRENT_TEST") else "playwright"),
            "graph": os.environ.get("JARVIS_GRAPH_MODE", "fake"),
            "memory": os.environ.get("JARVIS_MEMORY_MODE")
            or ("fake" if os.environ.get("PYTEST_CURRENT_TEST") else "markdown"),
            "cursor": os.environ.get("JARVIS_CURSOR_MODE", "simulated"),
            "wake": os.environ.get("JARVIS_WAKE_MODE", "push_to_talk"),
        }
        if logger is not None:
            try:
                logger.info("jarvis.effective_modes %s", ctx.effective_modes)
            except Exception:
                pass
        return ctx

    @staticmethod
    def _build_code_graph(root: Path, bus: InMemoryEventBus) -> tuple[Any, Any]:
        from jarvis_core.code_graph.projects import ProjectRegistry
        from jarvis_core.code_graph.service import CodeGraphService
        from jarvis_core.code_graph.tools import build_graph_registry
        from jarvis_graphify.fakes import FakeCodeGraphBackend

        registry = ProjectRegistry.load(root)
        mode = os.environ.get("JARVIS_GRAPH_MODE", "fake").lower()
        service_holder: dict[str, Any] = {}

        def resolve_project(project_id: str) -> dict[str, Any]:
            svc: CodeGraphService = service_holder["service"]
            return svc.resolve_project_info(project_id)

        if mode == "graphify":
            from jarvis_graphify.backend import GraphifyBackend

            backend = GraphifyBackend(repo_root=root, resolve_project=resolve_project)
        else:
            backend = FakeCodeGraphBackend()

        service = CodeGraphService(registry=registry, backend=backend, bus=bus)
        service_holder["service"] = service
        tools = build_graph_registry(service)
        return service, tools

    @staticmethod
    def _build_developer(
        root: Path,
        bus: InMemoryEventBus,
        db: Database,
        *,
        code_graph: Any | None = None,
    ) -> tuple[Any, Any]:
        from jarvis_commands import CommandRegistry, FakeCommandRunner, SafeCommandRunner
        from jarvis_contracts.models import EventEnvelope as Evt
        from jarvis_core.code_graph.projects import ProjectRegistry
        from jarvis_core.developer.orchestrator import DeveloperOrchestrator
        from jarvis_core.developer.tools import build_developer_registry
        from jarvis_core.developer.workspace import AgentWorkspaceService, DeveloperWorkspaceService
        from jarvis_git import FakeGitBackend, GitCommandBackend

        project_registry = (
            code_graph.registry
            if code_graph is not None and getattr(code_graph, "registry", None)
            else ProjectRegistry.load(root)
        )

        git_mode = os.environ.get("JARVIS_GIT_MODE", "").lower()
        if not git_mode:
            git_mode = "fake" if os.environ.get("PYTEST_CURRENT_TEST") else "real"
        git = FakeGitBackend() if git_mode == "fake" else GitCommandBackend()

        cmd_mode = os.environ.get("JARVIS_COMMAND_MODE", "").lower()
        if not cmd_mode:
            cmd_mode = "fake" if os.environ.get("PYTEST_CURRENT_TEST") else "safe"
        if cmd_mode == "fake":
            commands: Any = FakeCommandRunner()
        else:
            merged: dict[str, Any] = {}
            candidates = [root / "config" / "commands.yaml"]
            projects_dir = root / "config" / "projects"
            if projects_dir.is_dir():
                candidates.extend(sorted(projects_dir.glob("**/commands.yaml")))
            for path in candidates:
                if path.is_file():
                    loaded = CommandRegistry.load(path)
                    merged.update(loaded.commands)
            commands = SafeCommandRunner(CommandRegistry(merged))

        workspace = DeveloperWorkspaceService(git)
        agent_workspace = AgentWorkspaceService()
        holder: dict[str, Any] = {}

        async def emit(event_type: str, payload: dict[str, Any]) -> None:
            await bus.publish(
                Evt(
                    event_type=event_type,
                    session_id=payload.get("session_id"),
                    source="core",
                    payload=payload,
                )
            )
            orch: DeveloperOrchestrator | None = holder.get("orchestrator")
            sid = payload.get("session_id")
            if orch is not None and sid and sid in orch._sessions:
                session = orch._sessions[sid]
                db.record_developer_session(_developer_session_row(session))

        orchestrator = DeveloperOrchestrator(
            registry=project_registry,
            git=git,
            commands=commands,
            workspace=workspace,
            agent_workspace=agent_workspace,
            code_graph=code_graph,
            emit=emit,
            repo_root=root,
        )
        holder["orchestrator"] = orchestrator
        tools = build_developer_registry(orchestrator)
        return orchestrator, tools

    @staticmethod
    def _build_browser(
        root: Path,
        bus: InMemoryEventBus,
        db: Database,
    ) -> tuple[Any, Any]:
        from jarvis_browser import FakeBrowserBackend, PlaywrightBrowserBackend
        from jarvis_browser.runtime import PlaywrightRuntime
        from jarvis_contracts.models import EventEnvelope as Evt
        from jarvis_core.browser.policy import NavigationBudgets, NavigationPolicy
        from jarvis_core.browser.service import BrowserService
        from jarvis_core.browser.tools import build_browser_registry

        budgets = NavigationBudgets.load(root / "config" / "browser" / "navigation.yaml")
        policy = NavigationPolicy(budgets)

        mode = os.environ.get("JARVIS_BROWSER_MODE", "").lower()
        if not mode:
            mode = "fake" if os.environ.get("PYTEST_CURRENT_TEST") else "playwright"

        backend: Any
        if mode == "playwright":
            runtime = PlaywrightRuntime(root)
            if runtime.is_installed():
                backend = PlaywrightBrowserBackend(
                    repo_root=root,
                    runtime=runtime,
                    validate_url_fn=lambda u: policy.evaluate(u).allowed,
                )
            else:
                backend = FakeBrowserBackend(navigation_policy=lambda u: _raise_if_denied(policy, u))
                mode = "fake"
        else:
            backend = FakeBrowserBackend(navigation_policy=lambda u: _raise_if_denied(policy, u))

        holder: dict[str, Any] = {}

        async def emit(event_type: str, payload: dict[str, Any]) -> None:
            await bus.publish(
                Evt(
                    event_type=event_type,
                    session_id=payload.get("jarvis_session_id") or payload.get("session_id"),
                    source="core",
                    payload=payload,
                )
            )
            svc: BrowserService | None = holder.get("service")
            sid = payload.get("session_id")
            if event_type == "browser.session.created" and sid:
                db.record_browser_session(
                    {
                        "session_id": sid,
                        "jarvis_session_id": payload.get("jarvis_session_id"),
                        "mode": payload.get("mode") or "ephemeral",
                        "status": payload.get("status") or "active",
                        "page_count": 0,
                        "navigation_count": 0,
                        "bytes_downloaded": 0,
                        "created_at": payload.get("created_at"),
                        "expires_at": payload.get("expires_at"),
                    }
                )
            elif event_type in {"browser.navigation.completed", "browser.navigation.denied"} and sid:
                db.record_browser_navigation(
                    {
                        "session_id": sid,
                        "url_hash": payload.get("url_hash"),
                        "origin": payload.get("origin"),
                        "domain": payload.get("domain") or payload.get("host"),
                        "status_code": payload.get("status_code"),
                        "redirect_count": payload.get("redirect_count") or 0,
                        "duration_ms": payload.get("duration_ms") or 0,
                        "denied": event_type.endswith("denied") or bool(payload.get("denied")),
                        "error_code": payload.get("error_code"),
                    }
                )
                if svc is not None:
                    try:
                        session = svc.sessions.get(sid)
                        db.record_browser_session(
                            {
                                "session_id": sid,
                                "jarvis_session_id": session.jarvis_session_id,
                                "mode": session.mode.value,
                                "status": session.status.value,
                                "page_count": session.page_count,
                                "navigation_count": session.navigation_count,
                                "bytes_downloaded": session.bytes_downloaded,
                                "created_at": session.created_at.isoformat(),
                                "expires_at": session.expires_at.isoformat(),
                            }
                        )
                    except Exception:
                        pass
            elif event_type == "browser.context.created":
                cpid = payload.get("context_pack_id")
                if cpid:
                    db.record_browser_context_pack(
                        {
                            "context_pack_id": cpid,
                            "session_id": sid,
                            "request_id": payload.get("request_id"),
                            "snippet_count": payload.get("snippet_count") or 0,
                            "total_chars": payload.get("total_chars") or 0,
                            "truncation": payload.get("truncation"),
                            "redaction_count": payload.get("redaction_count") or 0,
                            "created_at": payload.get("created_at"),
                            "expires_at": payload.get("expires_at"),
                            "retrieved_at": payload.get("retrieved_at"),
                        }
                    )
            elif event_type == "browser.download.quarantined":
                did = payload.get("download_id")
                if did and sid:
                    db.record_browser_download(
                        {
                            "download_id": did,
                            "session_id": sid,
                            "url_hash": payload.get("url_hash"),
                            "filename": payload.get("filename"),
                            "mime_type": payload.get("mime_type"),
                            "size_bytes": payload.get("size_bytes") or 0,
                            "sha256": payload.get("sha256"),
                            "blocked": payload.get("blocked"),
                            "block_reason": payload.get("block_reason"),
                        }
                    )
            elif event_type == "browser.session.closed" and sid:
                db.record_browser_session(
                    {
                        "session_id": sid,
                        "jarvis_session_id": payload.get("jarvis_session_id"),
                        "mode": "ephemeral",
                        "status": payload.get("status") or "closed",
                        "page_count": 0,
                        "navigation_count": 0,
                        "bytes_downloaded": 0,
                        "closed_at": utc_now_iso_safe(),
                    }
                )

        service = BrowserService(
            backend=backend,
            policy=policy,
            budgets=budgets,
            bus=bus,
            repo_root=root,
            emit=emit,
        )
        holder["service"] = service
        tools = build_browser_registry(service)
        return service, tools

    @staticmethod
    def _build_vision(
        root: Path,
        bus: InMemoryEventBus,
        db: Database,
        windows_service: Any,
    ) -> tuple[Any, Any]:
        from jarvis_contracts.models import EventEnvelope as Evt
        from jarvis_core.vision.provider import FakeVisionProvider
        from jarvis_core.vision.service import PerceptionService
        from jarvis_core.vision.tools import build_vision_registry
        from jarvis_vision import build_vision_stack
        from jarvis_vision_contracts.errors import VisionError

        windows_mode = os.environ.get("JARVIS_WINDOWS_MODE", "").lower()
        if not windows_mode:
            windows_mode = "fake" if os.environ.get("PYTEST_CURRENT_TEST") else "real"

        mode = os.environ.get("JARVIS_VISION_MODE", "").lower()
        if not mode:
            if os.environ.get("PYTEST_CURRENT_TEST") or windows_mode == "fake":
                mode = "fake"
            else:
                mode = "auto"

        capture_resolver: Any
        if mode == "fake":
            capture_resolver = build_vision_stack(mode="fake")
        else:
            stack_mode = mode if mode in {"wgc", "printwindow", "auto"} else "auto"
            try:
                capture_resolver = build_vision_stack(mode=stack_mode)
            except VisionError:
                capture_resolver = build_vision_stack(mode="fake")
                mode = "fake"

        vision_provider = FakeVisionProvider() if mode == "fake" else None
        holder: dict[str, Any] = {}

        async def emit(event_type: str, payload: dict[str, Any]) -> None:
            await bus.publish(
                Evt(
                    event_type=event_type,
                    session_id=payload.get("jarvis_session_id") or payload.get("session_id"),
                    source="core",
                    payload=payload,
                )
            )
            if event_type == "vision.capture.completed":
                capture_id = payload.get("capture_id")
                if capture_id:
                    db.record_vision_capture(
                        {
                            "capture_id": capture_id,
                            "session_id": payload.get("session_id"),
                            "request_id": payload.get("request_id"),
                            "window_id": payload.get("window_id"),
                            "application_id": payload.get("application_id"),
                            "image_hash": payload.get("image_hash"),
                            "width": payload.get("width"),
                            "height": payload.get("height"),
                            "byte_count": payload.get("byte_count"),
                            "backend_id": payload.get("backend_id"),
                            "degraded": payload.get("degraded"),
                            "latency_ms": payload.get("latency_ms"),
                            "status": "no_change" if payload.get("no_change") else "completed",
                            "created_at": utc_now_iso_safe(),
                        }
                    )
            elif event_type == "vision.context.created":
                cpid = payload.get("context_pack_id")
                if cpid:
                    db.record_vision_context_pack(
                        {
                            "context_pack_id": cpid,
                            "capture_id": payload.get("capture_id"),
                            "session_id": payload.get("session_id"),
                            "request_id": payload.get("request_id"),
                            "release_to_ai": payload.get("release_to_ai"),
                            "image_hash": payload.get("image_hash"),
                            "redaction_count": payload.get("redaction_count") or 0,
                        }
                    )
            elif event_type == "vision.context.released":
                model_id = payload.get("model_id")
                if model_id:
                    svc: PerceptionService | None = holder.get("service")
                    if svc is not None:
                        cap = svc.capabilities.get(str(model_id))
                        db.record_vision_capability(
                            {
                                "model_id": cap.model_id,
                                "provider": cap.provider,
                                "status": cap.status.value,
                                "sdk_version": cap.sdk_version,
                                "probe_version": cap.probe_version,
                                "verified_at": cap.verified_at.isoformat()
                                if hasattr(cap.verified_at, "isoformat")
                                else cap.verified_at,
                            }
                        )
                        await bus.publish(
                            Evt(
                                event_type="vision.capability.recorded",
                                session_id=payload.get("session_id"),
                                source="core",
                                payload={
                                    "model_id": cap.model_id,
                                    "status": cap.status.value,
                                },
                            )
                        )
            elif event_type == "vision.analysis.completed":
                oid = payload.get("observation_id")
                if oid:
                    db.record_vision_analysis(
                        {
                            "observation_id": oid,
                            "context_pack_id": payload.get("context_pack_id"),
                            "capture_id": payload.get("capture_id"),
                            "session_id": payload.get("session_id"),
                            "model_id": payload.get("model_id"),
                            "status": "completed",
                        }
                    )

        service = PerceptionService(
            windows_backend=windows_service.backend,
            capture_backend=capture_resolver.backend,
            bus=bus,
            emit=emit,
            repo_root=root,
            vision_provider=vision_provider,
        )
        holder["service"] = service
        tools = build_vision_registry(service)
        return service, tools


    @staticmethod
    def _build_memory(root: Path, bus: InMemoryEventBus) -> tuple[Any, Any, Any]:
        from jarvis_core.memory.actions import ActionRegistry
        from jarvis_core.memory.index import MemoryIndex
        from jarvis_core.memory.service import MemoryService
        from jarvis_core.memory.tools import build_memory_registry
        from jarvis_obsidian.fakes import FakeMemoryBackend
        from jarvis_obsidian.vault import VaultLocator

        mode = os.environ.get("JARVIS_MEMORY_MODE", "").lower()
        if not mode:
            mode = "fake" if os.environ.get("PYTEST_CURRENT_TEST") else "markdown"
        undo_dir = root / "data" / "runtime" / "memory" / "undo"
        index = MemoryIndex(root / "data" / "runtime" / "memory" / "index.sqlite3")
        actions = ActionRegistry()
        if mode == "fake":
            backend = FakeMemoryBackend()
        else:
            from jarvis_obsidian.backend import ObsidianMarkdownBackend

            locator = VaultLocator.from_env()
            backend = ObsidianMarkdownBackend(locator, undo_dir=undo_dir)
        service = MemoryService(backend=backend, index=index, bus=bus, action_registry=actions)
        tools = build_memory_registry(service, actions)
        return service, actions, tools

    @staticmethod
    def _build_windows(root: Path, bus: InMemoryEventBus) -> tuple[Any, Any, Any]:
        import os

        from jarvis_core.windows_control.risk import WindowsRiskResolver
        from jarvis_core.windows_control.service import WindowsControlService
        from jarvis_core.windows_control.tools import build_windows_registry
        from jarvis_windows import build_windows_stack

        mode = os.environ.get("JARVIS_WINDOWS_MODE", "").lower()
        if not mode:
            mode = "fake" if os.environ.get("PYTEST_CURRENT_TEST") else "real"
        if mode not in {"fake", "real"}:
            mode = "fake"
        registry, manifests, backend = build_windows_stack(root, mode=mode)
        service = WindowsControlService(backend=backend, registry=registry, manifests=manifests, bus=bus)
        resolver = WindowsRiskResolver(
            manifests=manifests,
            window_exe_lookup=service.lookup_executable_for_window,
        )
        tools = build_windows_registry(service)
        return service, resolver, tools

    def _build_ai(self) -> Any:
        from jarvis_core.ai.adapter_client import CursorAdapterClient
        from jarvis_core.ai.orchestrator import AiOrchestrator

        mode = os.environ.get("JARVIS_CURSOR_MODE", "simulated").lower()
        if mode not in {"simulated", "real"}:
            mode = "simulated"
        # Never auto-select real without key
        if mode == "real" and not os.environ.get("CURSOR_API_KEY", "").strip():
            mode = "simulated"
        adapter_entry = self.root / "services" / "cursor-adapter" / "src" / "index.ts"
        client = CursorAdapterClient(
            adapter_entry=adapter_entry,
            mode=mode,
            tsx_cli=self.root / "node_modules" / "tsx" / "dist" / "cli.mjs",
        )
        orch = AiOrchestrator(
            root=self.root,
            bus=self.bus,
            adapter=client,
            db=self.db,
            registry=self.registry,
            persona=self.persona,
        )

        async def _submit(session_id: str, **kwargs):
            return await self.submit_tool(session_id, **kwargs)

        orch.submit_tool = _submit
        return orch

    @staticmethod
    def _build_audio_services(root: Path) -> dict[str, Any]:
        """Build audio backends; fall back to fakes if optional deps missing or forced."""
        models_root = root / "data" / "models" / "whisper"
        models_root.mkdir(parents=True, exist_ok=True)
        force_fake = os.environ.get("JARVIS_AUDIO_MODE", "").lower() == "fake" or bool(
            os.environ.get("PYTEST_CURRENT_TEST")
        )
        if not force_fake:
            try:
                from jarvis_audio.devices.sounddevice_devices import SoundDeviceCapture, SoundDeviceEnumerator
                from jarvis_audio.models.manager import LocalWhisperModelManager
                from jarvis_audio.synthesis.sapi import WindowsSapiSpeech
                from jarvis_audio.transcription.faster_whisper_runtime import FasterWhisperTranscriber
                from jarvis_audio.vad.silero import SileroVad

                return {
                    "devices": SoundDeviceEnumerator(),
                    "capture": SoundDeviceCapture(),
                    "vad": SileroVad(),
                    "transcriber": FasterWhisperTranscriber(models_root),
                    "speech": WindowsSapiSpeech(),
                    "models": LocalWhisperModelManager(models_root, allow_download=True),
                    "mode": "hardware",
                }
            except Exception:
                pass

        from jarvis_audio.fakes import (
            EnergyVad,
            FakeCapture,
            FakeDeviceEnumerator,
            FakeModelManager,
            FakeSpeech,
            FakeTranscriber,
        )

        return {
            "devices": FakeDeviceEnumerator(),
            "capture": FakeCapture(),
            "vad": EnergyVad(),
            "transcriber": FakeTranscriber(),
            "speech": FakeSpeech(),
            "models": FakeModelManager(root=models_root),
            "mode": "fake",
        }

    def _resolve_desktop_pronoun(self, text: str, *, session_id: str | None = None) -> dict[str, Any] | None:
        """Resolve 'ese botón' against DesktopReferenceContext. Never invent coordinates."""
        del session_id  # reserved for future audit linkage
        if self.desktop_refs is None:
            return {"ambiguous": True}
        hit = self.desktop_refs.resolve_pronoun()
        if hit is None:
            return {"ambiguous": True, "error_code": "AMBIGUOUS_DESKTOP_REFERENCE"}
        el = hit.get("element") or {}
        if not isinstance(el, dict):
            return {"ambiguous": True}
        window_id = el.get("window_ref") or self.desktop_refs.active_window_id
        if not window_id:
            return {"ambiguous": True}
        selector = el.get("selector") or {
            "automation_id": el.get("automation_id"),
            "control_type": el.get("control_type"),
            "name": el.get("name"),
        }
        return {
            "ambiguous": False,
            "confidence": hit.get("confidence") or 0.9,
            "tool_id": "ui.invoke",
            "arguments": {
                "window_id": window_id,
                "selector": selector,
            },
        }

    def create_session(self) -> SessionRuntime:
        from jarvis_audio.conversation import ConversationSession
        from jarvis_audio.pipeline.engine import AudioPipeline
        from jarvis_audio.wakeword import build_wake_backend
        from jarvis_core.ai.intent_router import IntentRouter
        from jarvis_memory_contracts.models import ContextPack

        session_id = new_id("ses")
        token = secrets.token_urlsafe(24)
        sm = StateMachine(session_id=session_id, bus=self.bus)
        broker = ToolBroker(
            registry=self.registry,  # type: ignore[arg-type]
            policy=self.policy,
            bus=self.bus,
            state_machine=sm,
            audit_sink=self.audit,
            risk_resolver=self.risk_resolver,
        )
        speech_rate = 1
        if self.persona is not None:
            try:
                speech_rate = int(self.persona.voice.speech_rate)
            except Exception:
                speech_rate = 1
        audio = AudioPipeline(
            session_id=session_id,
            state_machine=sm,
            bus=self.bus,
            devices=self.audio_services["devices"],
            capture=self.audio_services["capture"],
            vad=self.audio_services["vad"],
            transcriber=self.audio_services["transcriber"],
            speech=self.audio_services["speech"],
            model_name=os.environ.get("JARVIS_WHISPER_MODEL", "small"),
            db=self.db,
            speech_rate=speech_rate,
            keep_conversation_active=True,
            whisper_beam_size=int(os.environ.get("JARVIS_WHISPER_BEAM", "3") or "3"),
        )
        if self.learning is not None:
            audio.transcript_normalizer = self.learning.vocabulary.normalize_transcript
        router = IntentRouter(
            app_resolver=(
                (lambda raw: self.learning.resolver.resolve_application_alias(raw))
                if self.learning is not None
                else None
            ),
            learned_skill_resolver=(
                (lambda text: self.learning.try_resolve_skill(text)) if self.learning is not None else None
            ),
            desktop_planner=self.desktop_planner,
            pronoun_resolver=(
                (lambda text: self._resolve_desktop_pronoun(text, session_id=session_id))
                if self.desktop_refs is not None
                else None
            ),
            last_calc_result_getter=(
                (
                    lambda: None
                    if self.desktop_refs is None or self.desktop_refs.expired()
                    else self.desktop_refs.last_calc_result
                )
                if self.desktop_refs is not None
                else None
            ),
        )
        from jarvis_audio_contracts.response_style import ResponseStylePolicy
        from jarvis_core.ai.ai_request_context import AiRequestContextBuilder
        from jarvis_core.ai.model_router import ModelRouter
        from jarvis_core.ai.tool_capability_context import ToolCapabilityContextBuilder
        from jarvis_core.diagnostics.capability_errors import classify_tool_result

        style_policy = ResponseStylePolicy()
        model_router = ModelRouter(self.ai.catalog) if self.ai is not None else None

        def _capability_text(*, profile_id: str = "conversation-fast") -> str:
            try:
                return ToolCapabilityContextBuilder.from_app(self).build_text(profile_id=profile_id)
            except Exception:
                return ""

        def _session_turns(sid: str) -> str:
            if self.ai is None:
                return ""
            try:
                return self.ai._format_session_turns(sid) or ""
            except Exception:
                return ""

        context_builder = AiRequestContextBuilder(
            memory=self.memory,
            browser=getattr(self, "browser", None),
            code_graph=getattr(self, "code_graph", None),
            vision=getattr(self, "vision", None),
            persona=self.persona,
            capability_text_fn=_capability_text,
            session_turns_fn=_session_turns,
        )
        last_routing: dict[str, Any] = {}
        last_context: dict[str, Any] = {}

        async def _resolve_volume_args(arguments: dict[str, Any]) -> dict[str, Any]:
            """Support absolute level or relative delta via get+set."""
            if "level" in arguments and arguments.get("relative") is None:
                return {"level": int(arguments["level"])}
            relative = arguments.get("relative")
            delta = int(arguments.get("delta") or 10)
            current = 50
            try:
                from jarvis_contracts.enums import RiskLevel

                got = await self.submit_tool(
                    session_id,
                    tool_id="audio.volume.get",
                    arguments={},
                    expected_risk=RiskLevel.L0
                    if hasattr(RiskLevel, "L0")
                    else RiskLevel.L1,
                )
                payload = getattr(got, "result", None) or {}
                if isinstance(payload, dict) and payload.get("level") is not None:
                    current = int(payload["level"])
            except Exception:
                pass
            if relative == "down":
                level = max(0, current - delta)
            else:
                level = min(100, current + delta)
            return {"level": level}

        async def _run_learned_skill(skill: Any) -> dict[str, Any]:
            from jarvis_contracts.enums import RiskLevel

            async def _submit(sid: str, **kwargs):
                return await self.submit_tool(sid, **kwargs)

            async def _resolve_window_id(app_id: str, *, open_if_missing: bool = True) -> str | None:
                if self.windows is None:
                    return None
                listed = await self.windows.list_windows({})
                candidates = [w for w in (listed.get("windows") or []) if w.get("executable_id") == app_id]
                candidates.sort(
                    key=lambda w: (
                        0 if (w.get("class_name") or "") == "ApplicationFrameWindow" else 1,
                        0 if w.get("foreground") else 1,
                    )
                )
                if candidates:
                    return candidates[0].get("window_id")
                if not open_if_missing:
                    return None
                risk_map = getattr(self.registry, "risk_map", lambda: {})()
                opened = await self.submit_tool(
                    session_id,
                    tool_id="app.open",
                    arguments={"executable_id": app_id},
                    expected_risk=risk_map.get("app.open") or RiskLevel.L1,
                )
                payload = getattr(opened, "result", None) or {}
                if isinstance(payload, dict):
                    return payload.get("window_id")
                return None

            self.learning.executor.resolve_window_id = _resolve_window_id
            receipt, paused = await self.learning.executor.run(
                skill,
                session_id=session_id,
                submit_tool=_submit,
            )
            if paused is not None:
                self.learning.pending_skill_execution = paused
                if audio is not None:
                    audio.pending_confirmation_action = {
                        "action_id": paused.get("action_id"),
                        "tool_id": paused.get("tool_id"),
                        "arguments": paused.get("arguments") or {},
                        "confirmation_id": paused.get("confirmation_id"),
                        "challenge": paused.get("challenge"),
                        "expected_risk": paused.get("expected_risk") or RiskLevel.L2.value,
                        "skill_resume": True,
                    }
            speak = self.learning.executor.speak_summary(receipt, skill)
            last_routing.clear()
            last_routing.update(
                {
                    "intent": "LEARNED",
                    "route": "learned_skill",
                    "skill_id": skill.skill_id,
                    "confidence": 1.0,
                    "tool_result_status": receipt.result,
                    "reason_code": "learned_skill_exec",
                    "steps_completed": receipt.steps_completed,
                    "steps_failed": receipt.steps_failed,
                }
            )
            return {
                "status": receipt.result,
                "route": "learned_skill",
                "intent": "LEARNED",
                "skill_id": skill.skill_id,
                "speak_text": speak,
                "receipt": receipt.model_dump(mode="json"),
                "reason_code": "learned_skill_exec",
            }

        async def _intent_handler(transcript: str) -> dict | None:
            from jarvis_audio.post_stt import salvage_transcript

            transcript_raw = transcript or ""
            transcript = salvage_transcript(transcript_raw)
            if self.learning is not None:
                try:
                    transcript = self.learning.vocabulary.normalize_transcript(transcript)
                except Exception:
                    pass
            # Phase 11: learning/teach/correction before built-in+AI (still after safety
            # because STOP/SLEEP are handled next via router when learning returns None).
            if self.learning is not None:
                learning_hit = self.learning.handle_turn(
                    transcript,
                    last_routing=dict(last_routing),
                    conversation_session_id=session_id,
                    authority_ok=True,
                )
                if learning_hit is not None:
                    last_routing.clear()
                    last_routing.update(
                        {
                            "intent": learning_hit.get("intent") or "LEARNING",
                            "route": learning_hit.get("route") or "learning",
                            "reason_code": learning_hit.get("intent") or "learning",
                            "confidence": 1.0,
                        }
                    )
                    return {
                        "status": "completed",
                        "route": learning_hit.get("route") or "learning",
                        "intent": learning_hit.get("intent") or "LEARNING",
                        "speak_text": learning_hit.get("speak_text") or "De acuerdo.",
                        "reason_code": str(learning_hit.get("intent") or "learning"),
                        **{k: v for k, v in learning_hit.items() if k not in {"speak_text"}},
                    }

            routed = router.route(transcript)
            intent_val = getattr(routed.intent, "value", str(routed.intent))
            last_routing.clear()
            last_routing.update(
                {
                    "intent": intent_val,
                    "route": routed.route,
                    "confidence": routed.confidence,
                    "tool_id": routed.tool_id,
                    "skill_id": routed.skill_id,
                    "needs_ai": routed.needs_ai,
                    "ambiguity": routed.ambiguity,
                    "reason_code": routed.reason_code,
                    "style_class": routed.style_class,
                    "transcript": transcript,
                    "transcript_raw": transcript_raw if transcript_raw != transcript else None,
                }
            )
            if routed.route in {"sleep", "stop"}:
                if routed.route == "stop" and routed.tool_id:
                    try:
                        from jarvis_contracts.enums import RiskLevel

                        await self.submit_tool(
                            session_id,
                            tool_id=routed.tool_id,
                            arguments=routed.arguments or {},
                            expected_risk=RiskLevel.L1,
                        )
                    except Exception:
                        pass
                speak = routed.speak or style_policy.acknowledge(
                    style_policy.choose_class(style_class=routed.style_class)
                )
                return {
                    "status": "local_" + routed.route,
                    "route": routed.route,
                    "intent": intent_val,
                    "speak_text": speak,
                    "reason_code": routed.reason_code,
                }

            if routed.route == "learned_skill":
                if routed.ambiguity:
                    return {
                        "status": "ambiguous",
                        "route": "learned_skill",
                        "intent": intent_val,
                        "speak_text": routed.speak or "¿A cuál te refieres?",
                        "reason_code": routed.reason_code,
                    }
                skill = None
                if self.learning is not None and routed.skill_id:
                    skill = self.learning.repository.get(routed.skill_id)
                if skill is None:
                    return None
                return await _run_learned_skill(skill)

            if routed.route == "desktop_plan":
                from jarvis_windows_contracts.errors import WindowsErrorCode

                plan = None
                if self.desktop_planner is not None and routed.plan_id:
                    plan = self.desktop_planner.get(routed.plan_id)
                if plan is None and routed.desktop_plan:
                    return {
                        "status": "failed",
                        "route": "desktop_plan",
                        "speak_text": "No pude recuperar el plan.",
                        "reason_code": "desktop_plan_missing",
                    }
                if plan is not None and plan.status == "rejected":
                    return {
                        "status": "failed",
                        "route": "desktop_plan",
                        "speak_text": "Esa secuencia es demasiado compleja.",
                        "reason_code": WindowsErrorCode.DESKTOP_PLAN_TOO_COMPLEX.value,
                        "plan": plan.to_dict(),
                    }
                if plan is None:
                    return {
                        "status": "failed",
                        "route": "desktop_plan",
                        "speak_text": "No pude recuperar el plan.",
                        "reason_code": "desktop_plan_missing",
                    }
                outcome = await self.execute_desktop_plan(session_id, plan)
                last_routing["tool_result_status"] = outcome.get("status")
                last_routing["plan_id"] = plan.plan_id
                return outcome

            # Local spoken replies without a tool (e.g. greetings)
            if routed.route == "fast_path" and not routed.tool_id and routed.speak:
                speak = routed.speak
                style_cls = style_policy.choose_class(style_class=routed.style_class)
                last_routing["tool_result_status"] = "completed"
                last_routing["capability_status"] = "SUPPORTED"
                return {
                    "status": "completed",
                    "route": "fast_path",
                    "intent": intent_val,
                    "speak_text": speak,
                    "tool_result_status": "completed",
                    "capability_status": "SUPPORTED",
                    "reason_code": routed.reason_code,
                    "style_class": style_cls.value if hasattr(style_cls, "value") else str(style_cls),
                }

            if routed.route != "fast_path" or not routed.tool_id:
                return None
            if routed.reason_code == "AMBIGUOUS_DESKTOP_REFERENCE":
                return {
                    "status": "ambiguous",
                    "route": "fast_path",
                    "intent": intent_val,
                    "speak_text": routed.speak or "¿A cuál te refieres?",
                    "reason_code": routed.reason_code,
                    "error_code": "AMBIGUOUS_DESKTOP_REFERENCE",
                }
            if routed.confidence < router.confidence_threshold:
                last_routing["reason_code"] = "low_confidence_ai_fallback"
                return None
            from jarvis_contracts.enums import RiskLevel

            risk_map = getattr(self.registry, "risk_map", lambda: {})()
            risk = risk_map.get(routed.tool_id) or RiskLevel.L1
            args = dict(routed.arguments or {})
            if routed.tool_id == "audio.volume.set" and args.get("relative"):
                args = await _resolve_volume_args(args)
            if routed.tool_id == "vision.inspect":
                args["session_id"] = session_id
                # Drop nullish keys
                args = {k: v for k, v in args.items() if v is not None}

            trace = getattr(audio, "current_trace", None)
            if trace is not None:
                trace.mark("action_started")
            result = await self.submit_tool(
                session_id,
                tool_id=routed.tool_id,
                arguments=args,
                expected_risk=risk,
            )
            if trace is not None:
                trace.mark("action_verified")
            status_val = getattr(getattr(result, "status", None), "value", str(getattr(result, "status", "")))
            payload = getattr(result, "result", None) or {}
            if not isinstance(payload, dict):
                payload = {}
            err_code = getattr(result, "error_code", None)
            cap_code, speak_err = classify_tool_result(
                tool_id=routed.tool_id,
                status=status_val,
                error_code=err_code,
                result_payload=payload if isinstance(payload, dict) else {},
            )
            style_cls = style_policy.choose_class(style_class=routed.style_class, intent=routed.tool_id)
            speak = routed.speak or style_policy.acknowledge(style_cls)
            if status_val == "confirmation_required":
                challenge = getattr(result, "challenge", None) or "confirmar"
                speak = f"Necesito confirmación. Di exactamente: {challenge}. O di cancelar."
            elif status_val == "policy_denied":
                speak = speak_err
            elif status_val not in {"completed", "partial"}:
                speak = speak_err
            elif routed.tool_id == "vision.inspect":
                # Broker wraps tool body; prefer UIA structural answer for short TTS.
                body = payload if payload.get("ok") is not None or payload.get("answer") else payload.get("result") or payload
                if not isinstance(body, dict):
                    body = payload
                if body.get("ok") is False:
                    err = str(body.get("error") or "")
                    msg = str(body.get("message") or "No pude inspeccionar esa ventana.")
                    # Never speak raw Python/COM exception strings.
                    if "has no attribute" in msg or msg.startswith("module "):
                        msg = "Falló la captura de pantalla de esa ventana."
                    if "CAPABILITY_UNKNOWN" in err or "VISION_CAPABILITY" in err:
                        speak = (
                            "No puedo describir la imagen: la visión del modelo no está verificada. "
                            "Puedo leer texto de la UI por accesibilidad, pero no el contenido del video."
                        )
                    elif "SENSITIVE" in err:
                        speak = "Esa ventana está bloqueada por política de privacidad."
                    elif "PrintWindow" in msg or "CAPTURE" in err:
                        speak = "No pude capturar esa ventana. ¿Está YouTube en primer plano?"
                    else:
                        speak = msg[:400]
                elif body.get("answer"):
                    speak = str(body["answer"])
                elif isinstance(body.get("observation"), dict) and body["observation"].get("summary"):
                    speak = str(body["observation"]["summary"])[:420]
                elif body.get("observation") or body.get("analysis") or body.get("summary"):
                    blob = body.get("observation") or body.get("analysis") or body.get("summary")
                    if isinstance(blob, dict):
                        speak = str(blob.get("summary") or blob.get("text") or blob)[:420]
                    else:
                        speak = str(blob)[:420]
                elif body.get("structural") and body.get("uia_summary"):
                    speak = "Inspeccioné la ventana por UIA, pero no extraje una lista clara."
                elif body.get("error") == "UIA_SUFFICIENT" and body.get("answer"):
                    speak = str(body["answer"])
                else:
                    purpose_l = str(args.get("purpose") or "").lower()
                    if any(k in purpose_l for k in ("miniatura", "cómo se ve", "como se ve", "thumbnail")):
                        speak = (
                            "Capturé la ventana, pero no obtuve una descripción usable de la imagen. "
                            "Pon YouTube en primer plano e inténtalo de nuevo."
                        )
                    else:
                        speak = "Inspeccioné la ventana. No extraje nombres de archivo legibles por UIA."
            elif routed.tool_id in {"window.active", "window.list", "obsidian.search", "audio.volume.get", "system.get_status"}:
                if routed.tool_id == "window.active":
                    title = (payload.get("window") or payload).get("title") if isinstance(payload, dict) else None
                    if title:
                        speak = f"Ventana activa: {title}."
                elif routed.tool_id == "audio.volume.get":
                    level = payload.get("level") if isinstance(payload, dict) else None
                    if level is not None:
                        speak = f"Volumen al {level} por ciento."
                elif routed.tool_id == "audio.volume.set":
                    speak = f"Volumen al {args.get('level')} por ciento."
                elif routed.tool_id == "window.list":
                    windows = payload.get("windows") if isinstance(payload, dict) else None
                    n = len(windows) if isinstance(windows, list) else payload.get("count")
                    if n is not None:
                        speak = f"Hay {n} ventanas."
                elif routed.tool_id == "system.get_status":
                    speak = "Runtime listo."
                elif routed.tool_id == "obsidian.search":
                    hits = payload.get("results") or payload.get("hits") or []
                    speak = f"Encontré {len(hits)} notas." if isinstance(hits, list) else "Búsqueda lista."
            # Teach-by-demonstration: record canonical action after successful execution
            if (
                self.learning is not None
                and self.learning.teach.is_active()
                and status_val == "completed"
                and routed.tool_id
            ):
                self.learning.teach.record_canonical_action(routed.tool_id, args)
            last_routing["tool_result_status"] = status_val
            last_routing["capability_status"] = cap_code
            return {
                "status": status_val,
                "route": "fast_path",
                "intent": intent_val,
                "tool_id": routed.tool_id,
                "speak_text": speak,
                "tool_result_status": status_val,
                "capability_status": cap_code,
                "reason_code": routed.reason_code,
            }

        audio.intent_handler = _intent_handler

        async def _confirm_executor(pending: dict[str, Any], decision: str) -> dict[str, Any]:
            if decision != "accept":
                return {"status": "rejected", "speak_text": "Cancelado."}
            from jarvis_contracts.enums import RiskLevel as RL

            raw_risk = pending.get("expected_risk") or RL.L2.value
            try:
                risk = RL(raw_risk) if not isinstance(raw_risk, RL) else raw_risk
            except Exception:
                risk = RL.L2
            result = await self.submit_tool(
                session_id,
                tool_id=pending["tool_id"],
                arguments=pending.get("arguments") or {},
                expected_risk=risk,
                confirmation_id=pending.get("confirmation_id"),
                user_challenge=pending.get("challenge") or "confirmar",
                action_id=pending.get("action_id"),
            )
            status_val = getattr(getattr(result, "status", None), "value", str(getattr(result, "status", "")))
            if status_val in {"completed", "partial"}:
                return {"status": status_val, "tool_result_status": status_val, "speak_text": "Hecho."}
            cap_code, speak_err = classify_tool_result(
                tool_id=pending.get("tool_id"),
                status=status_val,
                error_code=getattr(result, "error_code", None),
                result_payload=getattr(result, "result", None) or {},
            )
            return {
                "status": status_val,
                "tool_result_status": status_val,
                "capability_status": cap_code,
                "speak_text": speak_err or "No pude completar la confirmación.",
            }

        audio.confirm_executor = _confirm_executor

        if self.ai is not None:
            audio.ai_orchestrator = self.ai

            async def _cancel_generation() -> None:
                eid = getattr(self.ai, "active_execution_id", None)
                if eid and hasattr(self.ai, "cancel"):
                    await self.ai.cancel(eid)

            audio.cancel_generation = _cancel_generation

        if self.ai is not None:
            from jarvis_audio_contracts.models import SpeechRequest
            from jarvis_audio_contracts.speakable import for_speech
            from jarvis_audio_contracts.speech_formatter import SpeechFormatter
            from jarvis_audio_contracts.tts_queue import TtsQueue
            from jarvis_contracts.ids import new_id as _new_id

            stream_tts = os.environ.get("JARVIS_TTS_STREAM", "").strip().lower() in {"1", "true", "yes"}
            stream_formatter = SpeechFormatter()
            spoken_prefix = {"text": ""}
            stream_queue_holder: dict[str, Any] = {"queue": None}

            async def _on_delta(execution_id: str, full_text: str, is_final: bool) -> None:
                if not stream_tts:
                    return
                chunks = stream_formatter.finalize(full_text) if is_final else stream_formatter.feed(full_text)
                q: TtsQueue | None = stream_queue_holder.get("queue")
                if q is None:
                    async def _on_first() -> None:
                        tr = getattr(audio, "current_trace", None)
                        if tr is not None and not tr.has("tts_first_audio"):
                            tr.mark("tts_first_audio")
                        if tr is not None and not tr.has("first_tts_chunk_ready"):
                            tr.mark("first_tts_chunk_ready")

                    q = TtsQueue(
                        speech=audio.speech,
                        session_id=session_id,
                        rate=speech_rate,
                        on_first_audio=_on_first,
                    )
                    stream_queue_holder["queue"] = q
                    audio.active_tts_queue = q

                    async def _runner() -> None:
                        await q.run()

                    stream_queue_holder["task"] = asyncio.create_task(_runner())
                for chunk in chunks:
                    cleaned = for_speech(chunk) or chunk
                    if not cleaned:
                        continue
                    q.enqueue(cleaned)
                    spoken_prefix["text"] += cleaned + " "
                    self.ai._streamed_speech = True
                if is_final and q is not None:
                    q.close()
                    task = stream_queue_holder.get("task")
                    if task is not None:
                        try:
                            await task
                        except Exception:
                            pass
                    stream_queue_holder["queue"] = None
                    stream_queue_holder["task"] = None

            if stream_tts:
                self.ai.on_response_delta = _on_delta
                self.ai._streamed_speech = False

            async def _ai_ask(prompt: str) -> dict:
                decision = router.route(prompt)
                profile_override = os.environ.get("JARVIS_AI_PROFILE") or None
                if model_router is not None:
                    profile_id, _ = model_router.resolve(decision, profile_override=profile_override)
                else:
                    profile_id = profile_override or "conversation-fast"
                assembled = await context_builder.build(
                    prompt=prompt,
                    decision=decision,
                    session_id=session_id,
                    project_id=os.environ.get("JARVIS_PROJECT_ID"),
                    profile_id=profile_id,
                )
                last_context.clear()
                last_context.update(
                    {
                        "included": list(assembled.included),
                        "budgets": dict(assembled.budgets),
                        "intent": getattr(decision.intent, "value", str(decision.intent)),
                        "notes": list(assembled.notes),
                    }
                )
                context_pack = assembled.memory_pack
                if context_pack is not None and not isinstance(context_pack, ContextPack):
                    try:
                        context_pack = ContextPack.model_validate(context_pack)
                    except Exception:
                        context_pack = None
                last_routing["profile_id"] = profile_id
                last_routing["needs_ai"] = True
                if stream_tts:
                    stream_formatter.reset()
                    self.ai._streamed_speech = False
                    stream_queue_holder["queue"] = None
                style_hint = style_policy.prompt_hint(
                    style_policy.choose_class(style_class=decision.style_class)
                )
                enriched = f"{prompt}\n\n[{style_hint}]" if style_hint else prompt
                # Bridge first-token mark into the active voice LatencyTrace.
                def _mark_first_token() -> None:
                    tr = getattr(audio, "current_trace", None)
                    if tr is not None and not tr.has("ai_first_token"):
                        tr.mark("ai_first_token")
                        if not tr.has("cursor_first_token"):
                            tr.mark("cursor_first_token")

                self.ai.on_first_token = _mark_first_token
                return await self.ai.ask(
                    session_id=session_id,
                    state_machine=sm,
                    prompt=enriched,
                    profile_id=profile_id,
                    context_pack=context_pack,
                    graph_context_pack=assembled.graph_pack,
                    web_context_pack=assembled.web_pack,
                    visual_context_pack=assembled.visual_pack,
                    project_id=os.environ.get("JARVIS_PROJECT_ID"),
                    code_graph=getattr(self, "code_graph", None),
                    capability_text=assembled.capability_text,
                    conversation_block=assembled.session_block,
                )

            audio.ai_ask = _ai_ask

        wake = build_wake_backend(os.environ.get("JARVIS_WAKE_MODE", "push_to_talk"))
        followup_s = int(os.environ.get("JARVIS_CONVERSATION_FOLLOWUP_TIMEOUT_SECONDS", "45"))
        idle_s = int(
            os.environ.get(
                "JARVIS_CONVERSATION_IDLE_SLEEP_SECONDS",
                os.environ.get("JARVIS_CONVERSATION_IDLE_MS", "90000"),
            )
        )
        # Accept legacy ms value (>1000) as milliseconds.
        if idle_s > 1000:
            idle_s = idle_s // 1000
        conversation = ConversationSession(
            session_id=session_id,
            state_machine=sm,
            audio=audio,
            wake=wake,
            followup_timeout_seconds=followup_s,
            idle_sleep_seconds=idle_s,
            db=self.db,
        )
        conversation.last_routing = last_routing
        conversation.last_context = last_context

        # Stage 1 multi-model: wire dispatcher onto ConversationSession (text path).
        # Default CURRENT preserves existing PTT/intent_handler behavior; run_text_turn
        # uses MultiModelDispatcher. Backends never receive broker/windows/browser.
        try:
            from jarvis_ai_contracts.persona_profile import PersonaProfile
            from jarvis_contracts.config import ConversationBackendKind
            from jarvis_core.ai.conversation_context_builder import ConversationContextBuilder
            from jarvis_core.ai.deep import build_deep_backend
            from jarvis_core.ai.multi_model import MultiModelDispatcher
            from jarvis_core.ai.realtime import build_realtime_backend
            from jarvis_core.memory.episodic import InMemoryEpisodicJournal

            backend_kind = getattr(
                self.config, "conversation_backend", ConversationBackendKind.CURRENT
            )
            persona_profile = PersonaProfile.from_persona(self.persona)
            mm_model_router = model_router
            if mm_model_router is None:
                catalog = getattr(self.ai, "catalog", None) if self.ai is not None else None
                mm_model_router = ModelRouter(catalog)

            def _capability_small() -> str:
                try:
                    return (_capability_text(profile_id="conversation-fast") or "")[:800]
                except Exception:
                    return ""

            mm_context = ConversationContextBuilder(
                capability_text_fn=_capability_text,
                capability_small_fn=_capability_small,
                ai_request_builder=context_builder,
            )
            realtime_backend = build_realtime_backend(
                backend_kind,
                ai_ask=getattr(audio, "ai_ask", None),
                environment=getattr(self.config, "environment", None),
            )
            # Stage 1: deep DelegatedTask path is always Fake (no Cursor network required).
            deep_backend = build_deep_backend(fake=True, orchestrator=None)

            async def _submit_for_mm(sid: str, **kwargs: Any) -> Any:
                return await self.submit_tool(sid, **kwargs)

            def _risk_map() -> dict[str, Any]:
                fn = getattr(self.registry, "risk_map", None)
                if callable(fn):
                    try:
                        return fn() or {}
                    except Exception:
                        return {}
                return {}

            dispatcher = MultiModelDispatcher(
                intent_router=router,
                model_router=mm_model_router,
                context_builder=mm_context,
                persona_profile=persona_profile,
                realtime_backend=realtime_backend,
                deep_backend=deep_backend,
                submit_tool=_submit_for_mm,
                intent_handler=_intent_handler,
                session=conversation,
                risk_map_fn=_risk_map,
            )
            conversation.multi_model_handler = dispatcher.handle_text_turn
            conversation.episodic_journal = InMemoryEpisodicJournal()  # type: ignore[attr-defined]
            # Stash for diagnostics / tests (not a second runtime).
            conversation._multi_model = {  # type: ignore[attr-defined]
                "dispatcher": dispatcher,
                "backend_kind": getattr(backend_kind, "value", str(backend_kind)),
                "persona_profile": persona_profile,
                "realtime_backend": realtime_backend,
                "deep_backend": deep_backend,
            }
        except Exception:
            # Never break production session creation if multi-model wiring fails.
            conversation.multi_model_handler = None
            logging.getLogger("jarvis").exception("multi-model wiring failed")
            from jarvis_contracts.config import Environment as _Env

            env = getattr(self.config, "environment", None)
            if env in {_Env.DEVELOPMENT, _Env.TEST}:
                raise

        self.db.create_session(session_id, hash_token(token), state=AssistantState.IDLE.value)
        runtime = SessionRuntime(
            session_id=session_id,
            token=token,
            state_machine=sm,
            broker=broker,
            audio=audio,
            conversation=conversation,
        )
        self.sessions[session_id] = runtime
        return runtime

    def _live_io(self, runtime: SessionRuntime) -> tuple[Any, Any]:
        from jarvis_audio.fakes import FakeRealtimePcmPlaybackSink, FakeRealtimePcmSource
        from jarvis_audio.realtime_io import CaptureRealtimePcmSource, SoundDevicePcmPlaybackSink, resolve_output_device

        force_fake = os.environ.get("JARVIS_AUDIO_MODE", "").lower() == "fake" or bool(
            os.environ.get("PYTEST_CURRENT_TEST")
        )
        services = self.audio_services or {}
        if force_fake or services.get("mode") == "fake":
            return FakeRealtimePcmSource(hold_open=True), FakeRealtimePcmPlaybackSink()
        capture = services.get("capture")
        devices = services.get("devices")
        if capture is None:
            raise RuntimeError("microphone unavailable")
        source = CaptureRealtimePcmSource(capture=capture, devices=devices)
        out = resolve_output_device(devices) if devices is not None else None
        if out is None:
            raise RuntimeError("speaker unavailable")
        sink = SoundDevicePcmPlaybackSink(device=out)
        return source, sink

    async def execute_desktop_plan(self, session_id: str, plan: Any) -> dict[str, Any]:
        from jarvis_contracts.enums import RiskLevel as RL

        risk_map = getattr(self.registry, "risk_map", lambda: {})()

        async def _submit(sid: str, **kwargs: Any) -> Any:
            return await self.submit_tool(sid, **kwargs)

        async def _resolve_window_id(app_id: str | None, *, open_if_missing: bool = True) -> str | None:
            if not app_id or self.windows is None:
                return None
            listed = await self.windows.list_windows({"name_contains": None})
            candidates = [
                w for w in (listed.get("windows") or []) if w.get("executable_id") == app_id
            ]
            candidates.sort(
                key=lambda w: (
                    0 if (w.get("class_name") or "") == "ApplicationFrameWindow" else 1,
                    0 if w.get("foreground") else 1,
                )
            )
            if candidates:
                return candidates[0].get("window_id")
            if not open_if_missing:
                return None
            opened = await self.submit_tool(
                session_id,
                tool_id="app.open",
                arguments={"executable_id": app_id},
                expected_risk=risk_map.get("app.open") or RL.L1,
            )
            payload = getattr(opened, "result", None) or {}
            if isinstance(payload, dict) and payload.get("window_id"):
                if self.desktop_refs is not None:
                    self.desktop_refs.remember_window(payload["window_id"], app_id)
                return payload["window_id"]
            return None

        assert self.desktop_planner is not None
        outcome = await self.desktop_planner.execute(
            plan,
            session_id=session_id,
            submit_tool=_submit,
            resolve_window_id=_resolve_window_id,
            risk_map=risk_map,
        )
        if (
            self.desktop_refs is not None
            and outcome.get("status") == "completed"
            and outcome.get("result_value")
        ):
            self.desktop_refs.remember_calc_result(
                str(outcome["result_value"]),
                expression=outcome.get("expression"),
            )
        return outcome

    async def run_desktop_utterance(self, session_id: str, text: str) -> dict[str, Any] | None:
        if self.desktop_planner is None:
            return None
        plan = self.desktop_planner.try_plan(text)
        if plan is None:
            return None
        return await self.execute_desktop_plan(session_id, plan)

    async def start_live_voice(self, session_id: str) -> dict[str, Any]:
        from jarvis_contracts.config import ConversationBackendKind
        from jarvis_core.ai.realtime.voice_session import start_live_voice_session

        runtime = self.sessions[session_id]
        conv = runtime.conversation
        assert conv is not None
        backend_kind = str((getattr(conv, "_multi_model", None) or {}).get("backend_kind") or "")
        if backend_kind != ConversationBackendKind.GEMINI_LIVE.value:
            raise RuntimeError("live voice requires gemini_live backend")
        existing = getattr(conv, "_live_voice_session", None)
        if existing is not None and getattr(existing, "is_active", False):
            return existing.status()
        harness = getattr(conv, "_live_audio_harness", None)
        if harness is not None:
            raise RuntimeError("LIVE_DIAGNOSTIC_HARNESS_ACTIVE")
        source, sink = self._live_io(runtime)
        speech = getattr(runtime.audio, "speech", None)

        async def _desktop_utterance(text: str) -> dict[str, Any] | None:
            return await self.run_desktop_utterance(session_id, text)

        session = await start_live_voice_session(
            runtime=runtime,
            source=source,
            sink=sink,
            speech=speech,
            desktop_utterance=_desktop_utterance,
        )
        return session.status()

    async def stop_live_voice(self, session_id: str) -> dict[str, Any]:
        runtime = self.sessions[session_id]
        conv = runtime.conversation
        session = getattr(conv, "_live_voice_session", None) if conv is not None else None
        if session is None:
            return {"status": "idle"}
        return await session.stop(reason="api_stop")

    def get_session(self, session_id: str) -> SessionRuntime | None:
        return self.sessions.get(session_id)

    def verify_token(self, session_id: str, token: str) -> bool:
        row = self.db.get_session(session_id)
        if not row:
            return False
        return row["token_hash"] == hash_token(token)

    async def submit_tool(
        self,
        session_id: str,
        *,
        tool_id: str,
        arguments: dict,
        expected_risk: RiskLevel,
        requester: Requester = Requester.USER,
        confirmation_id: str | None = None,
        user_challenge: str | None = None,
        action_id: str | None = None,
        deadline_ms: int = 30_000,
        dry_run: bool = False,
        idempotency_key: str | None = None,
    ) -> ToolResult:
        runtime = self.sessions[session_id]
        confirmation = None
        if confirmation_id is not None:
            confirmation = ConfirmationBinding(
                confirmation_id=confirmation_id,
                argument_hash=argument_hash(arguments),
            )
        request = ToolRequest(
            session_id=session_id,
            tool_id=tool_id,
            arguments=arguments,
            expected_risk=expected_risk,
            requester=requester,
            confirmation=confirmation,
            deadline_ms=deadline_ms,
            dry_run=dry_run,
            idempotency_key=idempotency_key,
            action_id=action_id or new_id("act"),
            correlation_id=new_id("req"),
        )
        if action_id:
            request.action_id = action_id
        self.db.insert_request(request)
        self.pending_requests[request.action_id] = request
        result = await runtime.broker.execute(request, user_challenge=user_challenge)
        self.db.update_session_state(session_id, runtime.state_machine.state.value)
        if result.confirmation_id:
            self.db.insert_confirmation(
                confirmation_id=result.confirmation_id,
                action_id=request.action_id,
                session_id=session_id,
                tool_id=tool_id,
                argument_hash=argument_hash(arguments),
                challenge=result.challenge or "",
                expires_at=result.expires_at.isoformat() if result.expires_at else "",
            )
            if runtime.audio is not None:
                runtime.audio.pending_confirmation_action = {
                    "action_id": request.action_id,
                    "tool_id": tool_id,
                    "arguments": arguments,
                    "confirmation_id": result.confirmation_id,
                    "challenge": result.challenge,
                    "expected_risk": expected_risk.value,
                }
        return result

def _raise_if_denied(policy: Any, url: str) -> None:
    from jarvis_browser_contracts.errors import BrowserError

    decision = policy.evaluate(url)
    if not decision.allowed:
        raise BrowserError(decision.code, decision.message)


def utc_now_iso_safe() -> str:
    from datetime import datetime, timezone

    return datetime.now(timezone.utc).isoformat()
