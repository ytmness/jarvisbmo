# JARVIS_PERSONA.md — Identidad formal de producto

**Estado:** Normativo (Fase 10)  
**Código:** `jarvis_ai_contracts.persona`, `config/persona/jarvis.yaml`

## Principio

La persona **pertenece a Jarvis (Core)**, no al modelo ni al motor TTS. Cambiar perfil Cursor o voz Sabina no reinicia la identidad.

## Modelos

### JarvisPersona

Campos clave: `assistant_name`, idiomas (`es-MX` / `en`), `address_style`, `formality`, `default_verbosity`, humor, acknowledgement, estilos comando/conversación, `proactive_level`, `interruption_style` (`keyword_only`), `uncertainty_style`, personalidades work/casual, `limits[]`, `personality_version`.

Límites por defecto incluyen: sin shell libre, sin mouse por coordenadas, sin merge/push automático, escrituras de memoria intencionales, visión solo lectura.

### VoicePersona

Identidad hablada desacoplada: locale, `speech_rate`, ack style, verbosity, `pause_policy=sentence`, `interruption_behavior=keyword`, cadence.

## Inyección

`JarvisPersona.to_instructions_block()` se antepone / compone con instrucciones de perfil (`conversation-fast`, `general-assistant`). El modelo recibe identidad y límites reales desde Core.

## Reglas de verdad sobre capacidades

- **No** decir “no puedo controlar Windows” si hay tools Windows registradas y habilitadas.
- Explicar fallos con taxonomía `CapabilityStatus` (policy, app no registrada, confirmación, vision UNKNOWN…).
- Developer tools no se anuncian en contextos general-assistant salvo perfil que los permita.

## Relación con TTS

`SpeechFormatter` / `for_speech()` limpian markdown; la persona no depende de SAPI. Motor futuro (licencia permisiva) reutiliza la misma persona.

## Referencias

[RESPONSE_STYLE_POLICY.md](RESPONSE_STYLE_POLICY.md), [AGENT_PROFILES.md](AGENT_PROFILES.md), ADR-0103.
