# Fase 4 — Implementación (Windows Control Plane)

## Alcance

Capacidades reales limitadas sobre Windows: listar/enfocar ventanas, abrir apps del registry, cierre seguro, inspección/find UIA, volumen master, mutaciones UIA solo con manifest.

**Fuera de alcance:** coordenadas, mouse/teclado sintético, visión, browser, Obsidian, shell libre, elevation, paths libres.

## Stack

| Pieza | Versión | Licencia |
|-------|---------|----------|
| pywinauto | 0.6.9 | BSD-3 |
| pywin32 | 312 | PSF |
| comtypes | 1.4.16 | MIT |
| pycaw | 20251023 | MIT |

## Frontera

`cursor-adapter` / `jarvis_core` → `WindowsControlService` → `WindowsAutomationBackend` → pywin*.

Ids canónicos: `window.*`, `app.*`, `ui.*`, `audio.volume.*` (sin aliases `windows.*`).

## Graphify

Ver `docs/GRAPHIFY_PHASE_4.md` (delta vs 806/1617).
