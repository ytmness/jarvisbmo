# DECISIONS.md — ADRs

## ADR-0001 — Nueve estados canónicos

**Contexto:** `ARCHITECTURE.md` mencionaba 4–5 estados de UI.  
**Decisión:** Adoptar 9 estados (`IDLE…ERROR`) como máquina canónica.  
**Consecuencia:** Actualizar ARCHITECTURE §9 para apuntar a `CONTRACTS.md`. UI futura puede agrupar estados.

## ADR-0002 — Namespace `diagnostics.*`

**Contexto:** TOOL_CATALOG no listaba tools diagnósticas.  
**Decisión:** Añadir tools `diagnostics.*` como **dev-only**, fuera del cupo de 15 del MVP de producto, deshabilitables por configuración futura.  
**Consecuencia:** Actualizar TOOL_CATALOG con sección diagnóstica.

## ADR-0003 — Motor L3 sin tools L3

**Contexto:** PERMISSIONS define L3/L4.  
**Decisión:** El motor implementa denegación L3/L4; ninguna tool L3 registrada en Fase 1.  
**Consecuencia:** Coherente con “L3 no expuesto”.

## ADR-0004 — Subproceso node del adapter

**Contexto:** Prohibición general de shell arbitrario.  
**Decisión:** Permitir un único `asyncio.create_subprocess_exec` / spawn con argv fijo hacia el adaptador simulado.  
**Consecuencia:** Documentado en threat model; tests prohíben `shell=True`.

## ADR-0005 — Python vía uv 3.12.13

**Contexto:** Alias Store de `python` sin intérprete real.  
**Decisión:** `uv python install 3.12.13` + `.venv` + `.python-version`.  
**Consecuencia:** Docs de desarrollo actualizados; sin instalación admin.

## ADR-0006 — TTL de confirmación = 60s (visual)

**Estado:** Superado parcialmente por ADR-0010 (TTL por canal). Valor visual sigue en 60s.

## ADR-0007 — Rama por defecto `main`

**Decisión:** Renombrar `master` → `main` (local; sin publicar).

## ADR-0008 — Gating de `diagnostics.*` por entorno

**Decisión:** `JARVIS_ENV=production` omite el registro de `diagnostics.*`. Development/test los incluyen.

## ADR-0009 — Persistencia por allowlist de eventos

**Contexto:** `bus.subscribe(None, persist)` guardaría transcripciones.  
**Decisión:** Solo event_types allowlisted; redactor elimina texto/PCM.

## ADR-0010 — TTL por canal de confirmación

**Decisión:** `voice=30s`, `visual=60s`.

## ADR-0011 — Gramática verbal distinta del challenge visual

**Decisión:** voz usa `confirmar`/`cancelar`…; visual mantiene `confirmo <tool>`.

## ADR-0012 — SAPI por COM (pywin32)

**Decisión:** TTS vía `SAPI.SpVoice`; prohibido PowerShell interpolado / Piper en MVP.

## ADR-0013 — Corpus de evaluación local

**Decisión:** `data/audio-eval/` gitignored; generado con Sabina para benchmark CPU.
