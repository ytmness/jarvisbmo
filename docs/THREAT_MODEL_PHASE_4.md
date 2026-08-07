# Threat model — Fase 4

| Amenaza | Mitigación |
|---------|------------|
| Prompt injection | Registry + policy; no shell libre |
| Confused deputy | Solo tools registradas vía Broker |
| Wrong-window / title collision | WindowRef hwnd+pid+process; no título como id |
| HWND reuse / TOCTOU | revalidate antes de ejecutar |
| Sensitive UI extraction | redact + nunca Value password |
| Privilege mismatch | ELEVATION_REQUIRED |
| Unsaved data loss | WM_CLOSE + detener en diálogo Save |
| Tool replay | confirmation binding + argument_hash |
| Selector drift | AMBIGUOUS / NOT_FOUND; manifests versionados |
| Window impersonation | process_name + executable registry |
| Accessibility leaks | inspect limits + DROP_KEYS |
