# PHASE_10_TESTING.md — Pruebas Fase 10

**Estado:** En progreso  
**Complementa:** [CONVERSATIONAL_UX_TESTING.md](CONVERSATIONAL_UX_TESTING.md)

## Suites unitarias (offline, default)

| Archivo | Cobertura |
|---------|-----------|
| `tests/unit/test_phase10_conversational_ux.py` | Perfil `conversation-fast`, IntentRouter fast path, wake PTT, rechazo `hey_jarvis`, capability/deferred |
| `tests/unit/test_phase10_noise_barge.py` | Anti-eco / barge-in keyword vs ruido |

```powershell
pytest tests/unit/test_phase10_conversational_ux.py tests/unit/test_phase10_noise_barge.py -q
```

## Criterios F10 (Acceptance)

Ver [ACCEPTANCE_CRITERIA.md](ACCEPTANCE_CRITERIA.md) §8g — IDs `F10-01`…`F10-08` (pueden permanecer `Pending` hasta cierre).

## Markers

| Marker | Default | Notas |
|--------|---------|-------|
| (sin marker) | seleccionado | Unitarios Phase 10 |
| `conversational_real` | intended / opt-in | Hardware + modos reales |
| `conversation_cursor_real` | **deferred** | Tras rotación `CURSOR_API_KEY` |
| `hardware` / `cursor_real` | deseleccionados | addopts existentes |

## Guion humano integrado

1. `.\scripts\run-integrated.ps1`
2. `jarvis-diag session-new` + `capability-matrix`
3. Guion 10 pasos en CONVERSATIONAL_UX_TESTING (PTT → Calculator → volumen → ventana → web → memoria → visión → barge-in → sleep)
4. `jarvis-diag voice-trace` — verificar `speech_end_to_first_audio`

## Seguridad regresiva

- Wake NC / `hey_jarvis` no carga
- Fast path aún pasa policy tests
- Sin PNG/vision coords nuevas
- Eventos sin prompts/secretos

## Referencias

[THREAT_MODEL_PHASE_10.md](THREAT_MODEL_PHASE_10.md), [PHASE_10_CLOSE_REPORT.md](PHASE_10_CLOSE_REPORT.md).
