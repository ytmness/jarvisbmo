# Action Verification

Toda mutación produce `ActionReceipt` + `verification ∈ {verified, unverified, failed}`.

`unverified` ≠ éxito (`ToolResult.status=partial`, `ACTION_UNVERIFIED`).

Ejemplos: open→ventana presente; focus→foreground; volume→readback ±2; close→desaparece o `USER_DECISION_REQUIRED`.
