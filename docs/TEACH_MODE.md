# TEACH_MODE

Teach Mode guía al usuario para crear `LearnedSkill` de forma conversacional.

## Estados

`CREATED → LISTENING → BUILDING → PREVIEW → WAITING_CONFIRMATION → SAVED | CANCELLED | FAILED`

## Activación

Frases: “aprende esto”, “te voy a enseñar”, “quiero crear una rutina”, “recuerda que cuando diga…”.

## Modos

1. **Directo:** “Cuando diga ‘abre música’, abre Spotify.” → compile → preview → confirm → save  
2. **Demostración:** mientras TeachMode está activo, cada acción canónica ejecutada por Jarvis se graba (no mouse/teclas) → “terminé” → preview → confirm  
3. **Corrección:** “Cuando digo X me refiero a Y” → proposal → confirm

## Comandos locales

`cancela`, `quita el último paso`, `qué llevamos`, `empieza de nuevo`, `terminé`, `guárdalo como X`

## Autoridad

Solo `LearningAuthority.LOCAL_USER_EXPLICIT`. Web/Memory/Vision no pueden iniciar enseñanza persistente.
