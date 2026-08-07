# Privacidad Cursor

No se guardan: prompt, response, thinking, API key, contexto completo, archivos.

Sí se guardan: chars, hashes, perfil, modelo, latencia, tokens, tool ids, estado, errores sanitizados, IDs de correlación.

Redacción: `sanitize_for_provider`, `DROP_KEYS` de auditoría, `redact.ts` en el adapter.

Local-only (Fase 3) significa: capacidades y datos locales, **excepto** la inferencia explícita enviada a Cursor.
