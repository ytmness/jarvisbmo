# Phase 10 Entry Gate

**Status:** Open for implementation (in progress)  
**Date:** 2026-08-08  
**Branch:** WIP Integration / Conversational UX

## Preconditions verified

| Check | Result |
|-------|--------|
| Phases 4–9 planes present (Windows, Memory, Graph, Browser, Vision) | Pass (code + docs) |
| PolicyEngine + ToolBroker sole mutable authority | Pass |
| Default pytest suite excludes real Cursor / hardware markers | Pass |
| `cursor_real` / `conversation_cursor_real` deferred until credential rotation | Pass (policy) |
| Wake: no openWakeWord NonCommercial / no `hey_jarvis` | Pass (ADR-0096) |
| TTS: SAPI provisional; Piper GPL not a product dependency | Pass (ADR-0097) |
| Perception ≠ action (no visual clicks / mouse coords) | Pass (Phase 9 invariants) |
| Graphify + Browser remain isolated integrations | Pass |

## Entry assumptions

1. Conversation Runtime is orthogonal to tool `AssistantState`; it does not replace the broker state machine.
2. Fast path may skip Cursor; it **never** skips PolicyEngine / ToolBroker.
3. `DORMANT` means near-zero AI/audio work: no Cursor, no continuous Whisper, no Browser/Graphify/memory builds, no TTS loop.
4. Default wake is `PushToTalkWakeBackend`; `FakeWakeWordBackend` for tests; `CommercialLocalWakeWordBackend` is a licensed slot only.
5. Identity and capability text toward Cursor come from Core (`JarvisPersona` + live registry), not from model lore.

## Deferred risks (do not block offline F10)

| Risk | Mitigation |
|------|------------|
| `CURSOR_API_KEY` rotation | Marker `conversation_cursor_real` stays deselected |
| Per-model vision still `UNKNOWN` | Vision read-only; explain gate; no invent support |
| Commercial wake model missing | PTT default; local mode raises `WAKE_MODEL_MISSING` |
| Interactive sessions with mixed fake backends | Warning `INTERACTIVE_RUNTIME_HAS_FAKE_BACKENDS` |

## Hard boundaries preserved

- No unrestricted shell, no Computer Use, no coordinate mouse / arbitrary keyboard.
- No Piper GPL / no NonCommercial wake weights.
- No continuous STT as wake substitute.
- API loopback only; no secrets in events/SQLite prompts.
- Vision remains snapshot / UIA-first; no autonomous visual actions.

## Related

[PHASE_10_IMPLEMENTATION.md](PHASE_10_IMPLEMENTATION.md), [CONVERSATIONAL_UX.md](CONVERSATIONAL_UX.md), ADR-0095…ADR-0110 in [DECISIONS.md](DECISIONS.md).
