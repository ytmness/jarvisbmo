# PHASE_11_IMPLEMENTATION — Teach Mode, Learned Skills & Adaptive Assistant

**Estado:** Implemented  
**Orden:** tras Fase 10 (Conversation Runtime). No introduce visual actions ni self-modifying code.

## Objetivo

Jarvis aprende aliases, preferencias y workflows declarativos del usuario local, con confirmación explícita. Nunca genera Python/JS/shell. Cada step de un skill pasa por PolicyEngine + ToolBroker.

## Capas

| Pieza | Ubicación |
|---|---|
| Contratos | `services/jarvis-core/src/jarvis_core/learning/contracts.py` |
| Repository YAML+SQLite | `learning/repository.py` + migración `0011_learned_skills.sql` |
| TeachSession | `learning/teach_session.py` |
| Resolver | `learning/resolver.py` (consultado por IntentRouter) |
| Executor | `learning/executor.py` |
| App enrollment | `learning/app_enrollment.py` + `ExecutableRegistry.register_learned` |
| Facade | `learning/service.py` (`LearnedSkillService`) |

## Orden de routing

1. Safety / system (stop, sleep)
2. Built-in deterministic intents
3. Learned aliases / skills
4. AI fallback (Cursor)

## Persistencia

- Metadata: SQLite `0011_learned_skills.sql`
- Definiciones: `data/skills/*.yaml` (fuera de Git)
- Apps aprendidas: `data/windows/apps/*.yaml` (fuera de Git)
- Toda carga trata archivos como `UNTRUSTED_PERSISTED_CONFIGURATION`

## Límites F11

Sin mouse/teclado arbitrario, Computer Use, shell, auto-coding, wake word NonCommercial, ni skill→skill recursion.

## Docs relacionados

Ver `TEACH_MODE.md`, `LEARNED_SKILLS.md`, `SKILL_SECURITY.md`, `PHASE_11_TESTING.md`, `THREAT_MODEL_PHASE_11.md`.
