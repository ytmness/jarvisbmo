# PHASE_11_TESTING

## Default (offline)

`tests/unit/test_phase11_learned_skills.py` — contratos, teach lifecycle, aliases, enrollment fake, risk, policy keys, ambiguity, corrections, validators, security, router order.

## Markers reales

```
pytest -m learned_skills_real
pytest -m application_enrollment_real
```

- `learned_skills_real`: Calculator + Notepad + volume, persist/reload/execute, cleanup.
- `application_enrollment_real`: fixture inocua, sin apps personales permanentes.

## E2E manual

1. Alias Calculator vía teach directo + restart + trigger sin Cursor.  
2. Workflow multi-step teach-by-demo.  
3. Corrección “editor → Cursor”.  
4. Enrollment Spotify (si instalado) o respuesta not_found.
