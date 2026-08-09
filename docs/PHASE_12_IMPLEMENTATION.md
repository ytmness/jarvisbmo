# PHASE_12_IMPLEMENTATION — Safe Desktop Action Expansion & Visual Grounding

**Estado:** Implemented (offline) — 2026-08-08  
**Propietario:** ArchStack LLC

## Resumen

Fase 12 endurece el plano UIA existente (F4) y conecta percepción visual (F9) como ayuda de resolución — **nunca** como ejecutor de coordenadas. Añade planner determinista multi-step, selectores declarativos en Learned Skills (F11), enrollment por control y verificación real post-acción.

## Componentes

| Módulo | Rol |
|---|---|
| `windows_control/element_resolver.py` | `UIElementResolver` + revalidación / STALE |
| `windows_control/dialog_guard.py` | Diálogos inesperados → detener |
| `windows_control/action_planner.py` | `WindowsActionPlanner` determinista |
| `windows_control/reference_context.py` | Pronombres / TTL corto en sesión |
| `jarvis_windows/verification.py` | Verificación UI + read-back |
| `learning/teach_session.py` | Canonicalización de selectores |
| `learning/validator.py` | `ui_step_requires_selector` |
| `learning/executor.py` | Resolución runtime `application_id`→window |
| `learning/ui_enrollment.py` | Enrollment UIA por control |
| Migración `0012_desktop_actions.sql` | Plans/receipts/enrollments/grounding |

## Pipelines

1. Voz → IntentRouter → (desktop_plan | learned | fast_path) → Policy → Broker → `ui.*` → Verifier → Receipt
2. Pronombre / vision refer → `DesktopReferenceContext` / `VisualGroundingService.ground` → `UIElementRef` → mismo pipeline

## Límites (no cruzados)

Sin SendInput/type_keys/pyautogui, sin coordenadas ejecutables, sin mutación Explorer, sin Save As/print Notepad, sin Cursor UIA, sin Computer Use, sin expansión automática de manifests.

## Docs relacionadas

SAFE_DESKTOP_ACTIONS, UI_ELEMENT_RESOLUTION, VISUAL_GROUNDING_ACTIONS, UI_SELECTORS, APPLICATION_AUTOMATION_ENROLLMENT, DESKTOP_ACTION_PLANS, DESKTOP_ACTION_VERIFICATION, PHASE_12_TESTING, THREAT_MODEL_PHASE_12, PHASE_12_CLOSE_REPORT.
