# LEARNED_SKILLS

Un `LearnedSkill` es datos declarativos (YAML/JSON), nunca código.

## Campos mínimos

`skill_id`, `name`, `description`, `trigger_phrases`, `steps`, `parameters`, `created_from`, timestamps, `version`, `enabled`, `risk_summary`, `required_capabilities`, `confirmation_policy`, `owner=local_user`

## Steps

Solo Tool IDs canónicos del Tool Catalog (`app.open`, `audio.volume.set`, `ui.invoke`, …). Prohibido: `command`, `python`, `shell`, `executable_path`, `skip_confirmation`, `override_policy`.

### Steps UI (Fase 12)

Pasos `ui.invoke|set_value|select|toggle` deben persistir selectores declarativos:

```yaml
tool: ui.invoke
args:
  application_id: calculator
  selector:
    automation_id: clearButton
    control_type: Button
```

No se permite `window_id`/`hwnd` en skills (`ui_step_requires_selector`). En runtime, `SkillExecutor` abre/enfoca la app y resuelve el selector fresco.

## Ejecución

```
LearnedSkill → step → ToolRequest → PolicyEngine → ToolBroker → backend
```

El risk se recalcula en cada ejecución. L2 sigue exigiendo confirmación contextual. `failure_policy` inicial: `stop_on_failure`.

## Matching

`SkillMatcher`: exact / normalized / high-confidence overlap. Ambiguous → preguntar, no ejecutar.

## Inspección

“¿Qué has aprendido?” / “¿Qué haces cuando digo X?” (dry-run sin ejecutar).
