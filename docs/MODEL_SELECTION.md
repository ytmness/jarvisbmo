# Selección de modelo

Fuente de verdad: `Cursor.models.list()`.

- Caché TTL configurable (`ModelCatalog`)
- Refresh manual: `GET /v1/ai/models?refresh=true` / `jarvis-diag cursor-models-refresh`
- Auto = `auto-smart` + `optimize_for` **solo si** aparece en el catálogo
- Pro+: Router suele no estar; fallback manual sin simular Router
- No se inventan precios ni context windows
- Overrides por solicitud solo si el modelo está disponible
