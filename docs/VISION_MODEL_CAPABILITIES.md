# Vision Model Capabilities

Date: 2026-08-08

## Purpose

Gate **AI image release** on verified per-model multimodal capability. SDK transport support does **not** imply the active model accepts images.

## Transport vs model capability

From [PHASE_9_ENTRY_GATE.md](PHASE_9_ENTRY_GATE.md):

```text
sdk_image_transport     = SUPPORTED   (@cursor/sdk@1.0.27: SDKImage, SDKUserMessage.images)
per-model capability    = UNKNOWN     (default; ModelListItem has no vision flag)
```

| Layer | Source of truth | F9 behavior |
|-------|-----------------|-------------|
| Transport | Installed SDK types | Adapter can attach `SDKImage` when pack includes image |
| Model capability | `ModelVisionCapabilityStore` | Only `VERIFIED_SUPPORTED` allows `release_to_ai` |

## ModelVisionStatus

| Status | Release allowed | Notes |
|--------|-----------------|-------|
| `UNKNOWN` | **No** | Default for every model until probe |
| `VERIFIED_SUPPORTED` | **Yes** | Only via successful real probe |
| `VERIFIED_UNSUPPORTED` | No | Explicit negative probe |
| `PROBE_INCONCLUSIVE` | No | Ambiguous probe → treat as unknown |
| `ASSUMED` | **No** | YAML override for documentation; **≠ VERIFIED** |

Gate in `PerceptionService`: `capabilities.can_release_to_ai(model_id)` — only `VERIFIED_SUPPORTED` returns true.

## No name heuristics

Forbidden:

- Inferring vision from model name (`gpt`, `claude`, `vision`, `4o`, …).
- Trusting `ModelListItem` fields that do not exist in SDK 1.0.27.
- Treating `ASSUMED` YAML override as release permission.

## Probe

| Item | Value |
|------|-------|
| Marker | `cursor_vision_capability_real` (deselected by default) |
| Probe version | `vision-probe-v1` (`config/vision/model_capabilities.yaml`) |
| Method | 4-digit challenge on outline PNG; body reserved in test scaffold |
| Credential | Requires rotated `CURSOR_API_KEY` + `JARVIS_ALLOW_CURSOR_VISION_REAL=1` |

Successful probe → record `VERIFIED_SUPPORTED` in versioned cache.

## Cache

Path: `data/runtime/vision/capabilities.json`

Key: `provider|model_id|sdk_version|probe_version`

Table: `vision_capabilities` (metadata only).

Config: `config/vision/model_capabilities.yaml` — `overrides: []` by default.

## Explicit unsupported

Probe proving model rejects images → `VERIFIED_UNSUPPORTED` → `MODEL_VISION_UNSUPPORTED` on release attempt.

## AI release requirements (all must pass)

1. Caller sets `release_to_ai=true`.
2. `ScreenCapturePolicy.allow_ai_release=true`.
3. `ModelVisionCapability.status == VERIFIED_SUPPORTED`.
4. Pack built with image metadata + gated `ProviderImage`.

## Tests

- `tests/unit/test_phase9_capabilities.py`
- `tests/security/test_phase9_vision_privacy.py::test_ai_release_blocked_when_capability_unknown`
- `tests/cursor_vision_real/test_cursor_vision_capability_real.py` (opt-in)

## Related

[PHASE_9_ENTRY_GATE.md](PHASE_9_ENTRY_GATE.md), [VISUAL_CONTEXT_PACK.md](VISUAL_CONTEXT_PACK.md), ADR-0086, ADR-0092.
