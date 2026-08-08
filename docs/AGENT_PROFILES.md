# Perfiles de agente

## general-assistant

- Workspace vacío aislado
- `tools: [mcp]` + denylist amplia (shell/task/edit/read/...)
- Sin red / shell / write
- Store en memoria
- Modelo default: Auto/cost si Router existe; si no, `composer-2.5`
- `instructions`: identidad Jarvis + estilo hablado breve (2–5 frases, sin markdown). Solo este perfil las lleva por defecto (ADR-0094).

## developer-assistant

- Workspace sembrado desde fixture sandbox
- Lectura permitida (`read/grep/glob/ls/mcp`)
- Write/shell/task denegados
- Modelo default: Auto/balanced si Router existe; fallback `composer-2.5`
- Sin `instructions` de identidad hablada (perfil de código, no de voz)

## conversation-fast

- Perfil de conversación de voz (Fase 10): latencia y ack breves frente a profundidad de código.
- Modelo resuelto contra `ModelCatalog` (selección de usuario / Router); no hardcodea un id fantasma.
- Alineado a `JarvisPersona` / `VoicePersona` y `ResponseStylePolicy` (TERSE en intents deterministas).
- Tools vía allowlist del perfil + manifiesto inyectado; fast path local sigue pasando por broker/política.
- No altera los perfiles de Developer Mode (`developer-assistant` / implementer / reviewer).

Los permisos del perfil nunca los decide el modelo.
