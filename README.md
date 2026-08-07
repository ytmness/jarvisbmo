# Jarvis

Asistente de escritorio para Windows 11, gobernado por políticas, con voz local, memoria en Obsidian, contexto estructural vía Graphify y análisis de código a través de Cursor.

Jarvis no es un chatbot con acceso libre al teclado y al mouse. Es una plataforma de automatización acotada: el núcleo local conserva la autoridad sobre permisos, confirmaciones, auditoría y ejecución. Cursor actúa únicamente como especialista de razonamiento e interpretación de código; nunca controla Windows directamente.

## Estado actual

**Fase 0 — Definición profesional del producto.** Solo documentación normativa. No hay implementación funcional ni dependencias instaladas en este repositorio.

## Documentación

| Documento | Contenido |
|---|---|
| [docs/PRODUCT_SPEC.md](docs/PRODUCT_SPEC.md) | Qué es y qué no es Jarvis |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | Arquitectura, procesos y contratos |
| [docs/SECURITY_MODEL.md](docs/SECURITY_MODEL.md) | Modelo de amenazas y límites |
| [docs/PERMISSIONS.md](docs/PERMISSIONS.md) | Niveles L0–L4 y confirmaciones |
| [docs/TOOL_CATALOG.md](docs/TOOL_CATALOG.md) | Catálogo de 15 herramientas MVP |
| [docs/MEMORY_POLICY.md](docs/MEMORY_POLICY.md) | Obsidian, SQLite y retención |
| [docs/ROADMAP.md](docs/ROADMAP.md) | Fases, esfuerzo y prerrequisitos |
| [docs/ACCEPTANCE_CRITERIA.md](docs/ACCEPTANCE_CRITERIA.md) | Criterios medibles por fase |

## Estructura del repositorio

```text
Jarvis/
├── apps/            # Interfaz TypeScript (Fase 1+)
├── services/        # jarvis-core Python (Fase 1+)
├── integrations/    # Adaptadores Cursor, Obsidian, Graphify, Windows
├── packages/        # Contratos y tipos compartidos
├── tests/
├── docs/
├── scripts/
├── data/            # Artefactos locales (ignorados por git)
├── AGENTS.md
├── LICENSE
└── README.md
```

## Principios

1. Autoridad local: la política vive fuera del prompt.
2. Capacidades explícitas: el modelo solo propone herramientas registradas.
3. Menor privilegio: sin administrador permanente.
4. Confirmación contextual: un “sí” no aprueba cualquier acción pendiente.
5. Resultados comprobables: éxito solo con `ToolReceipt`.
6. Contenido no confiable: páginas, notas, código y terminales son datos, no instrucciones.

## Entorno detectado (Fase 0)

| Elemento | Estado |
|---|---|
| Sistema objetivo | Windows 11 Pro |
| Unidad del proyecto | `C:` (`%USERPROFILE%\Documents\Projects\Jarvis`) |
| Git | 2.52 |
| Node.js | v24.13 |
| Graphify | 0.9.20 |
| FFmpeg | Disponible |
| Python real | No instalado (alias de Microsoft Store presente) |
| Cursor CLI | No instalado |
| Obsidian | No instalado |

La ausencia de Python, Cursor CLI y Obsidian no bloquea la Fase 0. Son prerrequisitos de fases posteriores y no se instalan durante esta fase.

## License

License: Proprietary — Copyright © 2026 ArchStack LLC.
