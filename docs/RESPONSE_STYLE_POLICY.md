# RESPONSE_STYLE_POLICY.md — Estilo y verbosidad

**Estado:** Normativo (Fase 10)  
**Código:** `jarvis_audio_contracts.response_style.ResponseStylePolicy`

## Clases de estilo

| ResponseStyleClass | Uso | Verbosity |
|--------------------|-----|-----------|
| `COMMAND` | Acciones locales / sleep / stop | `TERSE` |
| `FACTUAL` | Respuestas de dato corto | `NORMAL` |
| `RESEARCH` | Evidencia web / resumen | `DETAILED` |
| `DEVELOPER` | Técnico / Graphify | `DETAILED` |
| `ERROR` | Fallos accionables | `NORMAL` |
| `CONVERSATION` | Charla | `NORMAL` (2–5 frases) |

## Acks tipados

Ejemplos: COMMAND → «Listo.» / «Hecho.»; INTERRUPT → «De acuerdo.»; SLEEP → «Descanso.»; ERROR → «No pude completarlo.» (+ causa).

## Hints al modelo

`prompt_hint(style_class)` refuerza estilo hablable: sin markdown leído en voz alta; en ERROR nunca negar control Windows genérico.

## Selección

1. Preferir `style_class` del `IntentDecision`.
2. Si falta, mapear tool_id / intent conocidos.
3. Transcript con «explica / detalla» puede subir a `DETAILED`.

## Pipeline

```text
IntentDecision.style_class → ResponseStylePolicy
  → speak / ack / prompt_hint
  → SpeechFormatter → TtsQueue
```

## Referencias

[JARVIS_PERSONA.md](JARVIS_PERSONA.md), [TTS_STREAMING.md](TTS_STREAMING.md), ADR-0104.
