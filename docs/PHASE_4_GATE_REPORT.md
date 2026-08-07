# Phase 4 Gate Report

Date: 2026-08-07

## Preconditions

- Working tree: clean on `main` at `914b800`
- Cursor credential rotation: **pending** (user confirmed not yet rotated; recorded as open risk; value never printed)

## `pytest -m windows_real`

| Item | Value |
|------|-------|
| Command | `JARVIS_WINDOWS_MODE=real pytest -m windows_real -v` |
| Selected | 1 |
| Passed | 1 |
| Failed | 0 |
| Skipped | 0 |
| Deselected | 97 |
| Duration | ~2.0s |

Test: `tests/windows_real/test_windows_real_smoke.py::test_real_calculator_and_volume_restore`

## Applications exercised

- Calculator (`CalculatorApp.exe`) — open, focus, UIA inspect, close-safe (L2 confirmation)

## Volume

- Target temporarily set to 35 (or 36 if previous was 35)
- Restored to prior level in `finally`
- Post-gate readback: recorded at gate time via pycaw EndpointVolume

## Residual processes / windows

- Immediately after the suite, residual `CalculatorApp` (pid 5348) and `Notepad` (pid 8524) were observed; attributable to earlier spike leftovers, not a failed `windows_real` assertion (suite passed).
- Cleanup attempt: `PostMessage(WM_CLOSE)` on all windows for those PIDs.
  - Notepad exposed a visible untitled/SSH document window → expected save dialog; **no Save/Don't Save choice made** (`USER_DECISION_REQUIRED` discipline preserved).
  - CalculatorApp had only IME/MSCTFIME helper windows (no top-level Calculator UI) after the suite.
- Volume post-gate: level=100, muted=True (matches restored state; mute was already true before).

## Functional fixes applied during gate

- None required (suite passed without relaxing policy)

## Open risks carried into Phase 5

1. Cursor API key still needs rotation by the user.
2. Obsidian is not installed on this machine (`obsidian_real` will skip).
