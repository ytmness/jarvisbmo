"""Persistence event policy — only allowlisted event types reach SQLite audit."""

from __future__ import annotations

from typing import Any

from jarvis_contracts.models import EventEnvelope
from jarvis_core.logging import redact

# Explicit allowlist. Transcription text, PCM, and TTS text must never be persisted.
AUDIT_EVENT_ALLOWLIST = frozenset(
    {
        "state.transitioned",
        "state.transition_rejected",
        "tool.request_received",
        "policy.decided",
        "confirmation.created",
        "confirmation.accepted",
        "tool.started",
        "tool.completed",
        "tool.failed",
        "tool.timeout",
        "tool.cancelled",
        "tool.result",
        "action.cancelled",
        "audit.tool_result",
        "audio.device.enumerated",
        "audio.device.selected",
        "audio.capture.started",
        "audio.capture.stopped",
        "audio.capture.cancelled",
        "audio.buffer.overflow",
        "audio.speech.started",
        "audio.speech.ended",
        "audio.utterance.created",
        "audio.transcription.started",
        "audio.transcription.completed",
        "audio.transcription.cancelled",
        "audio.transcription.failed",
        "audio.tts.started",
        "audio.tts.completed",
        "audio.tts.cancelled",
        "audio.tts.failed",
        "audio.model.installed",
        "audio.model.verified",
        "audio.model.benchmark.completed",
        "ai.run.started",
        "ai.response.delta",
        "ai.response.completed",
        "ai.tool.proposed",
        "ai.tool.result",
        "ai.usage.updated",
        "ai.run.cancelled",
        "ai.run.failed",
        "ai.run.timeout",
        "ai.provider.unavailable",
        "ai.model.changed",
        "ai.thinking.signal",
        "windows.app.discovered",
        "windows.app.open.requested",
        "windows.app.open.completed",
        "windows.app.close.requested",
        "windows.app.close.completed",
        "windows.window.discovered",
        "windows.window.focus.requested",
        "windows.window.focus.completed",
        "windows.uia.inspect.started",
        "windows.uia.inspect.completed",
        "windows.uia.target.resolved",
        "windows.uia.target.ambiguous",
        "windows.uia.target.changed",
        "windows.uia.action.requested",
        "windows.uia.action.completed",
        "windows.action.verification.completed",
        "windows.action.denied",
        "audio.volume.changed",
        "memory.vault.detected",
        "memory.vault.unavailable",
        "memory.index.started",
        "memory.index.completed",
        "memory.index.failed",
        "memory.index.stale",
        "memory.search.started",
        "memory.search.completed",
        "memory.note.read",
        "memory.note.opened",
        "memory.proposal.created",
        "memory.proposal.confirmed",
        "memory.proposal.rejected",
        "memory.proposal.expired",
        "memory.commit.started",
        "memory.commit.completed",
        "memory.commit.failed",
        "memory.commit.conflict",
        "memory.undo.completed",
        "memory.undo.failed",
        "memory.context.created",
        "memory.context.released",
        "memory.context.redacted",
        "graph.project.registered",
        "graph.artifact.build.started",
        "graph.artifact.build.completed",
        "graph.artifact.build.failed",
        "graph.artifact.activated",
        "graph.freshness.changed",
        "graph.query.started",
        "graph.query.completed",
        "graph.query.failed",
        "graph.path.completed",
        "graph.context.created",
        "graph.context.released",
        "graph.source.requested",
        "graph.source.released",
        "graph.source.redacted",
    }
)

# Strip potentially sensitive/ephemeral fields even on allowlisted events.
DROP_KEYS = frozenset(
    {
        "text",
        "transcript",
        "pcm",
        "audio",
        "samples",
        "reply",
        "message",
        "prompt",
        "content",
        "response",
        "thinking",
        "api_key",
        "apikey",
        "token",
        "authorization",
        "cookie",
        "credential",
        "secret",
        "password",
        "title",
        "value",
        "name",
        "tree",
        "element_value",
        "clipboard",
        "nodes",
        "body",
        "snippet",
        "snippets",
        "note_body",
        "frontmatter",
        "undo_content",
        "context_pack",
        "proposed_content",
        "summary_seed",
        "edges",
        "relationships",
        "source_text",
        "source_references",
        "graph",
        "matched_nodes",
        "matched_edges",
    }
)


def should_persist(event: EventEnvelope) -> bool:
    return event.event_type in AUDIT_EVENT_ALLOWLIST


def sanitize_for_audit(payload: dict[str, Any]) -> dict[str, Any]:
    redacted = redact(payload)

    def _drop(obj: Any) -> Any:
        if isinstance(obj, dict):
            return {k: _drop(v) for k, v in obj.items() if k.lower() not in DROP_KEYS}
        if isinstance(obj, list):
            return [_drop(v) for v in obj]
        return obj

    return _drop(redacted)
