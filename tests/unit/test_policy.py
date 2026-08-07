from __future__ import annotations

from datetime import timedelta

import pytest

from jarvis_contracts.enums import AssistantState, PolicyVerdict, Requester, RiskLevel
from jarvis_contracts.hashing import argument_hash
from jarvis_contracts.ids import new_id
from jarvis_contracts.models import ConfirmationBinding, ToolRequest
from jarvis_policy.confirmations import ConfirmationStore
from jarvis_policy.engine import PolicyContext, PolicyEngine


def _req(tool_id: str, risk: RiskLevel, args: dict | None = None, **kwargs) -> ToolRequest:
    return ToolRequest(
        session_id="ses_1",
        tool_id=tool_id,
        arguments=args or {},
        expected_risk=risk,
        requester=Requester.USER,
        **kwargs,
    )


def test_unknown_tool_denied() -> None:
    engine = PolicyEngine()
    decision = engine.evaluate(
        _req("nope", RiskLevel.L0),
        PolicyContext(state=AssistantState.IDLE, tool_registry_risk={}),
    )
    assert decision.decision == PolicyVerdict.DENY
    assert decision.rule_id == "unknown_tool"


def test_l0_allowed() -> None:
    engine = PolicyEngine()
    decision = engine.evaluate(
        _req("diagnostics.echo", RiskLevel.L0),
        PolicyContext(
            state=AssistantState.IDLE,
            tool_registry_risk={"diagnostics.echo": RiskLevel.L0},
        ),
    )
    assert decision.decision == PolicyVerdict.ALLOW


def test_l2_requires_confirmation() -> None:
    engine = PolicyEngine()
    decision = engine.evaluate(
        _req("diagnostics.require_confirmation", RiskLevel.L2, {"payload": 1}),
        PolicyContext(
            state=AssistantState.IDLE,
            tool_registry_risk={"diagnostics.require_confirmation": RiskLevel.L2},
        ),
    )
    assert decision.decision == PolicyVerdict.REQUIRE_CONFIRMATION
    assert decision.requires_confirmation


def test_confirmation_binding_and_one_shot() -> None:
    store = ConfirmationStore(default_ttl_seconds=60)
    engine = PolicyEngine(confirmations=store)
    args = {"payload": "x"}
    req = _req("diagnostics.require_confirmation", RiskLevel.L2, args)
    record = store.create(req, challenge="confirmo diagnostics require_confirmation")
    bound = req.model_copy(
        update={
            "confirmation": ConfirmationBinding(
                confirmation_id=record.confirmation_id,
                argument_hash=argument_hash(args),
            )
        }
    )
    ctx = PolicyContext(
        state=AssistantState.WAITING_CONFIRMATION,
        tool_registry_risk={"diagnostics.require_confirmation": RiskLevel.L2},
    )
    decision = engine.evaluate(bound, ctx)
    assert decision.decision == PolicyVerdict.ALLOW
    ok, _ = engine.consume_confirmation(
        record.confirmation_id,
        bound,
        "confirmo diagnostics require_confirmation",
    )
    assert ok
    ok2, reason = engine.consume_confirmation(
        record.confirmation_id,
        bound,
        "confirmo diagnostics require_confirmation",
    )
    assert not ok2
    assert reason == "confirmation_already_used"


def test_argument_change_invalidates_confirmation() -> None:
    store = ConfirmationStore()
    req = _req("diagnostics.require_confirmation", RiskLevel.L2, {"payload": 1})
    record = store.create(req, challenge="confirmo diagnostics require_confirmation")
    changed = req.model_copy(
        update={
            "arguments": {"payload": 2},
            "confirmation": ConfirmationBinding(
                confirmation_id=record.confirmation_id,
                argument_hash=argument_hash({"payload": 1}),
            ),
        }
    )
    engine = PolicyEngine(confirmations=store)
    decision = engine.evaluate(
        changed,
        PolicyContext(
            state=AssistantState.IDLE,
            tool_registry_risk={"diagnostics.require_confirmation": RiskLevel.L2},
        ),
    )
    assert decision.decision == PolicyVerdict.DENY
    assert decision.rule_id == "argument_hash_mismatch"


def test_expired_confirmation() -> None:
    store = ConfirmationStore(default_ttl_seconds=0)
    req = _req("diagnostics.require_confirmation", RiskLevel.L2, {"payload": 1})
    record = store.create(req, challenge="confirmo diagnostics require_confirmation", ttl_seconds=0)
    # force expiry in the past
    record.expires_at = record.expires_at - timedelta(seconds=5)
    bound = req.model_copy(
        update={
            "confirmation": ConfirmationBinding(
                confirmation_id=record.confirmation_id,
                argument_hash=argument_hash({"payload": 1}),
            )
        }
    )
    engine = PolicyEngine(confirmations=store)
    decision = engine.evaluate(
        bound,
        PolicyContext(
            state=AssistantState.IDLE,
            tool_registry_risk={"diagnostics.require_confirmation": RiskLevel.L2},
        ),
    )
    assert decision.decision == PolicyVerdict.DENY
    assert decision.rule_id == "confirmation_expired"


def test_idempotency_conflict() -> None:
    engine = PolicyEngine()
    ctx = PolicyContext(
        state=AssistantState.IDLE,
        tool_registry_risk={"diagnostics.echo": RiskLevel.L0},
    )
    key = new_id("idem")
    d1 = engine.evaluate(_req("diagnostics.echo", RiskLevel.L0, {"message": "a"}, idempotency_key=key), ctx)
    assert d1.decision == PolicyVerdict.ALLOW
    d2 = engine.evaluate(_req("diagnostics.echo", RiskLevel.L0, {"message": "b"}, idempotency_key=key), ctx)
    assert d2.decision == PolicyVerdict.DENY
    assert d2.rule_id == "idempotency_conflict"
