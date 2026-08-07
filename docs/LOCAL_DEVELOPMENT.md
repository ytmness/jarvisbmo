# LOCAL_DEVELOPMENT.md

## Requisitos verificados (2026-08-06)

| Tool | Versión |
|---|---|
| Windows | 11 Pro |
| Git | 2.52.0 |
| Node.js | v24.13.0 |
| npm | 11.6.2 |
| uv | 0.11.29 |
| CPython (proyecto) | 3.12.13 (gestionado por uv → `.venv`) |
| Graphify | 0.9.20 |
| FFmpeg | disponible |

Python del sistema / alias de Microsoft Store **no** se usa. El intérprete del proyecto es `.venv\Scripts\python.exe`.

## Bootstrap

```powershell
cd $env:USERPROFILE\Documents\Projects\Jarvis
.\scripts\bootstrap.ps1
```

Esto:

1. Asegura Python 3.12.13 vía `uv`
2. Crea/actualiza `.venv`
3. `uv sync --all-packages --group dev`
4. `npm install`
5. Aplica migraciones SQLite en `data/database/jarvis.sqlite3`

## Arranque del core

```powershell
.\scripts\dev.ps1
# equivalente:
.\.venv\Scripts\jarvis-core.exe --host 127.0.0.1 --port 8741
```

Solo acepta host loopback (`127.0.0.1`, `localhost`, `::1`).

## CLI diagnóstico

```powershell
.\.venv\Scripts\jarvis-diag.exe health
.\.venv\Scripts\jarvis-diag.exe session-new
# exporta JARVIS_SESSION_ID / JARVIS_SESSION_TOKEN en stderr
$env:JARVIS_SESSION_ID="..."
$env:JARVIS_SESSION_TOKEN="..."
.\.venv\Scripts\jarvis-diag.exe state
.\.venv\Scripts\jarvis-diag.exe request diagnostics.echo --risk L0 --args '{\"message\":\"hola\"}'
.\.venv\Scripts\jarvis-diag.exe audit
```

## Tests

```powershell
.\scripts\test.ps1
# o
.\.venv\Scripts\python.exe -m pytest -q
npm test
```

## Datos locales

- DB: `data/database/*.sqlite3` (gitignored)
- Logs: `data/logs/*.jsonl` (gitignored)
- Solo se versionan `.gitkeep` y migraciones SQL

## Adaptador simulado

```powershell
node --import tsx services/cursor-adapter/src/index.ts
# habla NDJSON por stdin/stdout; ver fixtures en services/cursor-adapter/fixtures/
```
