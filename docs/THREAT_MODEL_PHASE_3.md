# Threat model — Fase 3

## Ajustes respecto a “local-only”

Todo local salvo la **inferencia explícita** enviada a Cursor (prompts/contexto del run). No hay otras APIs de modelos de pago.

## Amenazas y mitigaciones

1. **Abuso de tools del SDK** → allowlist/`disallowedTools`, deny `task`, custom tool único.
2. **Prompt injection** → proposals pasan por registry+policy; no autonomía.
3. **Exfiltración via Cursor** → workspaces aislados, settingSources vacío, no Documents/SSH.
4. **Fuga de API key** → solo env; redact en logs/adapter/audit; no endpoint de keys.
5. **Persistencia excesiva** → allowlist ADR-0009 + DROP_KEYS ampliados; sin prompt/response.
6. **Subagents / cloud** → deshabilitados.
7. **Sandbox Windows ausente** → degradación reportada; otras capas activas.
