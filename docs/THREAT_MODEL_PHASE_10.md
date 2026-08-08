# Threat Model — Phase 10

Date: 2026-08-08

Amenazas específicas del Conversation Runtime / UX integrado. PolicyEngine y ToolBroker siguen siendo el control primario.

| # | Threat | Mitigation | Tests / evidence |
|---|--------|------------|------------------|
| 1 | Fast path salta Policy/Broker | Invariant: siempre `ToolRequest` → Policy → Broker | F10-02; unit IntentRouter + broker path |
| 2 | Modelo niega capacidades Windows existentes | Identity + `ToolCapabilityContext` desde registry; hint ERROR | capability / persona tests |
| 3 | Inventar tools no implementadas | Registry only; deferred claramente `NOT_IMPLEMENTED`/`DEFERRED` | `capability-matrix`; DEFERRED_TOOLS |
| 4 | Wake NonCommercial / `hey_jarvis` | Manifest gate + prohibición por nombre | `test_hey_jarvis_manifest_rejected` |
| 5 | Whisper continuo como wake | Prohibido (ADR-0096); PTT default | wake backend factory |
| 6 | Piper GPL en runtime | No dependencia (ADR-0097); SAPI only | dependencia / TTS eval externa |
| 7 | Barge-in por eco altavoz | Grace + min energy + keyword STT | `test_phase10_noise_barge` |
| 8 | Cancelación incompleta | Cascada TtsQueue + cancel Cursor run | pipeline barge-in |
| 9 | Prompt con contexto irrelevante (exfiltración amplia) | Context planes selectivos por intent | routing / context builder |
| 10 | Vision UNKNOWN liberada a AI | Capability gate Phase 9 | vision capability tests |
| 11 | Sesión “real” con fakes silenciosos | `INTERACTIVE_RUNTIME_HAS_FAKE_BACKENDS` | capability_registry warning |
| 12 | Persistencia de prompts/audio | Latency metrics only; no full prompts; no audio permanente | MEMORY_POLICY + voice debug rule |
| 13 | Acciones visuales / coords vía conversación | Sin tools de click/coords; ban args vision | TOOL_CATALOG + P9 schema |
| 14 | Graphify/Browser escape aislamiento | Planes siguen en integrations aisladas | architecture invariants |
| 15 | Latencia usada como excusa para omitir auth | Fast path documentado: omite Cursor no Policy | ADR-0100 |
| 16 | Sleep bypass / never dormant cost | Timeouts followup/idle + VoiceSleepMatcher | ConversationSession |
| 17 | Marker Cursor real accidental en CI | `conversation_cursor_real` deferred + addopts | pyproject markers |
| 18 | Identidad robótica / markdown hablado | Persona + SpeechFormatter | ADR-0094 |

## Residual

- Hasta wake comercial limpio, PTT es default (UX distinta a always-on wake).
- SAPI suena sintético; mejora naturalidad ≠ nuevo motor GPL.
- Cableado E2E ConversationSession puede estar incompleto en WIP — verificar entry gate antes de declarar Pass F10.

## Related

[CONVERSATION_RUNTIME.md](CONVERSATION_RUNTIME.md), [CAPABILITY_REGISTRY.md](CAPABILITY_REGISTRY.md), ADR-0095–0110.
