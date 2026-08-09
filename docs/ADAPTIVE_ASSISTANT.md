# ADAPTIVE_ASSISTANT

Jarvis puede **proponer** aprendizaje; nunca aprender en silencio comportamiento persistente.

## Qué puede proponerse (con confirmación)

Aliases, apps preferidas, workflows, preferencias de persona/respuesta, notas de memoria, shortcuts.

## Qué nunca aprende en silencio

Passwords, credenciales, decisiones de seguridad, expansiones de permisos, executable paths, código, shell.

## Config

`adaptive_suggestions_enabled` default **false**.

## Stats

`AssistantAdaptationStats` vía `/v1/learning/status` y `jarvis-diag learning-status`.
