# Seguridad UIA

- `IsPassword` / credential patterns → `sensitive=true`, sin name/value.
- Nunca leer ValuePattern de password.
- `ui.inspect` limita profundidad/nodos.
- DROP_KEYS incluye title/value/name/tree/nodes.
- Apps elevadas → `ELEVATION_REQUIRED` sin auto-elevate.
- Prohibido: click_input, type_keys, send_keys, SendInput, pyautogui, etc. (tests estáticos).
