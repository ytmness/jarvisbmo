"""In-memory episodic journal + fake consolidator (proposal-only)."""

from __future__ import annotations

from dataclasses import dataclass, field

from jarvis_ai_contracts.episodic import (
    ConsolidationAction,
    ConsolidationProposal,
    EpisodicEvent,
    EpisodicEventKind,
)


@dataclass
class InMemoryEpisodicJournal:
    """Bounded privacy-first journal — no transcripts/audio/PCM."""

    max_events: int = 200
    _events: list[EpisodicEvent] = field(default_factory=list)

    async def append(self, event: EpisodicEvent) -> EpisodicEvent:
        # Refuse oversized / transcript-like dumps.
        summary = (event.summary or "").strip()
        if len(summary) > 500:
            summary = summary[:499] + "…"
        event = event.model_copy(update={"summary": summary})
        self._events.append(event)
        if len(self._events) > self.max_events:
            self._events = self._events[-self.max_events :]
        return event

    async def list_recent(self, *, limit: int = 50) -> list[EpisodicEvent]:
        if limit <= 0:
            return []
        return list(self._events[-limit:])


@dataclass
class FakeMemoryConsolidator:
    """Maps episodic events → ConsolidationProposal only — never writes Obsidian."""

    async def consolidate(
        self,
        events: list[EpisodicEvent],
        *,
        existing_memory_summaries: list[str] | None = None,
    ) -> list[ConsolidationProposal]:
        _ = existing_memory_summaries
        out: list[ConsolidationProposal] = []
        for ev in events:
            if ev.kind == EpisodicEventKind.PREFERENCE_HINT:
                out.append(
                    ConsolidationProposal(
                        action=ConsolidationAction.ADD,
                        summary=ev.summary,
                        target_hint="persona_or_user_profile",
                        source_event_ids=[ev.event_id],
                        payload={"kind": ev.kind.value},
                    )
                )
            elif ev.kind in {
                EpisodicEventKind.ALIAS_CORRECTION,
                EpisodicEventKind.REPEATED_APP,
                EpisodicEventKind.PROJECT_SESSION,
            }:
                out.append(
                    ConsolidationProposal(
                        action=ConsolidationAction.ADD,
                        summary=ev.summary,
                        target_hint="inbox_or_project",
                        source_event_ids=[ev.event_id],
                        payload={"kind": ev.kind.value},
                    )
                )
            else:
                out.append(
                    ConsolidationProposal(
                        action=ConsolidationAction.IGNORE,
                        summary=ev.summary,
                        source_event_ids=[ev.event_id],
                        payload={"kind": ev.kind.value},
                    )
                )
        return out
