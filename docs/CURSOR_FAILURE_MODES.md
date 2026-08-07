# Failure modes Cursor

| Código | Causa | Comportamiento |
|--------|-------|----------------|
| AUTH_MISSING | Sin `CURSOR_API_KEY` | `provider.unavailable`; app local permanece |
| AUTH / LIST_FAILED | Key inválida / API | Evento tipado; sin retries infinitos |
| NETWORK | Offline | Whisper/TTS locales; TTS de degradación |
| TIMEOUT first_token/run | Lentitud proveedor | Cancel + `ai.run.timeout` |
| TOOL_ROUNDTRIP_TIMEOUT | Policy/broker lento | Resultado error a Cursor |
| TOOL_LIMIT | > max_tool_calls | Cancel run |
| AGENT_CREATE_FAILED | Sandbox/config | Degradación o fail tipado |
| CREATE/SEND_FAILED | SDK error | `isRetryable` solo antes primer token |

Retry: solo si `isRetryable` y aún no hubo primer token. Sin bucles con confirmación.
