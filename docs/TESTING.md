# TESTING.md

## Suites

| Suite | Ruta | Cobertura principal |
|---|---|---|
| Unit | `tests/unit/` | contratos, state machine, policy, broker, sanitización |
| Integration | `tests/integration/` | SQLite, API ASGI, adapter simulado |
| Contracts | `tests/contracts/` | fixtures JSON compartidos |
| Security | `tests/security/` | bind, shell, tools no registradas, policy-before-exec, gitignore data |
| TS contracts | `packages/contracts/ts` | zod/ajv |
| TS adapter | `services/cursor-adapter` | fixtures |

## Ejecución

```powershell
.\scripts\test.ps1
```

Resultado de referencia (2026-08-06): **40 passed** (pytest) + **5 passed** (vitest).

## Criterios de seguridad ejercidos

- Rechazo de host `0.0.0.0`
- AST scan sin `shell=True` / `eval` / `exec` / `os.system`
- Tool no registrada → no ejecución
- `policy.decided` antes de `tool.started`
- Redacción de secretos
- Confirmación one-shot y hash de argumentos
