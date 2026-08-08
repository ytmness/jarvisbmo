# Phase 9 Entry Gate

**Status:** Closed for implementation start
**Date:** 2026-08-08
**Branch:** `main` @ `f862262`

## Preconditions verified

| Check | Result |
|-------|--------|
| `git status` clean on `main` | Pass |
| Default F8 suites (`pytest` with current addopts) | 235 passed, 11 deselected |
| `cursor_real` / `cursor_developer_real` deselected | Pass (excluded via addopts) |
| No real Cursor in default tests | Pass |
| Windows Plane stable | Pass (`jarvis_windows` + `windows_control`) |
| Browser Plane isolated | Pass (Playwright confined to `integrations/browser`) |
| UI Automation existing | Pass (`pywinauto` UIA backend) |
| Cursor SDK | `@cursor/sdk@1.0.27` |

## Cursor SDK image transport (installed types)

Source of truth: `node_modules/@cursor/sdk@1.0.27` (`dist/esm/options.d.ts`, `agent.d.ts`).

| Capability | Result |
|------------|--------|
| `SDKImage` | Present (`url` or `data`+`mimeType`, optional `dimension`) |
| `SDKUserMessage.images` | Present (`images?: SDKImage[]`) |
| `SDKAgent.send` | Accepts `string \| SDKUserMessage` |
| `ModelListItem` vision flag | **Absent** — no multimodal capability field |

```text
sdk_image_transport = SUPPORTED
per-model ModelVisionCapability = UNKNOWN (default, no inference)
```

Cursor visual reasoning is **not** blocked at the transport layer. AI image release still requires `ModelVisionCapability == VERIFIED_SUPPORTED` after a real probe (gated until credential rotation).

## PyWinRT packages evaluated (not installed at gate)

| Package | Version | License | cp312 win_amd64 |
|---------|---------|---------|-----------------|
| `winrt-Windows.Graphics.Capture` | 3.2.1 | MIT | Yes |
| `winrt-Windows.Graphics.Capture.Interop` | 3.2.1 | MIT | Yes |
| `winrt-Windows.Graphics.Imaging` | 3.2.1 | MIT | Yes |
| `winrt-Windows.Graphics.DirectX.Direct3D11` | 3.2.1 | MIT | Yes |
| `winrt-Windows.Storage.Streams` | 3.2.1 | MIT | Yes |

Installation deferred to the WGC spike; only packages required by the spike will be retained.

## Deferred risks (do not block offline F9)

- `CURSOR_API_KEY` rotation remains deferred until the final phase. Real Cursor markers stay deselected.
- Per-model vision capability remains `UNKNOWN` until `cursor_vision_capability_real`.
- `vision_real` may use degraded PrintWindow if WGC D3D11 interop fails; `wgc_real` records WGC success separately.

## Hard boundaries preserved

- Perception ≠ Action — no coordinate mouse, arbitrary keyboard, Computer Use, OCR, or continuous streaming.
- Core never imports `winrt.*`; capture backends stay in `integrations/vision`.
- Browser Plane remains DOM-first; Developer Mode receives no vision.
- No alternate paid vision API.
