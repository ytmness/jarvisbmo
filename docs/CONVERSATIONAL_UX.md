# CONVERSATIONAL_UX.md — Requisitos de producto (Fase 10)

**Estado:** Normativo (Fase 10 — Integration / Conversational UX)  
**Propietario:** ArchStack LLC  
**Última revisión:** 2026-08-08

---

## 1. Propósito

Definir los requisitos de producto para que Jarvis se sienta como un asistente personal integrado — no como un conjunto de componentes técnicos — sin ampliar las fronteras de seguridad ni la autonomía visual.

La Fase 10 precede a mayor autonomía y a acciones visuales. Cierra la brecha entre capacidades ya implementadas en el broker y la experiencia de voz conversacional.

---

## 2. Alcance

Incluye: ciclo de vida conversacional, latencia percibida, interrupciones por palabra clave, continuidad de memoria, consistencia de personalidad, errores de capacidad claros y el cableado del catálogo real hacia el modelo.

No incluye: Computer Use, clics por coordenadas, shell libre, navegación autenticada, merge/push automático, ni sustitución de PolicyEngine/ToolBroker.

---

## 3. Requisitos de producto

### 3.1 Latencia

| Métrica | Definición | Nota |
|---|---|---|
| `speech_end → first_audio` | Desde fin de utterance del usuario hasta el primer audio TTS audible | Métrica primaria percibida |
| Spans de `LatencyTrace` | `wake`, `speech_start`, `speech_end`, `transcription`, `routing`, `model_selection`, `cursor_first_token`, `tts_first_audio`, `total_perceived` | Persistidos en `audio_metrics`; evento `voice.latency.recorded` sin secretos ni prompts |

El camino rápido local no justifica saltarse el broker; sí justifica omitir el round-trip a Cursor cuando el intent es inequívoco.

### 3.2 Interruptibilidad

- Durante TTS, barge-in por **palabra clave** (ADR-0095): solo frases de stop (`detente`, `para`, `basta`, `deja de hablar`, etc.) cancelan la voz.
- Valores de gracia y umbral: `barge_in_grace_ms` 1500, `barge_in_min_energy` 0.085, VAD con `start_threshold + 0.45`.
- Cancelación en cascada de `TtsQueue` al detectar la palabra clave.
- Half-duplex en captura de turno; barge-in solo en estado de habla.

### 3.3 Conversación natural — estados

| Estado | Significado |
|---|---|
| `DORMANT` | Reposo real; sin pipeline de IA activo; consumo casi nulo hasta wake / PTT |
| `AWAKE` | Activado (wake o push-to-talk); listo para el primer utterance |
| `CONVERSATION_ACTIVE` | Turnos sucesivos sin repetir la palabra de activación |

`IDLE` se conserva por compatibilidad. Timeout de inactividad configurable → vuelta a `DORMANT`. Frases de sueño (`gracias Jarvis`, `puedes dormir`, `eso es todo`, `descansa`, `cierra conversación`) via `VoiceSleepMatcher`.

### 3.4 Continuidad de memoria

- La memoria operativa es **propiedad de Jarvis** (Obsidian / Memory Plane + sesión corta en RAM), no del modelo.
- Cambiar de modelo no borra ni reinicia la memoria del producto.
- Camino de voz inyecta `ContextPack` (bloque untrusted formateado) vía `MemoryContextBuilder`.
- Escritura intencional: `obsidian.note.propose` / `obsidian.note.upsert` con L2 cuando aplique.
- Memoria corta de chat: turnos en RAM por `session_id` (ADR-0095); no en SQLite.

### 3.5 Consistencia de personalidad

| Concepto | Rol |
|---|---|
| `JarvisPersona` | Identidad formal en `config/persona/` (tono, formalidad, longitud, límites, acknowledgements) |
| `VoicePersona` | Identidad hablada desacoplada del motor TTS |
| `ResponseStylePolicy` | `TERSE` / `NORMAL` / `DETAILED` según intent |
| Perfil `conversation-fast` | Perfil de conversación rápida; modelo resuelto contra `ModelCatalog` |

### 3.6 Errores de capacidad claros

Taxonomía `CapabilityStatus` (reporte unificado / `jarvis-diag capability-matrix`):

| Estado | Significado |
|---|---|
| `SUPPORTED` | Registrada, implementada y usable bajo política |
| `NOT_IMPLEMENTED` | En catálogo documental pero sin handler en broker (p. ej. tools diferidas) |
| `POLICY_DENIED` | Denegada por PolicyEngine / manifests / allowlists |
| `APP_NOT_REGISTERED` | App no está en el registro Windows |
| `ACTION_REQUIRES_CONFIRMATION` | Requiere confirmación L2+ |

Jarvis debe explicar *por qué* no puede actuar, no negar capacidades en bloque cuando sí existen.

---

## 4. Bosquejo de arquitectura

```mermaid
flowchart TD
    Mic[Audio input] --> WWB[WakeWordBackend]
    WWB --> CSM[Conversation state]
    CSM --> STT[Transcriber local]
    STT --> IR[IntentRouter]
    IR -->|"intent inequívoco"| Brk[ToolBroker + PolicyEngine]
    IR -->|"ambiguo o conversacional"| AI[AiOrchestrator + Cursor]
    AI --> Brk
    Brk --> RSP
    AI --> RSP
    JP[JarvisPersona] --> RSP[ResponseStylePolicy]
    RSP --> SF[SpeechFormatter]
    SF --> TQ[TtsQueue]
    TQ --> SP[SpeechPort / TtsBackend]
    SP --> SAPI[Windows SAPI]
    VP[VoicePersona] --> SF
```

- `WakeWordBackend`: default `PushToTalkWakeBackend`; `FakeWakeWordBackend` para tests; `LocalWakeWordBackend` solo con `commercial_use_verified=true` (ADR-0096).
- `IntentRouter`: fast path determinista; **siempre** pasa por ToolBroker + PolicyEngine.
- `ResponseStylePolicy` + `SpeechFormatter` + `TtsQueue`: primer audio por oraciones estables; cancelable.
- Seguridad: Cursor propone, Core decide. Sin shell libre, sin coordenadas, sin Computer Use.

---

## 5. Etapas de la fase

| Etapa | Enfoque |
|---|---|
| **A** | Manifiesto de capacidades, modos reales, memoria en voz, latencia, chunking TTS, `voice-trace` |
| **B** | Estados DORMANT/AWAKE/CONVERSATION_ACTIVE, ConversationSession, wake backend, IntentRouter, persona, streaming, anti-eco |
| **C** | ADRs de licencia, taxonomía CapabilityStatus, docs de fase, guion integrado |

---

## 6. Fronteras de seguridad (sin cambio)

- PolicyEngine y ToolBroker siguen siendo autoridad también en el fast path.
- Manifests Windows, Obsidian separado, Browser Plane aislado, visión solo lectura.
- Sin shell arbitrario, sin `click(x,y)`, sin ratón/teclado libre, sin Computer Use.
- Sin acciones visuales autónomas, sin merge/push automático, sin navegación autenticada.
- Visión como máximo `GroundedVisualElement` correlacionado con UIA.

---

## 7. Referencias

- [CONVERSATIONAL_UX_TESTING.md](CONVERSATIONAL_UX_TESTING.md)
- [PHASE_10_IMPLEMENTATION.md](PHASE_10_IMPLEMENTATION.md)
- [CONVERSATION_RUNTIME.md](CONVERSATION_RUNTIME.md)
- [INTENT_ROUTER.md](INTENT_ROUTER.md)
- [CAPABILITY_REGISTRY.md](CAPABILITY_REGISTRY.md)
- [INTERACTIVE_RUNTIME.md](INTERACTIVE_RUNTIME.md)
- [AUDIO_ARCHITECTURE.md](AUDIO_ARCHITECTURE.md)
- [AGENT_PROFILES.md](AGENT_PROFILES.md)
- [DECISIONS.md](DECISIONS.md) ADR-0095…ADR-0110
- [ACCEPTANCE_CRITERIA.md](ACCEPTANCE_CRITERIA.md) §8g
- [ROADMAP.md](ROADMAP.md) Fase 10
