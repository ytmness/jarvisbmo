# Graphify — Fase 4

## Delta

| Métrica | Fase 3 cierre | Fase 4 |
|---------|---------------|--------|
| Nodos | 806 | 1051 |
| Edges | 1617 | 2231 |
| Δ nodos | — | +245 |
| Δ edges | — | +614 |

## Cadena verificada

- `ToolBroker` ↔ `AppContext` ↔ `WindowsControlService`
- `WindowsControlService` → contratos → `WindowsAutomationBackend`
- `AiOrchestrator` conectado al grafo de tools (sin importar pywin*)

## Ausencia de bypasses (chequeo estático + grafo)

1. cursor-adapter ↛ pywinauto/pywin32/pycaw/comtypes
2. jarvis_core no importa win32 libs directamente (solo `jarvis_windows` / contracts)
3. HTTP `/v1/windows/*` → `submit_tool` → Broker (sin segundo path)
4. Tests de seguridad AST confirman ausencia de click_input/type_keys/SendInput/etc.

Script: `scripts/_graphify_phase4_check.py`
