# LEARNED_ALIASES

`LearnedAlias` mapea frases cortas a targets canónicos sin crear un workflow completo.

Ejemplo: `música` → `application_id=spotify`.

Se resuelven dentro de IntentRouter al interpretar `abre/cierra/enfoca X` y vía `LearnedBehaviorResolver`.

Persistencia: tabla `learned_aliases` + API `/v1/learning/vocabulary`.
