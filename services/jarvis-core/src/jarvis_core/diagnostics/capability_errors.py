"""Map tool/broker outcomes to CapabilityStatus codes and speakable causes."""

from __future__ import annotations

from typing import Any

from jarvis_contracts.enums import CapabilityStatus


_CODE_SPEAK: dict[str, str] = {
    CapabilityStatus.SUPPORTED.value: "Listo.",
    CapabilityStatus.NOT_IMPLEMENTED.value: "Esa capacidad todavía no está implementada.",
    CapabilityStatus.POLICY_DENIED.value: "La política denegó esa acción.",
    CapabilityStatus.APP_NOT_REGISTERED.value: "Esa aplicación no está registrada.",
    CapabilityStatus.ACTION_REQUIRES_CONFIRMATION.value: "Necesito tu confirmación verbal para continuar.",
    CapabilityStatus.BACKEND_UNAVAILABLE.value: "El backend de esa capacidad no está disponible ahora.",
    CapabilityStatus.MODEL_CAPABILITY_UNKNOWN.value: (
        "Puedo capturar e inspeccionar localmente, pero todavía no he verificado "
        "qué modelo de Cursor puede interpretar imágenes."
    ),
    CapabilityStatus.NETWORK_UNAVAILABLE.value: "No hay red disponible para esa consulta.",
    CapabilityStatus.AUTHENTICATION_REQUIRED.value: "Falta autenticación para esa capacidad.",
    CapabilityStatus.DEFERRED.value: "Esa capacidad está diferida y no forma parte de este runtime.",
    CapabilityStatus.REGISTERED_NOT_IMPLEMENTED.value: "La herramienta está registrada pero aún no implementada.",
    CapabilityStatus.DISABLED.value: "Esa capacidad está deshabilitada en este runtime.",
}


def classify_tool_result(
    *,
    tool_id: str | None,
    status: str | None,
    error_code: str | None = None,
    result_payload: dict[str, Any] | None = None,
) -> tuple[str, str]:
    """Return (capability_status_code, speakable_message)."""
    status_l = (status or "").lower()
    code_raw = (error_code or "").upper()
    payload = result_payload or {}

    if status_l in {"completed", "partial"}:
        return CapabilityStatus.SUPPORTED.value, "Listo."

    if status_l == "confirmation_required" or code_raw.endswith("CONFIRMATION"):
        return (
            CapabilityStatus.ACTION_REQUIRES_CONFIRMATION.value,
            _CODE_SPEAK[CapabilityStatus.ACTION_REQUIRES_CONFIRMATION.value],
        )

    if status_l == "policy_denied" or "POLICY" in code_raw or code_raw == "DENIED":
        return (
            CapabilityStatus.POLICY_DENIED.value,
            f"Política denegó {tool_id}." if tool_id else _CODE_SPEAK[CapabilityStatus.POLICY_DENIED.value],
        )

    # Prefer explicit payload / error codes from Windows / vision planes.
    for key in ("error_code", "capability_status", "code"):
        val = payload.get(key)
        if isinstance(val, str) and val:
            code_raw = val.upper()
            break

    mapping = {
        "APP_NOT_REGISTERED": CapabilityStatus.APP_NOT_REGISTERED,
        "NOT_REGISTERED": CapabilityStatus.APP_NOT_REGISTERED,
        "NOT_IMPLEMENTED": CapabilityStatus.NOT_IMPLEMENTED,
        "REGISTERED_NOT_IMPLEMENTED": CapabilityStatus.REGISTERED_NOT_IMPLEMENTED,
        "BACKEND_UNAVAILABLE": CapabilityStatus.BACKEND_UNAVAILABLE,
        "MODEL_CAPABILITY_UNKNOWN": CapabilityStatus.MODEL_CAPABILITY_UNKNOWN,
        "MODEL_VISION_CAPABILITY_UNKNOWN": CapabilityStatus.MODEL_CAPABILITY_UNKNOWN,
        "NETWORK_UNAVAILABLE": CapabilityStatus.NETWORK_UNAVAILABLE,
        "AUTHENTICATION_REQUIRED": CapabilityStatus.AUTHENTICATION_REQUIRED,
        "DISABLED": CapabilityStatus.DISABLED,
        "DEFERRED": CapabilityStatus.DEFERRED,
    }
    for needle, enum_val in mapping.items():
        if needle in code_raw:
            speak = _CODE_SPEAK[enum_val.value]
            if enum_val == CapabilityStatus.APP_NOT_REGISTERED and tool_id == "app.open":
                app = payload.get("executable_id") or payload.get("application_id") or "esa app"
                speak = f"No pude abrir {app} porque esa app no está registrada."
            return enum_val.value, speak

    speak = f"No pude completar {tool_id}: {code_raw or status_l}." if tool_id else "No pude completar la acción."
    return CapabilityStatus.NOT_IMPLEMENTED.value if "NOT_IMPLEMENTED" in code_raw else code_raw or status_l or "ERROR", speak
