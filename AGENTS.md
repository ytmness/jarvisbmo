# AGENTS.md — Instrucciones para agentes que trabajan en Jarvis

Este archivo aplica a cualquier agente de Cursor, humano o herramienta automatizada que edite este repositorio.

## Identidad del producto

Jarvis es un asistente de escritorio para Windows 11 de ArchStack LLC. El núcleo Python conserva la autoridad. Cursor nunca controla Windows directamente. Toda acción mutable pasa por el broker de herramientas y el motor de políticas.

## Lectura obligatoria antes de cambiar código

1. `docs/PRODUCT_SPEC.md`
2. `docs/ARCHITECTURE.md`
3. `docs/SECURITY_MODEL.md`
4. `docs/PERMISSIONS.md`
5. `docs/TOOL_CATALOG.md` (si tocas herramientas)
6. `docs/MEMORY_POLICY.md` (si tocas Obsidian o auditoría)
7. `docs/ACCEPTANCE_CRITERIA.md` (antes de declarar un hito listo)
8. `docs/MULTI_MODEL_CONVERSATION_ARCHITECTURE.md` (si tocas routing multi-modelo / backends de conversación)

## Reglas duras

- No inventes herramientas fuera de `docs/TOOL_CATALOG.md` sin actualizar primero ese documento y `docs/PERMISSIONS.md`.
- No conectes OpenAI, Anthropic, Gemini u otra API de IA de pago. Cursor es el único servicio de IA de pago. (Gemini Live queda diferido a Stage 2 y solo como backend de voz realtime; no está habilitado en Stage 1.)
- Voz, STT, TTS, Graphify, Obsidian (archivos), SQLite, automatización Windows y observabilidad deben ser locales o gratuitos.
- Backends realtime/deep nunca reciben ToolBroker, Windows, Browser ni FS mutable; solo proponen `ToolIntentProposal`.
- No ejecutes shell libre generado por un modelo. Solo tareas registradas.
- No almacenes audio completo, secretos ni capturas de pantalla de forma permanente por defecto.
- No expongas la API fuera de `127.0.0.1` / named pipes.
- No solicites privilegios de administrador al iniciar.
- No implementes visión, envío de mensajes, compras, borrado permanente ni UAC en el MVP.
- Ante ambigüedad en L2+, detente y pide confirmación contextual.

## Graphify

Cuando el repositorio contenga código:

1. Si no existe `graphify-out/graph.json`, ejecutar `graphify extract . --mode deep --code-only`.
2. Ante tareas de arquitectura o dependencias, usar `graphify query`, `graphify path` o `graphify explain` antes de búsquedas amplias.
3. Tras cambios estructurales, ejecutar `graphify update .`.
4. No usar `graphify watch .` desde el agente.

En Fase 0 no hay código de aplicación: no es necesario indexar todavía.

## Commits y secretos

- No commits con `.env`, API keys, bases SQLite, audio ni `node_modules`.
- No hagas commits a menos que el usuario lo pida (excepto la Fase 0, que sí autoriza el commit inicial documental).
- License: Proprietary — Copyright © 2026 ArchStack LLC.

## Idioma

Responder al usuario en español salvo que pida otro idioma. Código, identificadores de herramientas y esquemas JSON permanecen en inglés (`snake_case` / `camelCase` según el contrato documentado).

## Cursor Cloud specific instructions

Jarvis es un producto orientado a **Windows 11**, pero la VM del cloud agent es **Linux**. El núcleo Python y el `cursor-adapter` (TypeScript) sí corren en Linux en modos `fake`/`simulated`; los planos Windows/vision reales no.

**Toolchain (ya provisto por el update script):** `uv` (en `~/.local/bin`), Node 22, Python 3.12.13 en `.venv`. Los `scripts/*.ps1` son solo Windows; en Linux usa los equivalentes de abajo.

**Dependencias Python (gotcha):** varios paquetes son solo-Windows y NO tienen wheels de Linux (`pywin32`, `winrt-*`). Por eso el update script hace `uv sync ... --no-install-package` de esos paquetes. Un `uv sync --all-packages` "pelado" en Linux **falla** (build de `winrt-runtime` / sin wheel de `pywin32`). Los imports de esos módulos en el código son perezosos (dentro de funciones), así que los modos fake/simulated funcionan sin ellos.

**Correr la app (dev):**
- Core API (loopback obligatorio): `.venv/bin/jarvis-core --host 127.0.0.1 --port 8741`. Migra SQLite automáticamente al arrancar (`AppContext.create`); `data/database/` y `data/logs/` existen vía `.gitkeep`.
- Config por defecto en `.env` (`JARVIS_CURSOR_MODE=simulated`). Verifica con `GET /v1/health`.
- Flujo end-to-end: `POST /v1/sessions` → usar headers `X-Jarvis-Session`/`X-Jarvis-Token` → `POST /v1/requests` con `{"tool_id":"system.get_status","expected_risk":"L0","arguments":{}}`.
- `cursor-adapter` (servicio NDJSON stdio) se corre en dev con `npm run adapter` (usa `tsx`, no `dist`).

**Tests:**
- Python: `.venv/bin/python -m pytest -q`. En Linux, 5 módulos no se pueden **coleccionar** porque importan módulos solo-Windows (`winreg`/`win32con`) al cargar: `tests/vision_real`, `tests/application_enrollment_real`, `tests/learned_skills_real`, `tests/unit/test_phase11_learned_skills.py`, `tests/unit/test_phase12_desktop_actions.py`. Ejecuta con `--ignore` de esos 5 → **358 passed**. El resto de suites `*_real` están de-seleccionadas por marker igualmente (solo Windows).
- TS: `npm test` (vitest) → 4 + 7 tests pasan.

**Build (gotcha):** `npm run build` **falla** en `@jarvis/contracts` con `tsc`/`nodenext` (preexistente: `src/index.ts` reexporta `./audio`/`./ai` sin extensión `.js` y compila el `.test.ts`). No bloquea desarrollo: el runtime usa `tsx` y vitest transpila con esbuild. El build de `cursor-adapter` sí pasa.

**Graphify:** no está instalado en la VM Linux (los instaladores son `.ps1`). Si se necesita el grafo, degradar a inspección directa del código (regla de usuario #10).
