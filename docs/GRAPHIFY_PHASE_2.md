# Graphify — Fase 2

## Extracción

```powershell
graphify extract . --mode deep --code-only
graphify cluster-only .
```

## Métricas

| Fase | Nodos | Edges |
|------|------:|------:|
| Fase 1 (baseline) | 382 | 802 |
| Fase 2 | 642 | 1367 |
| Δ | +260 | +565 |

## Componentes detectados

Se espera cobertura de:

- `jarvis_audio` pipeline / ports / ring buffer / voice confirm
- captura sounddevice + VAD silero + faster-whisper + SAPI
- contratos `jarvis_audio_contracts`
- core (`AppContext`, API audio, `audit_policy`)
- policy TTL + tool registry gating

## Notas

- Fixtures/JSON schema no aportan nodos AST (esperado).
- SQL sin `tree_sitter_sql` no entra al grafo (opcional).
- Sin acoplamientos inesperados a proveedores de IA de pago ni wake word.
