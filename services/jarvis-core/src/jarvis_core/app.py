from __future__ import annotations

import hashlib
import secrets
from dataclasses import dataclass, field
from pathlib import Path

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


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


@dataclass
class SessionRuntime:
    session_id: str
    token: str
    state_machine: StateMachine
    broker: ToolBroker


@dataclass
class AppContext:
    root: Path
    db: Database
    bus: InMemoryEventBus
    policy: PolicyEngine
    registry: object
    audit: AuditSink
    sessions: dict[str, SessionRuntime] = field(default_factory=dict)
    pending_requests: dict[str, ToolRequest] = field(default_factory=dict)
    logger: object = None

    @classmethod
    def create(cls, root: Path | None = None) -> AppContext:
        root = root or Path(__file__).resolve().parents[4]
        data_dir = root / "data"
        db_path = data_dir / "database" / "jarvis.sqlite3"
        log_dir = data_dir / "logs"
        logger = configure_logging(log_dir)
        db = Database(db_path)
        db.migrate()
        bus = InMemoryEventBus()
        policy = PolicyEngine()
        registry = build_diagnostic_registry()
        audit = AuditSink(db, redact)

        async def _persist_event(event: EventEnvelope) -> None:
            db.record_audit_event(event, redact(event.payload))

        bus.subscribe(None, _persist_event)

        ctx = cls(
            root=root,
            db=db,
            bus=bus,
            policy=policy,
            registry=registry,
            audit=audit,
            logger=logger,
        )
        return ctx

    def create_session(self) -> SessionRuntime:
        session_id = new_id("ses")
        token = secrets.token_urlsafe(24)
        sm = StateMachine(session_id=session_id, bus=self.bus)
        broker = ToolBroker(
            registry=self.registry,  # type: ignore[arg-type]
            policy=self.policy,
            bus=self.bus,
            state_machine=sm,
            audit_sink=self.audit,
        )
        self.db.create_session(session_id, hash_token(token), state=AssistantState.IDLE.value)
        runtime = SessionRuntime(session_id=session_id, token=token, state_machine=sm, broker=broker)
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
        # Preserve action_id continuity for confirmation retries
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
        return result
