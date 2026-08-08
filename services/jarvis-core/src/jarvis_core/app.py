from __future__ import annotations

import hashlib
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

    @classmethod
    def create(cls, root: Path | None = None, config: JarvisRuntimeConfig | None = None) -> AppContext:
        root = root or Path(__file__).resolve().parents[4]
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
        ctx.ai = ctx._build_ai()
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
        orch = AiOrchestrator(root=self.root, bus=self.bus, adapter=client, db=self.db)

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

    def create_session(self) -> SessionRuntime:
        from jarvis_audio.pipeline.engine import AudioPipeline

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
        )
        if self.ai is not None:

            async def _ai_ask(prompt: str) -> dict:
                return await self.ai.ask(
                    session_id=session_id,
                    state_machine=sm,
                    prompt=prompt,
                    profile_id=os.environ.get("JARVIS_AI_PROFILE", "general-assistant"),
                )

            audio.ai_ask = _ai_ask

        self.db.create_session(session_id, hash_token(token), state=AssistantState.IDLE.value)
        runtime = SessionRuntime(
            session_id=session_id,
            token=token,
            state_machine=sm,
            broker=broker,
            audio=audio,
        )
        self.sessions[session_id] = runtime
        return runtime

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
