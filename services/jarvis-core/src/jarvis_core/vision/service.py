from __future__ import annotations

import time
from pathlib import Path
from typing import Any, Awaitable, Callable

from jarvis_contracts.ids import new_id
from jarvis_contracts.models import EventEnvelope
from jarvis_events.bus import InMemoryEventBus
from jarvis_vision_contracts.errors import VisionError, VisionErrorCode
from jarvis_vision_contracts.models import (
    PerceptionRequest,
    ScreenCaptureBackend,
    VisionProvider,
)
from jarvis_windows_contracts.ports import WindowsAutomationBackend

from jarvis_core.vision.budget import VisualBudgetTracker, VisualBudgets
from jarvis_core.vision.capabilities import ModelCapabilitiesConfig, ModelVisionCapabilityStore
from jarvis_core.vision.capture import ScreenCaptureService
from jarvis_core.vision.change_detector import VisualChangeDetector
from jarvis_core.vision.context import VisualContextBuilder
from jarvis_core.vision.grounding import VisualGroundingService
from jarvis_core.vision.policy import ScreenCapturePolicy, default_policy
from jarvis_core.vision.uia_context import UIAContextBuilder

EmitFn = Callable[[str, dict[str, Any]], Awaitable[None]]


class PerceptionService:
    """Perception Plane orchestrator — inspect flow without action paths."""

    def __init__(
        self,
        *,
        windows_backend: WindowsAutomationBackend,
        capture_backend: ScreenCaptureBackend,
        policy: ScreenCapturePolicy | None = None,
        budgets: VisualBudgets | None = None,
        capability_store: ModelVisionCapabilityStore | None = None,
        vision_provider: VisionProvider | None = None,
        bus: InMemoryEventBus | None = None,
        emit: EmitFn | None = None,
        repo_root: Path | str | None = None,
    ) -> None:
        root = Path(repo_root) if repo_root else Path.cwd()
        capture_cfg = root / "config" / "vision" / "capture.yaml"
        model_cfg = root / "config" / "vision" / "model_capabilities.yaml"
        loaded_budgets = budgets or VisualBudgets.load(capture_cfg if capture_cfg.is_file() else None)
        self.budget_tracker = VisualBudgetTracker(loaded_budgets)
        self.policy = policy or default_policy(root)
        self.capabilities = capability_store or ModelVisionCapabilityStore(
            config=ModelCapabilitiesConfig.load(model_cfg if model_cfg.is_file() else None),
            cache_path=root / "data" / "runtime" / "vision" / "capabilities.json",
        )
        self.grounding = VisualGroundingService()
        self.uia_builder = UIAContextBuilder(windows_backend=windows_backend)
        self.capture_service = ScreenCaptureService(
            windows_backend=windows_backend,
            capture_backend=capture_backend,
            policy=self.policy,
            budgets=self.budget_tracker,
            change_detector=VisualChangeDetector(),
            repo_root=root,
            tmp_root=loaded_budgets.tmp_root,
        )
        self.vision_provider = vision_provider
        self.bus = bus
        self._emit_fn = emit
        self.repo_root = root

    async def _emit(self, event_type: str, payload: dict[str, Any]) -> None:
        if self._emit_fn is not None:
            await self._emit_fn(event_type, payload)
            return
        if self.bus is None:
            return
        await self.bus.publish(
            EventEnvelope(
                event_type=event_type,
                session_id=payload.get("jarvis_session_id") or payload.get("session_id"),
                source="core",
                payload=payload,
            )
        )

    async def status(self) -> dict[str, Any]:
        backend = await self.capture_service.backend_status()
        return {
            "available": True,
            "budgets": self.budget_tracker.budgets.__dict__,
            "backend": backend,
            "models": self.list_model_capabilities(),
        }

    async def inspect(
        self,
        request: PerceptionRequest,
        *,
        model_id: str | None = None,
        detect_change: bool = False,
        run_analysis: bool | None = None,
        run_grounding: bool = True,
    ) -> dict[str, Any]:
        started = time.perf_counter()
        await self._emit(
            "vision.capture.requested",
            {
                "session_id": request.session_id,
                "request_id": request.request_id,
                "release_to_ai": request.release_to_ai,
                "capture_mode": request.capture_mode.value,
            },
        )

        try:
            window = await self.capture_service.resolve_window(request.target)
            self.capture_service.remember_window(window)

            uia = await self.uia_builder.build(
                window,
                purpose=request.purpose,
                include_uia=request.include_uia,
            )
            if uia.structural_only and uia.answer:
                return {
                    "ok": True,
                    "structural": True,
                    "answer": uia.answer,
                    "uia_summary": uia.uia_summary,
                    "error": VisionErrorCode.UIA_SUFFICIENT.value,
                    "message": "answered structurally without capture",
                }

            policy_decision = self.policy.evaluate(
                window,
                release_to_ai=request.release_to_ai,
                elements=uia.relevant_elements or [],
            )
            if not policy_decision.allow_capture:
                await self._emit(
                    "vision.capture.denied",
                    {
                        "session_id": request.session_id,
                        "request_id": request.request_id,
                        "reason": policy_decision.reason,
                        "denial_code": policy_decision.denial_code,
                    },
                )
                return {
                    "ok": False,
                    "error": policy_decision.denial_code or VisionErrorCode.VISION_CAPTURE_DENIED.value,
                    "message": policy_decision.reason,
                    "decision": policy_decision.model_dump(mode="json"),
                }

            await self._emit(
                "vision.capture.started",
                {
                    "session_id": request.session_id,
                    "request_id": request.request_id,
                    "window_id": window.window_id,
                },
            )

            capture = await self.capture_service.capture(
                request,
                detect_change=detect_change,
                release_to_ai=request.release_to_ai,
            )

            include_image = False
            if request.release_to_ai:
                if not policy_decision.allow_ai_release:
                    await self.capture_service.dispose(capture)
                    await self._emit(
                        "vision.capture.denied",
                        {
                            "session_id": request.session_id,
                            "request_id": request.request_id,
                            "reason": policy_decision.reason,
                            "denial_code": policy_decision.denial_code,
                        },
                    )
                    return {
                        "ok": False,
                        "error": policy_decision.denial_code or VisionErrorCode.AI_RELEASE_DENIED.value,
                        "message": policy_decision.reason,
                    }
                mid = model_id or "default"
                if not self.capabilities.can_release_to_ai(mid):
                    await self.capture_service.dispose(capture)
                    status = self.capabilities.status_for_release(mid)
                    code = (
                        VisionErrorCode.MODEL_VISION_UNSUPPORTED
                        if status.value == "VERIFIED_UNSUPPORTED"
                        else VisionErrorCode.MODEL_VISION_CAPABILITY_UNKNOWN
                    )
                    return {
                        "ok": False,
                        "error": code.value,
                        "message": f"model vision status: {status.value}",
                    }
                self.budget_tracker.check_ai_release(request.session_id)
                include_image = True

            pack = VisualContextBuilder.build(
                request=request,
                window=window,
                capture=capture,
                uia_summary=uia.uia_summary,
                relevant_elements=uia.relevant_elements,
                include_image=include_image,
                reason=request.purpose,
            )

            await self._emit(
                "vision.capture.completed",
                {
                    "session_id": request.session_id,
                    "request_id": request.request_id,
                    "capture_id": capture.capture_id,
                    "window_id": capture.window_id,
                    "application_id": capture.application_id,
                    "image_hash": capture.image_hash,
                    "width": capture.width,
                    "height": capture.height,
                    "byte_count": capture.byte_count,
                    "backend_id": capture.backend_id,
                    "degraded": capture.degraded,
                    "latency_ms": capture.latency_ms,
                },
            )
            await self._emit(
                "vision.context.created",
                {
                    "session_id": request.session_id,
                    "request_id": request.request_id,
                    "context_pack_id": pack.context_pack_id,
                    "capture_id": capture.capture_id,
                    "release_to_ai": include_image,
                    "image_hash": pack.image_hash,
                    "redaction_count": len(pack.redactions),
                },
            )

            if include_image:
                await self._emit(
                    "vision.context.released",
                    {
                        "session_id": request.session_id,
                        "request_id": request.request_id,
                        "context_pack_id": pack.context_pack_id,
                        "model_id": model_id,
                    },
                )

            body: dict[str, Any] = {
                "ok": True,
                "session_id": request.session_id,
                "request_id": request.request_id,
                "capture": capture.model_dump(mode="json"),
                "context_pack": pack.model_dump(mode="json"),
                "untrusted_block": VisualContextBuilder.format_untrusted_block(pack),
                "decision": policy_decision.model_dump(mode="json"),
                "duration_ms": int((time.perf_counter() - started) * 1000),
            }

            should_analyze = run_analysis if run_analysis is not None else request.release_to_ai
            if should_analyze and self.vision_provider is not None:
                await self._emit(
                    "vision.analysis.started",
                    {
                        "session_id": request.session_id,
                        "request_id": request.request_id,
                        "context_pack_id": pack.context_pack_id,
                    },
                )
                try:
                    observation = await self.vision_provider.analyze(
                        pack,
                        prompt=request.purpose,
                        model_id=model_id,
                    )
                    body["observation"] = observation.model_dump(mode="json")
                    await self._emit(
                        "vision.analysis.completed",
                        {
                            "session_id": request.session_id,
                            "request_id": request.request_id,
                            "observation_id": observation.observation_id,
                        },
                    )
                    if run_grounding:
                        try:
                            grounded = self.grounding.ground(
                                observation,
                                uia.relevant_elements or [],
                                target_window=window.window_id,
                            )
                            body["grounded_elements"] = [
                                g.model_dump(mode="json") for g in grounded
                            ]
                            await self._emit(
                                "vision.grounding.completed",
                                {
                                    "session_id": request.session_id,
                                    "request_id": request.request_id,
                                    "grounded_count": sum(1 for g in grounded if g.grounded),
                                    "ungrounded_count": sum(1 for g in grounded if not g.grounded),
                                },
                            )
                        except Exception as exc:
                            await self._emit(
                                "vision.grounding.failed",
                                {
                                    "session_id": request.session_id,
                                    "request_id": request.request_id,
                                    "message": str(exc),
                                },
                            )
                except Exception as exc:
                    await self._emit(
                        "vision.analysis.failed",
                        {
                            "session_id": request.session_id,
                            "request_id": request.request_id,
                            "message": str(exc),
                        },
                    )
                    body["analysis_error"] = str(exc)

            if not include_image:
                await self.capture_service.dispose(capture)

            return body

        except VisionError as exc:
            if exc.code == VisionErrorCode.NO_MEANINGFUL_VISUAL_CHANGE:
                await self._emit(
                    "vision.capture.completed",
                    {
                        "session_id": request.session_id,
                        "request_id": request.request_id,
                        "no_change": True,
                    },
                )
            elif exc.code in {
                VisionErrorCode.VISION_CAPTURE_DENIED,
                VisionErrorCode.SENSITIVE_WINDOW_DENIED,
                VisionErrorCode.ELEVATED_TARGET_DENIED,
            }:
                await self._emit(
                    "vision.capture.denied",
                    {
                        "session_id": request.session_id,
                        "request_id": request.request_id,
                        "error": exc.code.value,
                        "message": exc.message,
                    },
                )
            return {"ok": False, "error": exc.code.value, "message": exc.message}
        except Exception as exc:
            return {
                "ok": False,
                "error": VisionErrorCode.INTERNAL_ERROR.value,
                "message": str(exc),
            }

    async def dispose_capture(self, capture_id: str) -> dict[str, Any]:
        await self._emit(
            "vision.capture.disposed",
            {"capture_id": capture_id},
        )
        return {"ok": True, "capture_id": capture_id}

    async def handle_tool(self, tool_id: str, args: dict[str, Any]) -> dict[str, Any]:
        args = dict(args)
        args.pop("_action_id", None)
        if tool_id != "vision.inspect":
            return {
                "ok": False,
                "error": VisionErrorCode.INVALID_ARGUMENT.value,
                "message": f"unknown vision tool: {tool_id}",
            }
        return await self.inspect_from_args(args)

    async def inspect_from_args(self, args: dict[str, Any]) -> dict[str, Any]:
        session_id = str(args.get("session_id") or "")
        if not session_id:
            return {
                "ok": False,
                "error": VisionErrorCode.INVALID_ARGUMENT.value,
                "message": "session_id required",
            }
        purpose = str(args.get("purpose") or "").strip()
        if not purpose or len(purpose) > 500:
            return {
                "ok": False,
                "error": VisionErrorCode.INVALID_ARGUMENT.value,
                "message": "purpose required (1..500)",
            }
        from jarvis_vision_contracts.models import CaptureTarget

        target = CaptureTarget(
            window_id=args.get("window_id"),
            hwnd=args.get("hwnd"),
            pid=args.get("pid"),
            process_name=args.get("process_name"),
        )
        request = PerceptionRequest(
            session_id=session_id,
            target=target,
            purpose=purpose,
            include_uia=bool(args.get("include_uia", True)),
            max_image_dimension=min(
                4096,
                max(64, int(args.get("max_image_dimension") or 1280)),
            ),
            image_quality=min(100, max(10, int(args.get("image_quality") or 85))),
            context_budget=min(
                32_000,
                max(256, int(args.get("context_budget") or 4000)),
            ),
            release_to_ai=bool(args.get("release_to_ai") or False),
        )
        return await self.inspect(
            request,
            model_id=args.get("model_id"),
            detect_change=bool(args.get("detect_change") or False),
            run_analysis=args.get("run_analysis"),
            run_grounding=bool(args.get("run_grounding", True)),
        )

    async def analyze_from_metadata(
        self,
        metadata: dict[str, Any],
        *,
        session_id: str,
        purpose: str,
        model_id: str | None = None,
        context_pack_id: str | None = None,
    ) -> dict[str, Any]:
        if self.vision_provider is None:
            return {
                "ok": False,
                "error": VisionErrorCode.INTERNAL_ERROR.value,
                "message": "vision provider unavailable",
            }
        from datetime import datetime, timezone

        from jarvis_vision_contracts.models import VisualContextPack

        captured_at_raw = metadata.get("created_at")
        try:
            captured_at = (
                datetime.fromisoformat(captured_at_raw)
                if captured_at_raw
                else datetime.now(timezone.utc)
            )
        except ValueError:
            captured_at = datetime.now(timezone.utc)

        pack = VisualContextPack(
            context_pack_id=context_pack_id or new_id("vcp"),
            request_id=metadata.get("request_id") or new_id("req"),
            window_ref={"window_id": metadata.get("window_id")},
            application_id=metadata.get("application_id"),
            captured_at=captured_at,
            image_width=int(metadata.get("width") or 0),
            image_height=int(metadata.get("height") or 0),
            image_hash=metadata.get("image_hash") or "",
            reason=purpose,
        )
        await self._emit(
            "vision.analysis.started",
            {
                "session_id": session_id,
                "request_id": pack.request_id,
                "context_pack_id": pack.context_pack_id,
                "capture_id": metadata.get("capture_id"),
            },
        )
        try:
            observation = await self.vision_provider.analyze(
                pack,
                prompt=purpose,
                model_id=model_id,
            )
            await self._emit(
                "vision.analysis.completed",
                {
                    "session_id": session_id,
                    "request_id": pack.request_id,
                    "observation_id": observation.observation_id,
                    "capture_id": metadata.get("capture_id"),
                    "context_pack_id": pack.context_pack_id,
                    "model_id": model_id,
                },
            )
            return {
                "ok": True,
                "observation_id": observation.observation_id,
                "capture_id": metadata.get("capture_id"),
                "context_pack_id": pack.context_pack_id,
            }
        except Exception as exc:
            await self._emit(
                "vision.analysis.failed",
                {
                    "session_id": session_id,
                    "request_id": pack.request_id,
                    "capture_id": metadata.get("capture_id"),
                    "message": str(exc),
                },
            )
            return {
                "ok": False,
                "error": VisionErrorCode.INTERNAL_ERROR.value,
                "message": str(exc),
            }

    async def save_test_capture(self, session_id: str) -> dict[str, Any]:
        """Dev-only: capture active window and write PNG under controlled tmp/test path."""
        import base64

        from jarvis_vision_contracts.models import CaptureTarget, PerceptionRequest

        test_root = self.repo_root / "data" / "runtime" / "vision" / "tmp" / "test"
        test_root.mkdir(parents=True, exist_ok=True)
        request = PerceptionRequest(
            session_id=session_id,
            target=CaptureTarget(),
            purpose="dev test capture",
            release_to_ai=False,
        )
        window = await self.capture_service.resolve_window(request.target)
        self.capture_service.remember_window(window)
        capture = await self.capture_service.capture(request, release_to_ai=False)
        if capture.image is None or not capture.image.data_base64:
            await self.capture_service.dispose(capture)
            return {
                "ok": False,
                "error": VisionErrorCode.INTERNAL_ERROR.value,
                "message": "capture has no transient image bytes",
            }
        out_path = test_root / f"{capture.capture_id}.png"
        out_path.write_bytes(base64.b64decode(capture.image.data_base64))
        image_hash = capture.image_hash
        capture_id = capture.capture_id
        await self.capture_service.dispose(capture)
        return {
            "ok": True,
            "capture_id": capture_id,
            "path": str(out_path),
            "image_hash": image_hash,
        }

    def list_model_capabilities(self) -> list[dict[str, Any]]:
        rows: list[dict[str, Any]] = []
        for model_id in ("composer-2.5", "auto-smart", "default"):
            cap = self.capabilities.get(model_id)
            rows.append(
                {
                    "model_id": cap.model_id,
                    "image_transport": "ndjson_base64",
                    "vision_capability": cap.status.value,
                }
            )
        return rows
