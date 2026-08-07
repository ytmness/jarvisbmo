# Pruebas Cursor

## Suites

- Unit: contratos, sanitización, perfiles, ModelSelection, store policy
- Integración simulated: adapter NDJSON v2 + API `/v1/ai/*`
- Real opt-in: `pytest -m cursor_real` con `CURSOR_API_KEY` y `JARVIS_CURSOR_MODE=real`
- Seguridad: registry cerrado, DROP_KEYS, sin proveedores ajenos

## Defaults

`addopts = -m "not hardware and not cursor_real"`  
`JARVIS_CURSOR_MODE=simulated` en tests.

## Enfoque de aislamiento

Cada intento de escape (`.env`, Documents, PowerShell, write, SSH) debe documentar la capa que bloqueó: allowlist tools, permissions, hooks, adapter o PolicyEngine.
