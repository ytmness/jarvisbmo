# Screen Capture Policy

Date: 2026-08-08

## Purpose

`ScreenCapturePolicy` (`jarvis_core/vision/policy.py`) governs **local window capture** separately from **AI image release**. Both decisions are explicit fields on `ScreenCapturePolicyDecision`.

## Decision model

| Field | Meaning |
|-------|---------|
| `allow_capture` | May take a local snapshot of the authorized window |
| `allow_ai_release` | May attach PNG bytes to `VisualContextPack.image` for Cursor |
| `sensitive` | Window classified sensitive (deny capture) |
| `denial_code` | Canonical `VisionErrorCode` when denied |
| `max_resolution` | Upper bound for `max_image_dimension` (default 1280) |
| `max_frequency_hz` | Rate budget hint (default 0.5 Hz) |

**Key rule:** `allow_capture=true` with `allow_ai_release=false` is valid — local inspection without sending pixels to the model.

## allow_capture vs allow_ai_release

```text
release_to_ai=false  → policy checks allow_capture only
release_to_ai=true   → requires allow_capture AND allow_ai_release AND VERIFIED_SUPPORTED capability
```

Examples:

| Scenario | allow_capture | allow_ai_release |
|----------|---------------|------------------|
| Normal Notepad, no release | true | true (unused) |
| Normal Notepad, release + UNKNOWN model | true | blocked at capability gate before image attach |
| UIA password field visible, release requested | true | **false** (sensitive UIA element) |
| LogonUI.exe | **false** | **false** |
| Elevated target, Jarvis medium integrity | **false** | **false** |
| Elevated target, capture only (no release) | **false** | — |

## Sensitive deny list

Loaded from `config/vision/sensitive.yaml` (defaults mirrored in code).

### Process names (exact match, case-insensitive)

- `LogonUI.exe`
- `consent.exe`
- `CredentialDialogXamlHost.exe`
- `CredentialUIBroker.exe`

### Password manager tokens (substring in process name)

- `1password`, `lastpass`, `bitwarden`, `keepass`, `dashlane`, `nordpass`, `enpass`, `roboform`

### Title keywords (substring in sanitized title)

- `password`, `credential`, `login`, `sign in`

### UIA-sensitive elements

Even when the window passes process/title checks, `release_to_ai` is denied if UIA tree contains sensitive controls (`is_sensitive_control`, `element.sensitive`).

## Elevated targets

If target `integrity_level` is `high` / `system` and Jarvis runs at low/medium integrity → **deny capture** (`ELEVATED_TARGET_DENIED`).

## Budgets

From `config/vision/capture.yaml`:

- `max_image_dimension` (default 1280)
- `max_frequency_hz` (default 0.5)

Enforced by `VisualBudgetTracker` + `ScreenCaptureService` (rate / size errors: `VISUAL_RATE_LIMIT_EXCEEDED`, `IMAGE_TOO_LARGE`).

## Configuration

| File | Contents |
|------|----------|
| `config/vision/sensitive.yaml` | Deny lists |
| `config/vision/capture.yaml` | Resolution / frequency defaults |

## Tests

- `tests/unit/test_phase9_capture_policy.py`
- `tests/security/test_phase9_vision_privacy.py::test_sensitive_window_denied`
- `tests/integration/test_phase9_vision_e2e.py::test_e2e_sensitive_window_denied`

## Related

[VISION_PRIVACY.md](VISION_PRIVACY.md), [VISUAL_CONTEXT_PACK.md](VISUAL_CONTEXT_PACK.md), ADR-0084–0085, [THREAT_MODEL_PHASE_9.md](THREAT_MODEL_PHASE_9.md).
