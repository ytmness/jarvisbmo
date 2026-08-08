# Phase 9 Close Report

**Status:** Closed for implementation
**Date:** 2026-08-08
**Branch:** `main`

## Entry gate

| Check | Result |
|-------|--------|
| Clean `git status` at start | Pass (`f862262`) |
| Default F8 suites | 235 passed, 11 deselected |
| Cursor real markers deselected | Pass |
| SDK `@cursor/sdk@1.0.27` image transport | `SDKUserMessage.images` / `SDKImage` **SUPPORTED** |
| `ModelListItem` multimodal flag | Absent → per-model capability **UNKNOWN** |
| Credential rotation | Deferred (final phase) |

## Capture backend

| Field | Value |
|-------|-------|
| Preferred backend | `WindowsGraphicsCaptureBackend` |
| Device source | `LearningModelDevice.direct3d11_device` |
| ctypes D3D11 wrap | Creates DXGI device; PyWinRT `IDirect3DDevice._from` blocked (`not a System.Object`) |
| Fallback | `Win32PrintWindowCaptureBackend` (`degraded=true`) |
| `vision_real` | **PASS** (Notepad capture, non-empty frame, hash, dispose) |
| `wgc_real` | **PASS** (`backend_id=windows_graphics_capture`) |
| Degraded | `false` (WGC used) |

## Default suites (close)

| Suite | Result |
|-------|--------|
| Default pytest addopts | **263 passed, 16 deselected** |
| `vision_real` + `wgc_real` | 2 passed |
| `cursor_vision_real` / `cursor_vision_capability_real` | Gated until credential rotation |

## Architecture audit

| Boundary | Result |
|----------|--------|
| `jarvis_core` → `winrt.*` | None |
| `jarvis_core` capture ctypes | None |
| `cursor-adapter` → `jarvis_vision` | None |
| Graphify update | 3534 nodes / 6938 edges |

## Capabilities posture

```text
sdk_image_transport     = SUPPORTED
ModelVisionCapability   = UNKNOWN (all models until probe)
AI image release        = blocked (MODEL_VISION_CAPABILITY_UNKNOWN)
FakeVisionProvider      = used for offline E2E
```

## Delivered

- Perception Plane (`PerceptionService`, UIA-first, VisualContextPack)
- Tool `vision.inspect` L1
- API `/v1/vision/*`, CLI `jarvis-diag vision-*`
- Migration `0009_vision_metadata.sql` (metadata only)
- 14 ADRs (ADR-0079…ADR-0092)
- Offline suite (≥28 Phase 9 tests) + real capture gates green

## Explicitly NOT delivered

- Visual actions / click(x,y) / keyboard injection
- Cursor Computer Use
- OCR service
- Continuous desktop streaming
- Alternate paid vision APIs
- `cursor_vision_real` until key rotation

## Graphify

- `graphify update .` at close
- Queries during work: vision contracts, Windows Plane / UIA, adapter protocol
