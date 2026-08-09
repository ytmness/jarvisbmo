# VISUAL_GROUNDING_ACTIONS

Extiende [VISUAL_GROUNDING.md](VISUAL_GROUNDING.md) hacia acciones **sin** duplicar tipos.

- Tipo canónico: `GroundedVisualElement` (vision-contracts).
- `DesktopReferenceContext` (RAM, TTL ~45s): ventana activa, elementos inspeccionados, grounded recientes.
- Pronombres ("ese botón") → un referente de alta confianza o `AMBIGUOUS_DESKTOP_REFERENCE`.
- API `POST /v1/windows/ground` rechaza coordenadas.
- Flujo post-credencial: WGC → Observation → `ground()` → element_ref → Policy/Broker. Nunca model-coordinate→click.
