from __future__ import annotations

from pathlib import Path

import pytest

from jarvis_core.app import AppContext
from jarvis_contracts.enums import RiskLevel, ToolResultStatus


@pytest.fixture
def ctx(tmp_path: Path) -> AppContext:
    # Redirect data into tmp by monkeypatching create paths via manual construction
    (tmp_path / "data" / "database").mkdir(parents=True)
    (tmp_path / "data" / "logs").mkdir(parents=True)
    from jarvis_audio.fakes import (
        EnergyVad,
        FakeCapture,
        FakeDeviceEnumerator,
        FakeModelManager,
        FakeSpeech,
        FakeTranscriber,
    )
    from jarvis_core.logging import configure_logging, redact
    from jarvis_core.persistence import AuditSink, Database
    from jarvis_events.bus import InMemoryEventBus
    from jarvis_policy.engine import PolicyEngine
    from jarvis_tool_sdk.diagnostics import build_diagnostic_registry

    db = Database(tmp_path / "data" / "database" / "test.sqlite3")
    db.migrate()
    bus = InMemoryEventBus()
    policy = PolicyEngine()
    registry = build_diagnostic_registry()
    audit = AuditSink(db, redact)
    bus.subscribe(None, lambda e: db.record_audit_event(e, redact(e.payload)))
    audio_services = {
        "devices": FakeDeviceEnumerator(),
        "capture": FakeCapture(),
        "vad": EnergyVad(),
        "transcriber": FakeTranscriber(),
        "speech": FakeSpeech(),
        "models": FakeModelManager(root=tmp_path / "data" / "models" / "whisper"),
        "mode": "fake",
    }
    context = AppContext(
        root=tmp_path,
        db=db,
        bus=bus,
        policy=policy,
        registry=registry,
        audit=audit,
        logger=configure_logging(tmp_path / "data" / "logs"),
        audio_services=audio_services,
    )
    return context


@pytest.mark.asyncio
async def test_sqlite_session_and_audit(ctx: AppContext) -> None:
    runtime = ctx.create_session()
    row = ctx.db.get_session(runtime.session_id)
    assert row is not None
    assert row["token_hash"]
    assert " " not in row["token_hash"]
    result = await ctx.submit_tool(
        runtime.session_id,
        tool_id="diagnostics.echo",
        arguments={"message": "db"},
        expected_risk=RiskLevel.L0,
    )
    assert result.status == ToolResultStatus.COMPLETED
    events = ctx.db.recent_audit(session_id=runtime.session_id)
    assert len(events) >= 1


@pytest.mark.asyncio
async def test_confirmation_e2e(ctx: AppContext) -> None:
    runtime = ctx.create_session()
    first = await ctx.submit_tool(
        runtime.session_id,
        tool_id="diagnostics.require_confirmation",
        arguments={"payload": 1},
        expected_risk=RiskLevel.L2,
        action_id="act_e2e_1",
    )
    assert first.status == ToolResultStatus.CONFIRMATION_REQUIRED
    second = await ctx.submit_tool(
        runtime.session_id,
        tool_id="diagnostics.require_confirmation",
        arguments={"payload": 1},
        expected_risk=RiskLevel.L2,
        action_id="act_e2e_1",
        confirmation_id=first.confirmation_id,
        user_challenge="confirmo diagnostics require_confirmation",
    )
    assert second.status == ToolResultStatus.COMPLETED


@pytest.mark.asyncio
async def test_cancel_e2e(ctx: AppContext) -> None:
    runtime = ctx.create_session()
    await runtime.state_machine.transition(runtime.state_machine.state.__class__.THINKING, reason="x")
    state = await runtime.state_machine.cancel()
    assert state.value == "CANCELLED"
