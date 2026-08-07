# THREAT_MODEL_PHASE_1.md

## Alcance

Amenazas relevantes al núcleo local de Fase 1 (sin Windows real ni Cursor real).

## Controles implementados

| Amenaza | Control |
|---|---|
| Bind en interfaz externa | `assert_loopback_host`; test de seguridad |
| Shell libre | No hay API de shell; scan AST |
| Tool arbitraria | Registro explícito; unknown → validation_error |
| Bypass de política | Broker siempre llama `policy.evaluate` antes de ejecutar |
| Replay de confirmación | one-shot + TTL + argument_hash |
| Fuga de secretos en logs | `redact()` denylist + patrones |
| Confianza en adaptador | Propuestas del adapter **nunca** se ejecutan solas; deben reentrarse como ToolRequest |

## Excepción documentada (ADR-0004)

Único subproceso: `node <entrada>` / `node tsx <entrada>` con argv fijo para el adaptador simulado. Sin `shell=True`.

## Residual

Un proceso local malicioso en la misma sesión de Windows puede hablar a `127.0.0.1`; mitigación parcial con token de sesión efímero (hash en DB, valor solo en respuesta de creación).
