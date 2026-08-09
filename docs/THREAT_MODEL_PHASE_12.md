# THREAT_MODEL_PHASE_12

| # | Amenaza | Mitigación |
|---|---|---|
| 1 | Click por coordenadas del modelo | Rechazo API/contrato; UIA-only |
| 2 | Teclado arbitrario / SendInput | No existe path; validator bans keys |
| 3 | Password set_value | IsPassword + regex nombre + SENSITIVE_INPUT_DENIED |
| 4 | Elemento stale / spoof | revalidate runtime_identity |
| 5 | Visual match sin UIA | No acción sin UIElementRef |
| 6 | Prompt injection en Notepad | Contenido no ejecuta; sin Save As |
| 7 | Diálogo modal destructivo | DialogGuard detiene plan |
| 8 | Expansión manifest por modelo | Enrollment user-only |
| 9 | Cross-plane browser/desktop | Planes separados |
| 10 | Plan demasiado complejo | DESKTOP_PLAN_TOO_COMPLEX |

Ver también ADRs 0124+.
