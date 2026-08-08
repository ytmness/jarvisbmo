# Vision Architecture

Date: 2026-08-08

## Purpose

Describe the Jarvis **Perception Plane**: authorized window snapshot inspection with UIA-first structural answers, `ScreenCapturePolicy`, and `VisualContextPack` as the only visual boundary toward Cursor.

**Perception ≠ Action.** Vision observes; it never clicks, types, moves the mouse, or invokes `ui.*`.

## Planes

| Plane | Control surface | Relationship |
|-------|-----------------|--------------|
| Perception Plane | WGC / PrintWindow + UIA | This document |
| Windows Plane | UIA / processes / volume | Shared UIA reads; **mutations** only via separate catalog tools |
| Browser Plane | Playwright → Chromium | **DOM-first** — no desktop screenshots for web (ADR-0090) |
| Developer Mode | Worktrees / patches | Vision **not** exposed to Implementer |
| Cursor | Reasoning only | Receives `VisualContextPack` when gated; never imports `winrt.*` |

## Layer diagram

```mermaid
flowchart TD
  User[User / voice / CLI / API] --> Core[jarvis-core]
  Core --> Broker[ToolBroker + PolicyEngine]
  Broker --> PS[PerceptionService]
  PS --> UIA[UIAContextBuilder]
  PS --> Pol[ScreenCapturePolicy]
  PS --> Cap[ScreenCaptureService]
  Cap --> Res[ScreenCaptureBackendResolver]
  Res --> WGC[WindowsGraphicsCaptureBackend]
  Res --> PW[Win32PrintWindowCaptureBackend]
  Res --> Fake[FakeScreenCaptureBackend]
  PS --> VCB[VisualContextBuilder]
  VCB --> Pack[VisualContextPack]
  PS --> VP[VisionProvider]
  PS --> Gr[VisualGroundingService]
  Pack --> Orch[AiOrchestrator]
  Orch --> Cursor[Cursor adapter]
  PS --> Audit[SQLite metadata + events]
```

Hard invariants:

- No Cursor → capture backend edge.
- No API path that captures without `PerceptionService` + policy + budget.
- Only `integrations/vision` imports `winrt.*`.
- `provenance.backend_id` always recorded on every capture.

## PERCEPTION ≠ ACTION

| Allowed (F9) | Prohibited (F9) |
|--------------|-----------------|
| Snapshot of **one authorized window** | Full desktop / monitor capture |
| UIA structural summary | Coordinate regions, hwnd in tool args |
| VisualContextPack to Cursor (gated) | Mouse / keyboard simulation |
| Grounding correlation (read-only) | `ui.invoke` from vision path |
| Local metadata in SQLite | OCR microservice / continuous stream |
| Fake/offline providers in tests | Computer Use / alternate vision API |

Future actions on grounded elements require separate broker tools with their own policy — not implied by `vision.inspect`.

## Backends

| Backend | When | `degraded` | Device / API |
|---------|------|------------|--------------|
| `WindowsGraphicsCaptureBackend` | `JARVIS_VISION_MODE=auto\|wgc`, PyWinRT installed | `false` | `LearningModelDevice(DIRECTX_HIGH_PERFORMANCE).direct3d11_device` |
| `Win32PrintWindowCaptureBackend` | WGC unavailable or `printwindow` mode | `true` | `PrintWindow` + `PW_RENDERFULLCONTENT` |
| `FakeScreenCaptureBackend` | `fake` mode, pytest default | `false` | Deterministic PNG fixtures |

Selection: `ScreenCaptureBackendResolver` at stack build time. **No mid-capture fallback** (ADR-0091).

D3D11 ctypes interop is spike-only; COM wrap into PyWinRT fails — not expanded in production. See [PHASE_9_WGC_SPIKE.md](PHASE_9_WGC_SPIKE.md).

## Inspect flow

```mermaid
sequenceDiagram
  participant T as vision.inspect
  participant P as PerceptionService
  participant U as UIAContextBuilder
  participant Pol as ScreenCapturePolicy
  participant C as ScreenCaptureService
  participant B as VisualContextBuilder
  participant D as dispose

  T->>P: PerceptionRequest
  P->>U: include_uia?
  alt structural question sufficient
    U-->>P: UIA_SUFFICIENT (no image)
  else needs snapshot
    P->>Pol: evaluate(window, release_to_ai)
    alt deny capture
      Pol-->>P: SENSITIVE / ELEVATED denied
    else allow
      P->>C: capture + revalidate TOCTOU
      C->>B: build VisualContextPack
      alt release_to_ai + VERIFIED_SUPPORTED
        B-->>P: pack with image
      else no release
        B-->>P: pack metadata only
        P->>D: dispose pixels
      end
    end
  end
```

Optional paths after pack build:

- `VisionProvider.analyze()` → `VisualObservation`
- `VisualGroundingService.ground()` → `GroundedVisualElement[]` (no click)

## Packages

| Package | Role |
|---------|------|
| `jarvis-vision-contracts` | Models, errors, `ScreenCaptureBackend` / `VisionProvider` protocols |
| `jarvis-vision` | WGC, PrintWindow, resolver, imaging helpers, fakes |
| `jarvis_core.vision` | Policy, service, tools, capabilities, budget, persistence hooks |

## Integration with Cursor

- `AiOrchestrator.ask(..., visual_context_pack=…)` inserts `BEGIN_UNTRUSTED_VISUAL_DATA` block.
- Images forwarded as base64 only when pack includes `ProviderImage` after gates.
- `ModelVisionCapabilityStore.can_release_to_ai(model_id)` required before image attachment.

## Related

[PHASE_9_IMPLEMENTATION.md](PHASE_9_IMPLEMENTATION.md), [PHASE_9_ENTRY_GATE.md](PHASE_9_ENTRY_GATE.md), [PHASE_9_WGC_SPIKE.md](PHASE_9_WGC_SPIKE.md), [VISUAL_CONTEXT_PACK.md](VISUAL_CONTEXT_PACK.md), ADR-0079–0092.
