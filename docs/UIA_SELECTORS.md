# Selectores UIA

Preferencia:

1. AutomationId + ControlType
2. AutomationId + ancestry
3. ControlType + Name + ancestry
4. Index solo si `allow_index=true` en manifest

Resolución: 0 → `UIA_ELEMENT_NOT_FOUND`, 1 → ok, >1 → `UIA_ELEMENT_AMBIGUOUS` (nunca first-match).
