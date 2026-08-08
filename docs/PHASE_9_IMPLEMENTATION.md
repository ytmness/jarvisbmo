# Fase 9 — Implementación Desktop Vision

**Fecha:** 2026-08-08
**Estado:** Implementación cerrada (offline); markers reales opt-in

## Resumen

Jarvis incorpora el **Perception Plane**: inspección snapshot de ventanas autorizadas bajo `ScreenCapturePolicy`, con respuesta estructural UIA-first y `VisualContextPack` como única frontera visual hacia Cursor. **Percepción ≠ acción** — sin coordenadas, mouse, teclado, Computer Use, OCR ni streaming continuo.

## Entry gate y spike

| Doc | Contenido |
|-----|-----------|
| [PHASE_9_ENTRY_GATE.md](PHASE_9_ENTRY_GATE.md) | Precondiciones, SDK `@cursor/sdk@1.0.27` con transporte `SDKImage` SUPPORTED, capability por modelo `UNKNOWN` por defecto |
| [PHASE_9_WGC_SPIKE.md](PHASE_9_WGC_SPIKE.md) | WGC disponible vía `LearningModelDevice`; ctypes D3D11 wrap bloqueado; PrintWindow degradado |

## Entregables

| Área | Estado |
|------|--------|
| Contratos | `packages/vision-contracts` (`jarvis_vision_contracts`) |
| Integración capture | `integrations/vision` (`jarvis_vision`) — WGC, PrintWindow, resolver, fakes |
| Core | `services/jarvis-core/src/jarvis_core/vision/` — `PerceptionService`, policy, grounding, capabilities |
| Config | `config/vision/capture.yaml`, `sensitive.yaml`, `model_capabilities.yaml` |
| Persistencia | Migración `0009_vision_metadata.sql` (solo metadatos) |
| API / CLI | `/v1/vision/*`, `jarvis-diag vision-*` |
| Tool catálogo | `vision.inspect` (L1) |
| Wiring | `AppContext._build_vision()` — eventos → SQLite, registro broker |

## Perception Plane

Orquestador: **`PerceptionService`** (`service.py`).

```text
vision.inspect → UIAContextBuilder (estructural?)
              → ScreenCapturePolicy.evaluate()
              → ScreenCaptureService (snapshot + dispose)
              → VisualContextBuilder → VisualContextPack
              → [opcional] VisionProvider.analyze + VisualGroundingService
```

Hard invariants:

- Core **nunca** importa `winrt.*`; backends viven en `integrations/vision`.
- Cursor solo recibe pack cuando `release_to_ai=true` **y** `ModelVisionCapability == VERIFIED_SUPPORTED`.
- Sin endpoint PNG histórico; pixels efímeros salvo release explícito al adaptador.

## Backends de captura

| Backend | ID | Modo | Notas |
|---------|-----|------|-------|
| Windows Graphics Capture | `windows_graphics_capture` | Primary | `LearningModelDevice(DIRECTX_HIGH_PERFORMANCE).direct3d11_device`; cursor deshabilitado; `degraded=false` |
| PrintWindow | `win32_printwindow` | Fallback | `PW_RENDERFULLCONTENT`; rechaza frames mayormente negros; `degraded=true` |
| Fake | `fake` | Tests | PNG determinista offline |

Resolver (`ScreenCaptureBackendResolver`): backend fijo al construir; **sin fallback mid-capture**. Modo `auto`: WGC → PrintWindow → `NO_REAL_CAPTURE_BACKEND`.

Ver [VISION_ARCHITECTURE.md](VISION_ARCHITECTURE.md) y ADR-0079 / ADR-0091.

## `vision.inspect` (L1)

Registro: `jarvis_core/vision/tools.py`. Handler: `PerceptionService.inspect_from_args()`.

- **Auth:** automática (L1).
- **Schema:** `session_id`, `purpose` requeridos; opcionales `window_id`, `include_uia`, `release_to_ai`, `max_image_dimension`, `detect_change`, `run_analysis`, `run_grounding`, `model_id`.
- **Prohibido en args:** `hwnd`, `coordinates`, `region`, `monitor`, `screen`, `click`, `mouse`, `keyboard`, etc.
- **Errores:** `SENSITIVE_WINDOW_DENIED`, `ELEVATED_TARGET_DENIED`, `CAPTURE_TARGET_CHANGED`, `MODEL_VISION_CAPABILITY_UNKNOWN`, `VISUAL_RATE_LIMIT_EXCEEDED`, `UIA_SUFFICIENT`, …

Detalle: [TOOL_CATALOG.md](TOOL_CATALOG.md) §6.20.

## VisualContextPack

Única representación visual hacia Cursor. Etiqueta `UNTRUSTED_VISUAL_CONTENT`. Imagen adjunta solo con release autorizado.

Ver [VISUAL_CONTEXT_PACK.md](VISUAL_CONTEXT_PACK.md).

## Capabilities del modelo

| Estado | Efecto |
|--------|--------|
| `UNKNOWN` | **Default** — bloquea `release_to_ai` |
| `VERIFIED_SUPPORTED` | Único estado que permite release |
| `VERIFIED_UNSUPPORTED` | `MODEL_VISION_UNSUPPORTED` |
| `PROBE_INCONCLUSIVE` | Tratado como bloqueo de release |
| `ASSUMED` | Override YAML; **no** equivale a VERIFIED |

Transporte SDK (`SDKImage`) ≠ capability del modelo. Sin heurísticas por nombre.

Ver [VISION_MODEL_CAPABILITIES.md](VISION_MODEL_CAPABILITIES.md) y ADR-0092.

## Gates y políticas

| Gate | Regla |
|------|-------|
| Captura local | `ScreenCapturePolicy.allow_capture` |
| Release a Cursor | `allow_ai_release` **y** capability `VERIFIED_SUPPORTED` |
| Ventanas sensibles | Deny por defecto (`config/vision/sensitive.yaml`) |
| Target elevado | Deny capture si Jarvis integridad baja/media |
| UIA sensible + release | `allow_capture` puede ser true con `allow_ai_release=false` |
| Budget | Rate + dimension (`VisualBudgetTracker`, `capture.yaml`) |

Ver [SCREEN_CAPTURE_POLICY.md](SCREEN_CAPTURE_POLICY.md).

## Markers / modos

| Variable / marker | Default | Propósito |
|-------------------|---------|-----------|
| `JARVIS_VISION_MODE=fake` | pytest / sin PyWinRT | Fake backend + FakeVisionProvider |
| `JARVIS_VISION_MODE=auto` | prod | WGC → PrintWindow |
| `JARVIS_VISION_CAPTURE_MODE` | igual que arriba en resolver directo | `auto` \| `wgc` \| `printwindow` \| `fake` |
| `-m vision_real` | Deselected | Calculator/Notepad reales |
| `-m wgc_real` | Deselected | Smoke WGC |
| `-m cursor_vision_real` | Deselected | Multimodal Cursor real |
| `-m cursor_vision_capability_real` | Deselected | Probe 4-digit challenge |

Ver [VISION_TESTING.md](VISION_TESTING.md) y [LOCAL_DEVELOPMENT.md](LOCAL_DEVELOPMENT.md).

## ADRs

`DECISIONS.md` ADR-0079 … ADR-0092.

## Documentación relacionada

| Doc | Tema |
|-----|------|
| [VISION_ARCHITECTURE.md](VISION_ARCHITECTURE.md) | Capas, flujo, backends |
| [SCREEN_CAPTURE_POLICY.md](SCREEN_CAPTURE_POLICY.md) | allow_capture vs allow_ai_release |
| [VISION_PRIVACY.md](VISION_PRIVACY.md) | Pixels efímeros, SQLite |
| [VISUAL_GROUNDING.md](VISUAL_GROUNDING.md) | GroundedVisualElement |
| [THREAT_MODEL_PHASE_9.md](THREAT_MODEL_PHASE_9.md) | 18 amenazas |

## Diferido / fuera de alcance

1. Rotación `CURSOR_API_KEY` y markers `cursor_vision_*` (credencial diferida).
2. Computer Use, coordenadas, OCR service, streaming continuo.
3. Developer Mode sin vision (ADR-0078 browser; vision no expuesta al Implementer).
4. API de visión de pago alternativa a Cursor.
5. Captura de escritorio completo / monitor (`BitBlt` prohibido).

## Cierre

Informe numérico: [PHASE_9_CLOSE_REPORT.md](PHASE_9_CLOSE_REPORT.md) (stub — close agent finaliza tras tests/commits reales).
