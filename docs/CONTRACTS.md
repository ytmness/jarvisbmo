# CONTRACTS.md

## Fuente de verdad

1. Modelos Pydantic en `packages/contracts/src/jarvis_contracts/`
2. Export JSON Schema: `python -m jarvis_contracts.export_schemas` → `packages/contracts/schemas/`
3. Mirrors TypeScript (zod) en `packages/contracts/ts/src/index.ts`
4. Fixtures compartidos en `packages/contracts/fixtures/{valid,invalid}/`

Un test de contratos valida Pydantic + jsonschema; vitest valida zod (+ ajv cuando el schema existe).

## Versión

`contract_version = "1.0.0"` / `envelope_version = "1.0.0"`

## Estados del asistente

`IDLE`, `LISTENING`, `TRANSCRIBING`, `THINKING`, `WAITING_CONFIRMATION`, `EXECUTING`, `SPEAKING`, `CANCELLED`, `ERROR`

Transiciones inválidas → `InvalidTransitionError` + evento `state.transition_rejected` **sin** mutar el estado.

## Identificadores

Prefijos opacos: `ses_`, `req_`, `run_`, `act_`, `cnf_`, `evt_`, `err_`, `idem_`. Nunca títulos de ventana ni nombres visibles.

## ToolRequest / ToolResult / PolicyDecision / EventEnvelope

Ver modelos en código y schemas JSON. `ToolResult.status` es unión discriminada:

`completed | policy_denied | confirmation_required | cancelled | timeout | validation_error | internal_error | partial`

## Argument hash

SHA-256 sobre JSON canónico (claves ordenadas): `sha256:<hex>`. Las confirmaciones se vinculan a este hash.
