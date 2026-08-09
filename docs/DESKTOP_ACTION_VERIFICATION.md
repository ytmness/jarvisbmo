# DESKTOP_ACTION_VERIFICATION

Semántica F12 → `VerificationStatus`:

| Semántica | VerificationStatus |
|---|---|
| ACTION_VERIFIED | verified |
| ACTION_EXECUTED_UNVERIFIED | unverified |
| ACTION_FAILED | failed |
| TARGET_CHANGED | failed (+ UI_ELEMENT_STALE / UIA_TARGET_CHANGED) |

Métodos: `verify_invoke`, `verify_set_value` (read-back ValuePattern), `verify_select`, `verify_toggle`.

Postconditions del manifest se aplican cuando son observables; si se declaran pero no se leen → EXECUTED_UNVERIFIED.
