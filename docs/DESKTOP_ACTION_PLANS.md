# DESKTOP_ACTION_PLANS

`WindowsActionPlanner` genera planes cortos deterministas (calculadora, notepad set_value).

Límites (`DesktopPlanLimits`): `max_desktop_steps=16`, `max_element_resolutions=32`, `max_action_duration_s=60`.

Exceso → `DESKTOP_PLAN_TOO_COMPLEX`.

Cada step ejecuta vía `submit_tool` (Policy/Broker). Confirmación agregada por aplicación + controles permitidos.

API: `POST /v1/windows/actions/plan`, `POST .../{id}/execute`, `GET .../{id}`.  
CLI: `jarvis-diag desktop-plan "calcula 25 por 4"`.
