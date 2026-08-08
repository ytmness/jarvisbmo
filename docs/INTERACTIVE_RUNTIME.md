# INTERACTIVE_RUNTIME.md — Sesión conversacional integrada

**Estado:** Normativo (Fase 10 WIP)  
**Arranque:** `scripts/run-integrated.ps1`; entry CLI prevista `jarvis-interactive` (mismo contrato de modos)

## Propósito

Ejecutar Jarvis con planos en modos reales (cuando el entorno lo permite) para UX conversacional, sin confundir fakes de desarrollo con producción.

## Modos tipicos (run-integrated)

| Env | Default integrado |
|-----|-------------------|
| `JARVIS_WINDOWS_MODE` | `real` |
| `JARVIS_VISION_MODE` | `auto` |
| `JARVIS_BROWSER_MODE` | `playwright` (puede degradar a fake sin Chromium) |
| `JARVIS_GRAPH_MODE` | `graphify` |
| `JARVIS_MEMORY_MODE` | `markdown` |
| `JARVIS_CURSOR_MODE` | `real` (cae a simulated sin key) |
| `JARVIS_AUDIO_MODE` | `hardware` |
| `JARVIS_WAKE_MODE` | `push_to_talk` |
| `JARVIS_AI_PROFILE` | `general-assistant` (voz: preferir `conversation-fast`) |

## Timeouts de conversación

| Variable | Campo | Default |
|----------|-------|---------|
| `JARVIS_CONVERSATION_FOLLOWUP_TIMEOUT_SECONDS` | `conversation_followup_timeout_seconds` | 45 |
| `JARVIS_CONVERSATION_IDLE_SLEEP_SECONDS` | `conversation_idle_sleep_seconds` | 90 |

## Advertencia de fakes

Si `CapabilityRegistry.has_fake_backends()`:

```text
INTERACTIVE_RUNTIME_HAS_FAKE_BACKENDS
```

El runtime **debe advertir** — no silenciar. Útil cuando Chromium falta, Cursor cae a simulated, o alguien fuerza `fake` en Windows/audio.

## Planos de contexto selectivos

Hacia Cursor solo se inyectan packs relevantes al intent:

| Intent | Contexto típico |
|--------|-----------------|
| Conversation / local | Memoria corta RAM + persona + tool catalog |
| Memory | `ContextPack` Obsidian (untrusted) |
| Web | `WebContextPack` tras Browser |
| Developer | `GraphContextPack` / snippets acotados |
| Vision | `VisualContextPack` solo con release + capability `VERIFIED_SUPPORTED` |

No construir Browser/Graphify/memory “por si acaso” en cada turno; en `DORMANT` no construir nada.

## Markers

| Marker | Uso |
|--------|-----|
| `conversational_real` | Integración / hardware opt-in |
| `conversation_cursor_real` | Cursor SDK real — **deferred** hasta rotación de credencial |

## Diagnóstico

```powershell
jarvis-diag session-new
jarvis-diag capability-matrix
jarvis-diag voice-trace
jarvis-diag audio-ptt
```

## Referencias

[CAPABILITY_REGISTRY.md](CAPABILITY_REGISTRY.md), [CONVERSATIONAL_UX_TESTING.md](CONVERSATIONAL_UX_TESTING.md), ADR-0102 / ADR-0109.
