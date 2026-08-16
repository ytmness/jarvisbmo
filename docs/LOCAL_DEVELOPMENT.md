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
| Graphify (developer global) | 0.9.20 |
| Graphify (Jarvis runtime pin) | 0.9.34 (`data/runtime/tools/graphify`) |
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

`jarvis-core` y `jarvis-interactive` cargan el `.env` de la raíz del repo al arrancar (no pisan variables ya definidas en el proceso). No hace falta exportar `GEMINI_API_KEY` a mano cada vez.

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
$env:JARVIS_AUDIO_MODE="fake"
$env:JARVIS_WINDOWS_MODE="fake"
$env:JARVIS_ENV="test"
.\scripts\test.ps1
# o
.\.venv\Scripts\python.exe -m pytest -q
npm test
```

Suite hardware (manual): `pytest tests/hardware -m hardware`.

## Audio (Fase 2)

Ver `AUDIO_ARCHITECTURE.md` y `CONVERSATIONAL_UX.md`. Variables: `JARVIS_AUDIO_MODE=fake|hardware`, `JARVIS_WHISPER_MODEL`, `JARVIS_VOICE_DEBUG=1` (devuelve transcripción y respuesta en el cuerpo HTTP para depurar; nunca se persiste), `JARVIS_WAKE_MODE=push_to_talk|fake`, `JARVIS_TTS_STREAM=1` (TTS incremental por oraciones), `JARVIS_CONVERSATION_IDLE_MS`. Arranque integrado: `scripts/run-integrated.ps1`. Diagnóstico UX: `jarvis-diag voice-trace`, `jarvis-diag capability-matrix`.

### Fase 11 — Learned Skills

```powershell
.\.venv\Scripts\jarvis-diag.exe learning-status
.\.venv\Scripts\jarvis-diag.exe skills
.\.venv\Scripts\jarvis-diag.exe vocabulary
# Teach via interactive:
.\.venv\Scripts\jarvis-interactive.exe --text "aprende una rutina" --text "modo prueba" --text "abre la calculadora" --text "terminé" --text "sí"
```

Skills de usuario viven en `data/skills/` (gitignored). Apps aprendidas en `data/windows/apps/`. Markers opt-in: `learned_skills_real`, `application_enrollment_real`.

### Fase 12 — Safe Desktop Actions

```powershell
.\.venv\Scripts\jarvis-diag.exe desktop-plan "calcula 25 por 4"
.\.venv\Scripts\jarvis-diag.exe desktop-capabilities
.\.venv\Scripts\jarvis-diag.exe ui-ground --referenced-name "Clear"
```

Manifests built-in: `config/windows/manifests/calculator.yaml`, `notepad.yaml`. Overlays UIA aprendidos: `data/windows/apps/*.uia.yaml`. Markers: `desktop_actions_real`, `visual_grounding_real`.

## Cursor SDK (Fase 3)

```powershell
$env:JARVIS_CURSOR_MODE = "simulated"   # default en tests
# $env:JARVIS_CURSOR_MODE = "real"
# $env:CURSOR_API_KEY = "crsr_..."       # solo en entorno; nunca commit
```

## Windows Control (Fase 4)

```powershell
$env:JARVIS_WINDOWS_MODE = "fake"   # default en tests
# $env:JARVIS_WINDOWS_MODE = "real"
# .\.venv\Scripts\python.exe scripts\windows_spike.py
# pytest -m windows_real
```

Ver `WINDOWS_TESTING.md` y `PHASE_4_IMPLEMENTATION.md`.

## Memory / Obsidian (Fase 5)

```powershell
$env:JARVIS_MEMORY_MODE = "fake"       # default en tests
# $env:JARVIS_MEMORY_MODE = "markdown"
# $env:JARVIS_MEMORY_VAULT_PATH = "$env:USERPROFILE\Documents\Jarvis Vault"
# jarvis-diag memory-init
# jarvis-diag memory-search "Graphify"
# pytest -m memory_real
# pytest -m obsidian_real
```

Ver `MEMORY_TESTING.md` y `PHASE_5_IMPLEMENTATION.md`.

## Code graph / Graphify (Fase 6)

```powershell
# Install isolated runtime (does NOT touch global Graphify)
pwsh -File scripts/install-graphify-runtime.ps1

$env:JARVIS_GRAPH_MODE = "fake"        # default tests
# $env:JARVIS_GRAPH_MODE = "graphify"  # real isolated runtime
# jarvis-diag graph-runtime-status
# jarvis-diag graph-build jarvis
# jarvis-diag graph-query jarvis "ToolBroker"
# pytest -m graphify_real
```

Ver `GRAPHIFY_RUNTIME.md`, `GRAPH_TESTING.md` y `PHASE_6_IMPLEMENTATION.md`.

## Developer Mode (Fase 7)

```powershell
$env:JARVIS_GIT_MODE = "fake"          # default tests
$env:JARVIS_COMMAND_MODE = "fake"      # FakeCommandRunner
# $env:JARVIS_GIT_MODE = "real"
# $env:JARVIS_COMMAND_MODE = "real"
# $env:JARVIS_WORKTREE_ROOT = "$env:LOCALAPPDATA\ArchStack\Jarvis\worktrees"
# jarvis-diag dev-status
# jarvis-diag dev-projects
# jarvis-diag dev-plan --project fixture-discounts --request "Fix discount edge case"
# jarvis-diag dev-session <id>
# pytest -m developer_real
# pytest -m cursor_developer_real   # after CURSOR_API_KEY rotation
```

Markers: `developer_real` (Git/worktrees reales + adapter simulado), `cursor_developer_real` (Cursor SDK real; deseleccionado hasta rotación de credencial).

Ver `DEVELOPER_TESTING.md`, `PHASE_7_IMPLEMENTATION.md` y `WORKTREE_SECURITY.md`.

## Browser Plane (Fase 8)

```powershell
# Install isolated Chromium (does NOT touch personal Chrome/Edge)
pwsh -File scripts/install-playwright-runtime.ps1
# pwsh -File scripts/remove-playwright-runtime.ps1

$env:JARVIS_BROWSER_MODE = "fake"          # default under pytest / offline
# $env:JARVIS_BROWSER_MODE = "playwright"  # requires verified runtime install
# jarvis-diag browser-status
# jarvis-diag browser-runtime-status
# jarvis-diag browser-open --url "https://example.com"
# jarvis-diag browser-search --query "playwright python"
# pytest -m browser_real                   # deselected by default addopts
```

Pin: `playwright==1.61.0` in `config/toolchain/playwright.toml` (Chromium only). Marker: `browser_real` (HTTPS públicas con Chromium aislado; opt-in).

Ver `PLAYWRIGHT_RUNTIME.md`, `BROWSER_TESTING.md`, `BROWSER_ARCHITECTURE.md` y `PHASE_8_IMPLEMENTATION.md`.

## Desktop Vision (Fase 9)

```powershell
$env:JARVIS_VISION_MODE = "fake"          # default under pytest / offline
# $env:JARVIS_VISION_MODE = "auto"        # WGC → PrintWindow (requires PyWinRT)
# $env:JARVIS_VISION_MODE = "wgc"
# $env:JARVIS_VISION_MODE = "printwindow"
# $env:JARVIS_VISION_CAPTURE_MODE = "auto"  # resolver direct build
# jarvis-diag vision-status
# pytest -m vision_real                   # deselected by default
# pytest -m wgc_real
# pytest -m cursor_vision_real              # after CURSOR_API_KEY rotation
# pytest -m cursor_vision_capability_real
```

PyWinRT packages (WGC): see install list in [VISION_TESTING.md](VISION_TESTING.md) and [PHASE_9_WGC_SPIKE.md](PHASE_9_WGC_SPIKE.md). If missing, core degrades to fake backend.

Markers: `vision_real` (real apps; may use PrintWindow degraded), `wgc_real` (WGC smoke), `cursor_vision_*` (Cursor multimodal / probe; deselected until credential rotation).

Ver `VISION_TESTING.md`, `VISION_ARCHITECTURE.md` y `PHASE_9_IMPLEMENTATION.md`.

CLI:

```powershell
jarvis-diag cursor-status
jarvis-diag cursor-auth-check
jarvis-diag cursor-models
jarvis-diag cursor-profiles
jarvis-diag cursor-ask "Responde solo: hola"
jarvis-diag cursor-usage
jarvis-diag windows-status
jarvis-diag apps
jarvis-diag windows
jarvis-diag volume
```

Adapter manual:

```powershell
$env:JARVIS_CURSOR_MODE = "simulated"
node --import tsx services/cursor-adapter/src/index.ts
# habla NDJSON v2 por stdin/stdout
```

Tests reales:

```powershell
$env:CURSOR_API_KEY = "..."
$env:JARVIS_CURSOR_MODE = "real"
pytest -m cursor_real

$env:JARVIS_WINDOWS_MODE = "real"
pytest -m windows_real
```

```powershell
$env:JARVIS_ENV="development"
$env:JARVIS_WHISPER_MODEL="small"
.\.venv\Scripts\jarvis-diag.exe audio-devices
.\.venv\Scripts\jarvis-diag.exe audio-voices
.\.venv\Scripts\jarvis-diag.exe voice-demo --text "Hola, soy Jarvis"
.\.venv\Scripts\python.exe scripts\whisper_models.py list
.\.venv\Scripts\python.exe scripts\audio_benchmark.py --generate-only
```

Ver [AUDIO_ARCHITECTURE.md](AUDIO_ARCHITECTURE.md) y [LOCAL_MODELS.md](LOCAL_MODELS.md).

## Conversation Runtime / Interactive (Fase 10)

Arranque integrado (modos reales cuando el entorno lo permite):

```powershell
.\scripts\run-integrated.ps1
# entry prevista: jarvis-interactive (mismo contrato de modos + advertencia de fakes)
```

Timeouts de conversación (`ConversationSession`):

| Variable de entorno | Campo | Default |
|---|---|---|
| `JARVIS_CONVERSATION_FOLLOWUP_TIMEOUT_SECONDS` | `conversation_followup_timeout_seconds` | 45 |
| `JARVIS_CONVERSATION_IDLE_SLEEP_SECONDS` | `conversation_idle_sleep_seconds` | 90 |

Wake: `JARVIS_WAKE_MODE=push_to_talk` (default). Diagnóstico:

```powershell
.\.venv\Scripts\jarvis-diag.exe capability-matrix
.\.venv\Scripts\jarvis-diag.exe voice-trace
.\.venv\Scripts\jarvis-diag.exe audio-ptt
```

Si hay backends `fake`/`simulated`, el runtime emite `INTERACTIVE_RUNTIME_HAS_FAKE_BACKENDS`. Marker Cursor real de conversación (`conversation_cursor_real`) permanece diferido hasta rotación de credencial.

Ver [INTERACTIVE_RUNTIME.md](INTERACTIVE_RUNTIME.md), [CONVERSATIONAL_UX_TESTING.md](CONVERSATIONAL_UX_TESTING.md), [PHASE_10_IMPLEMENTATION.md](PHASE_10_IMPLEMENTATION.md).

## Datos locales

- DB: `data/database/*.sqlite3` (gitignored)
- Logs: `data/logs/*.jsonl` (gitignored)
- Modelos: `data/models/whisper/` (gitignored)
- Eval audio: `data/audio-eval/` (gitignored)
- Solo se versionan `.gitkeep` y migraciones SQL

## Adaptador simulado

```powershell
node --import tsx services/cursor-adapter/src/index.ts
# habla NDJSON por stdin/stdout; ver fixtures en services/cursor-adapter/fixtures/
```
