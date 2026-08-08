# Vision Testing

Date: 2026-08-08

## Markers

Declared in root `pyproject.toml`:

| Marker | Default collection | Purpose |
|--------|--------------------|---------|
| `vision_real` | **Deselected** | Real Calculator/Notepad capture via Windows stack |
| `wgc_real` | **Deselected** | Smoke `WindowsGraphicsCaptureBackend` only |
| `cursor_vision_real` | **Deselected** | Real Cursor multimodal after credential rotation |
| `cursor_vision_capability_real` | **Deselected** | Per-model vision probe (4-digit challenge) |
| *(none)* | Included | Offline fake backend + policy/security suites |

Default `addopts` excludes all real markers (same pattern as `browser_real`, `windows_real`).

## Modes

```powershell
$env:JARVIS_VISION_MODE = "fake"        # default under pytest
# $env:JARVIS_VISION_MODE = "auto"      # WGC → PrintWindow (requires PyWinRT)
# $env:JARVIS_VISION_MODE = "wgc"       # WGC only
# $env:JARVIS_VISION_MODE = "printwindow"
$env:JARVIS_VISION_CAPTURE_MODE = "auto"  # resolver when building stack directly
$env:JARVIS_WINDOWS_MODE = "fake"         # paired with vision offline tests
```

Production default when unset: `auto`. Pytest default when unset: `fake`.

## PyWinRT install note

Real WGC requires winrt packages from the spike ([PHASE_9_WGC_SPIKE.md](PHASE_9_WGC_SPIKE.md)):

```powershell
uv pip install winrt-runtime winrt-Windows.Graphics.Capture `
  winrt-Windows.Graphics.Capture.Interop winrt-Windows.Graphics.DirectX `
  winrt-Windows.Graphics.DirectX.Direct3D11 winrt-Windows.Graphics.Imaging `
  winrt-Windows.Storage.Streams winrt-Windows.Foundation `
  winrt-Windows.Foundation.Collections winrt-Windows.AI.MachineLearning
```

If PyWinRT missing, `_build_vision()` degrades to fake backend with warning.

## Fixtures

| Path | Role |
|------|------|
| `tests/fixtures/vision_windows.py` | Fake windows, sensitive/injection fixtures, SQLite PNG assert |
| `tests/fixtures/vision_submit.py` | `vision_inspect` helper |

## Offline suites (default CI)

| Suite | Path | Network? |
|-------|------|----------|
| Integration | `tests/integration/test_phase9_vision.py` | No |
| E2E offline | `tests/integration/test_phase9_vision_e2e.py` | No |
| Privacy / adversarial | `tests/security/test_phase9_vision_privacy.py` | No |
| Unit policy | `tests/unit/test_phase9_capture_policy.py` | No |
| Unit capabilities | `tests/unit/test_phase9_capabilities.py` | No |
| Unit change detector | `tests/unit/test_phase9_change_detector.py` | No |
| Contracts | `tests/contracts/test_vision_tool_catalog.py` | No |

## Real suites (opt-in)

```powershell
$env:JARVIS_WINDOWS_MODE = "real"
$env:JARVIS_VISION_MODE = "auto"
pytest -m vision_real

pytest -m wgc_real

$env:CURSOR_API_KEY = "..."
$env:JARVIS_ALLOW_CURSOR_VISION_REAL = "1"
pytest -m cursor_vision_real
pytest -m cursor_vision_capability_real
```

### vision_real vs wgc_real

| Marker | Proves |
|--------|--------|
| `vision_real` | End-to-end inspect on real apps; **may** use PrintWindow if WGC unavailable |
| `wgc_real` | WGC backend specifically (`build_vision_stack(mode="wgc")`) |

Provenance always includes `backend_id` — degraded PrintWindow recorded explicitly.

## Coverage expectations

| Area | Offline tests |
|------|---------------|
| Capture lifecycle + dispose | `test_capture_lifecycle_and_dispose_clears_bytes` |
| TOCTOU | `test_capture_target_changed_on_revalidate` |
| UIA-first | `test_uia_first_structural_path_without_image` |
| Grounding no action | `test_grounding_without_ui_invoke` |
| Injection | `test_visual_prompt_injection_does_not_expand_permissions` |
| Sensitive deny | `test_sensitive_window_denied` |
| Capability gate | `test_ai_release_blocked_when_capability_unknown` |
| SQLite no PNG | `test_sqlite_metadata_has_no_image_bytes` |
| No PNG endpoint | `test_no_png_image_endpoint` |
| Rate / size | `test_rate_and_size_limits` |

## Dev endpoint

`POST /v1/vision/dev/save-test-capture` — only when `JARVIS_VISION_MODE=fake` (403 otherwise).

## Related

[PHASE_9_IMPLEMENTATION.md](PHASE_9_IMPLEMENTATION.md), [LOCAL_DEVELOPMENT.md](LOCAL_DEVELOPMENT.md), [THREAT_MODEL_PHASE_9.md](THREAT_MODEL_PHASE_9.md).
