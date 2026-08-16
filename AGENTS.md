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
- No conectes OpenAI, Anthropic u otra API de IA de pago. Cursor es el proveedor de deep/código. Gemini Live es excepción solo como `RealtimeConversationBackend` (Stage 2A texto; Stage 2B harness PCM; Stage 2C `RealtimeVoiceSession` si `gemini_live`). Nunca recibe ToolBroker/Windows/Browser y nunca ejecuta tools.
- Voz, STT, TTS, Graphify, Obsidian (archivos), SQLite, automatización Windows y observabilidad deben ser locales o gratuitos.
- Backends realtime/deep nunca reciben ToolBroker, Windows, Browser ni FS mutable; solo proponen `ToolIntentProposal`.
- No meter PTT / `ConversationSession.run_turn` en `MultiModelDispatcher`. Texto usa `run_text_turn`. Voz CURRENT = Phase 10. Voz Gemini Live = `POST /v1/conversation/live/*` + `RealtimeVoiceSession` (no cablear `AudioPipeline.push_to_talk` a Gemini). El harness `/v1/diagnostics/live-audio` sigue siendo diagnóstico.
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
