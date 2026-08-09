from __future__ import annotations

from collections import defaultdict, deque
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any

from jarvis_contracts.config import ConfirmationTtlConfig
from jarvis_contracts.enums import AssistantState, PolicyVerdict, RiskLevel
from jarvis_contracts.hashing import argument_hash
from jarvis_contracts.models import PolicyDecision, ToolRequest
from jarvis_policy.confirmations import ConfirmationStore


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


@dataclass
class PolicyContext:
    state: AssistantState
    local_user: str = "local"
    tool_registry_risk: dict[str, RiskLevel] = field(default_factory=dict)
    rate_limit_per_minute: int = 120
    confirmation_channel: str = "visual"  # visual | voice
    base_tool_risk: RiskLevel | None = None
    manifest_risk: RiskLevel | None = None
    effective_risk: RiskLevel | None = None
    manifest_id: str | None = None
    manifest_version: int | None = None
    resolution_denial: str | None = None


def build_l2_challenge(tool_id: str, arguments: dict | None = None) -> str:
    """Speakable Spanish challenge for L2 (PERMISSIONS contextual confirmation)."""
    args = arguments or {}
    if tool_id == "diagnostics.require_confirmation":
        return "confirmar"
    if tool_id == "app.close_safe":
        exe = args.get("executable_id")
        target = args.get("target") if isinstance(args.get("target"), dict) else {}
        if not exe:
            exe = target.get("executable_id")
        exe = str(exe or "aplicacion").lower()
        names = {
            "calculator": "calculadora",
            "notepad": "bloc de notas",
            "explorer": "explorador",
            "cursor": "cursor",
        }
        return f"confirmo cerrar {names.get(exe, exe.replace('_', ' '))}"
    if tool_id in {"obsidian.note.upsert", "obsidian.note.append"}:
        return "confirmo guardar nota"
    if tool_id == "action.undo":
        return "confirmo deshacer"
    if tool_id == "ui.set_value":
        exe = str(args.get("executable_id") or args.get("application_id") or "").lower()
        names = {
            "notepad": "bloc de notas",
            "calculator": "calculadora",
        }
        if exe in names:
            return f"confirmo escribir en {names[exe]}"
        return "confirmo escribir texto"
    if tool_id in {"ui.invoke", "ui.select", "ui.toggle"}:
        exe = str(args.get("executable_id") or args.get("application_id") or "").lower()
        if exe == "notepad":
            return "confirmo accion en bloc de notas"
        if exe == "calculator":
            return "confirmo accion en calculadora"
    pretty = tool_id.replace(".", " ").replace("_", " ")
    return f"confirmo {pretty}"


@dataclass
class PolicyEngine:
    confirmations: ConfirmationStore = field(default_factory=ConfirmationStore)
    ttl: ConfirmationTtlConfig = field(default_factory=ConfirmationTtlConfig)
    _idempotency: dict[str, str] = field(default_factory=dict)
    _hits: dict[str, deque[datetime]] = field(default_factory=lambda: defaultdict(deque))

    def ttl_for_channel(self, channel: str) -> int:
        if channel == "voice":
            return self.ttl.voice_confirmation_ttl_seconds
        return self.ttl.visual_confirmation_ttl_seconds

    def evaluate(self, request: ToolRequest, context: PolicyContext) -> PolicyDecision:
        registered = context.tool_registry_risk.get(request.tool_id)
        if registered is None:
            return PolicyDecision(
                decision=PolicyVerdict.DENY,
                risk_level=request.expected_risk,
                rule_id="unknown_tool",
                reason=f"Tool '{request.tool_id}' is not registered",
                denied_capabilities=[request.tool_id],
            )

        # Registry risk always wins over model/requester declaration.
        risk = registered
        if context.effective_risk is not None:
            risk = context.effective_risk
        if context.resolution_denial:
            return PolicyDecision(
                decision=PolicyVerdict.DENY,
                risk_level=registered,
                rule_id=context.resolution_denial,
                reason=f"Manifest/policy resolution denied: {context.resolution_denial}",
                denied_capabilities=[request.tool_id],
                base_tool_risk=context.base_tool_risk or registered,
                manifest_risk=context.manifest_risk,
                effective_risk=None,
                manifest_id=context.manifest_id,
                manifest_version=context.manifest_version,
            )
        if request.expected_risk != risk:
            # Downgrade trust but continue with registry/effective risk.
            pass

        if risk == RiskLevel.L3 or risk == RiskLevel.L4:
            return PolicyDecision(
                decision=PolicyVerdict.DENY,
                risk_level=risk,
                rule_id="l3_not_exposed",
                reason="L3/L4 tools are not exposed in Phase 1",
                denied_capabilities=[request.tool_id],
            )

        if context.state in {AssistantState.CANCELLED, AssistantState.ERROR}:
            return PolicyDecision(
                decision=PolicyVerdict.DENY,
                risk_level=risk,
                rule_id="unsafe_state",
                reason=f"Cannot execute tools while state is {context.state.value}",
                denied_capabilities=[request.tool_id],
            )

        key = f"{request.session_id}:{request.tool_id}"
        now = utc_now()
        q = self._hits[key]
        while q and now - q[0] > timedelta(minutes=1):
            q.popleft()
        if len(q) >= context.rate_limit_per_minute:
            return PolicyDecision(
                decision=PolicyVerdict.DENY,
                risk_level=risk,
                rule_id="rate_limit",
                reason="Rate limit exceeded for tool/session",
                denied_capabilities=[request.tool_id],
            )
        q.append(now)

        if request.idempotency_key:
            fingerprint = f"{request.tool_id}:{argument_hash(request.arguments)}"
            prior = self._idempotency.get(request.idempotency_key)
            if prior is None:
                self._idempotency[request.idempotency_key] = fingerprint
            elif prior != fingerprint:
                return PolicyDecision(
                    decision=PolicyVerdict.DENY,
                    risk_level=risk,
                    rule_id="idempotency_conflict",
                    reason="Idempotency key reused with different arguments",
                    denied_capabilities=[request.tool_id],
                )

        if risk in {RiskLevel.L0, RiskLevel.L1}:
            return PolicyDecision(
                decision=PolicyVerdict.ALLOW,
                risk_level=risk,
                rule_id=f"auto_{risk.value.lower()}",
                reason=f"{risk.value} tools execute automatically within allowlists",
                allowed_capabilities=[request.tool_id],
                base_tool_risk=context.base_tool_risk or registered,
                manifest_risk=context.manifest_risk,
                effective_risk=risk,
                manifest_id=context.manifest_id,
                manifest_version=context.manifest_version,
            )

        # L2 — confirmation required unless valid unused confirmation binding is attached.
        # Challenges are Spanish speakable phrases (PERMISSIONS contextual confirmation).
        if context.confirmation_channel == "voice" and request.tool_id == "diagnostics.require_confirmation":
            challenge = "confirmar"
        else:
            challenge = build_l2_challenge(request.tool_id, request.arguments)
        ttl_seconds = self.ttl_for_channel(context.confirmation_channel)
        if request.confirmation is None:
            return PolicyDecision(
                decision=PolicyVerdict.REQUIRE_CONFIRMATION,
                risk_level=risk,
                rule_id="l2_requires_confirmation",
                reason="L2 modification requires contextual confirmation",
                requires_confirmation=True,
                confirmation_ttl_seconds=ttl_seconds,
                allowed_capabilities=[],
                denied_capabilities=[],
                challenge=challenge,
                base_tool_risk=context.base_tool_risk or registered,
                manifest_risk=context.manifest_risk,
                effective_risk=risk,
                manifest_id=context.manifest_id,
                manifest_version=context.manifest_version,
            )

        if request.confirmation.argument_hash != argument_hash(request.arguments):
            return PolicyDecision(
                decision=PolicyVerdict.DENY,
                risk_level=risk,
                rule_id="argument_hash_mismatch",
                reason="Confirmation argument hash does not match request arguments",
                denied_capabilities=[request.tool_id],
            )

        record = self.confirmations.get(request.confirmation.confirmation_id)
        if record is None:
            return PolicyDecision(
                decision=PolicyVerdict.DENY,
                risk_level=risk,
                rule_id="confirmation_not_found",
                reason="Unknown confirmation id",
                denied_capabilities=[request.tool_id],
            )
        if record.used:
            return PolicyDecision(
                decision=PolicyVerdict.DENY,
                risk_level=risk,
                rule_id="confirmation_reuse",
                reason="Confirmation already used",
                denied_capabilities=[request.tool_id],
            )
        if record.rejected:
            return PolicyDecision(
                decision=PolicyVerdict.DENY,
                risk_level=risk,
                rule_id="confirmation_rejected",
                reason="Confirmation was rejected",
                denied_capabilities=[request.tool_id],
            )
        if utc_now() >= record.expires_at:
            return PolicyDecision(
                decision=PolicyVerdict.DENY,
                risk_level=risk,
                rule_id="confirmation_expired",
                reason="Confirmation expired",
                denied_capabilities=[request.tool_id],
            )
        if record.action_id != request.action_id or record.tool_id != request.tool_id:
            return PolicyDecision(
                decision=PolicyVerdict.DENY,
                risk_level=risk,
                rule_id="confirmation_mismatch",
                reason="Confirmation is not bound to this action",
                denied_capabilities=[request.tool_id],
            )
        if record.argument_hash != argument_hash(request.arguments):
            return PolicyDecision(
                decision=PolicyVerdict.DENY,
                risk_level=risk,
                rule_id="argument_hash_mismatch",
                reason="Arguments changed after confirmation was issued",
                denied_capabilities=[request.tool_id],
            )

        # Binding looks valid; broker must still consume with the challenge phrase.
        return PolicyDecision(
            decision=PolicyVerdict.ALLOW,
            risk_level=risk,
            rule_id="l2_confirmed",
            reason="Valid confirmation binding present",
            allowed_capabilities=[request.tool_id],
            challenge=challenge,
        )

    def consume_confirmation(self, confirmation_id: str, request: ToolRequest, challenge: str) -> tuple[bool, str]:
        return self.confirmations.accept(confirmation_id, request, challenge)
