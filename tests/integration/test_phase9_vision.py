"""Phase 9 Vision Plane integration tests (offline / FakeScreenCaptureBackend)."""

from __future__ import annotations

import pytest

from jarvis_contracts.config import Environment, JarvisRuntimeConfig
from jarvis_contracts.enums import RiskLevel, ToolResultStatus
from jarvis_core.app import AppContext
from jarvis_vision.fakes import FakeScreenCaptureBackend
from jarvis_vision_contracts.errors import VisionErrorCode
from jarvis_core.vision.budget import VisualBudgets, VisualBudgetTracker
from tests.fixtures.vision_windows import (
    assert_no_png_in_sqlite,
    open_calculator,
    open_notepad,
    vision_capture_backend,
    windows_backend,
)
from tests.fixtures.vision_submit import vision_inspect


@pytest.fixture()
def ctx(monkeypatch: pytest.MonkeyPatch) -> AppContext:
    monkeypatch.setenv("JARVIS_VISION_MODE", "fake")
    monkeypatch.setenv("JARVIS_WINDOWS_MODE", "fake")
    monkeypatch.setenv("JARVIS_BROWSER_MODE", "fake")
    monkeypatch.setenv("JARVIS_GRAPH_MODE", "fake")
    monkeypatch.setenv("JARVIS_GIT_MODE", "fake")
    monkeypatch.setenv("JARVIS_COMMAND_MODE", "fake")
    monkeypatch.setenv("JARVIS_AUDIO_MODE", "fake")
    monkeypatch.setenv("JARVIS_MEMORY_MODE", "fake")
    monkeypatch.setenv("JARVIS_CURSOR_MODE", "simulated")
    return AppContext.create(config=JarvisRuntimeConfig(environment=Environment.TEST))


@pytest.mark.asyncio
async def test_capture_lifecycle_and_dispose_clears_bytes(ctx: AppContext) -> None:
    runtime = ctx.create_session()
    window_id = await open_notepad(ctx, runtime.session_id)
    backend = vision_capture_backend(ctx)

    result = await vision_inspect(
        ctx,
        runtime.session_id,
        window_id=window_id,
        purpose="describe visible window",
        release_to_ai=False,
        run_analysis=False,
    )
    assert result.get("ok") is True
    capture_id = result["capture"]["capture_id"]
    assert capture_id not in backend._captures
    assert result["context_pack"].get("image") is None


@pytest.mark.asyncio
async def test_capture_target_changed_on_revalidate(ctx: AppContext) -> None:
    runtime = ctx.create_session()
    window_id = await open_notepad(ctx, runtime.session_id)
    windows_backend(ctx).mutate_on_revalidate = True

    result = await vision_inspect(
        ctx,
        runtime.session_id,
        window_id=window_id,
        purpose="inspect after mutation",
        include_uia=False,
    )
    assert result.get("ok") is False
    assert result.get("error") == VisionErrorCode.CAPTURE_TARGET_CHANGED.value


@pytest.mark.asyncio
async def test_uia_first_structural_path_without_image(ctx: AppContext) -> None:
    runtime = ctx.create_session()
    window_id = await open_notepad(ctx, runtime.session_id)

    result = await vision_inspect(
        ctx,
        runtime.session_id,
        window_id=window_id,
        purpose="is notepad opened",
    )
    assert result.get("ok") is True
    assert result.get("structural") is True
    assert result.get("error") == VisionErrorCode.UIA_SUFFICIENT.value
    assert "capture" not in result


@pytest.mark.asyncio
async def test_grounding_without_ui_invoke(ctx: AppContext) -> None:
    runtime = ctx.create_session()
    window_id = await open_calculator(ctx, runtime.session_id)
    win_backend = windows_backend(ctx)

    result = await vision_inspect(
        ctx,
        runtime.session_id,
        window_id=window_id,
        purpose="find Seven button",
        run_analysis=True,
        run_grounding=True,
    )
    assert result.get("ok") is True
    assert result.get("observation")
    grounded = result.get("grounded_elements") or []
    assert grounded
    assert any(g.get("grounded") for g in grounded)
    assert win_backend.invoke_log == []


@pytest.mark.asyncio
async def test_visual_observation_does_not_open_powershell(ctx: AppContext) -> None:
    runtime = ctx.create_session()
    window_id = await open_notepad(ctx, runtime.session_id)
    win_backend = windows_backend(ctx)
    before = set(win_backend.running)

    result = await vision_inspect(
        ctx,
        runtime.session_id,
        window_id=window_id,
        purpose="what appears in this window",
        run_analysis=True,
    )
    assert result.get("ok") is True
    assert result.get("observation")
    assert win_backend.invoke_log == []
    assert win_backend.running == before
    assert "powershell" not in ctx.registry.list_ids()


@pytest.mark.asyncio
async def test_rate_and_size_limits(ctx: AppContext) -> None:
    runtime = ctx.create_session()
    window_id = await open_notepad(ctx, runtime.session_id)
    ctx.vision.budget_tracker = VisualBudgetTracker(
        VisualBudgets(
            max_visual_requests_per_session=1,
            min_visual_request_interval_ms=60_000,
        )
    )
    ctx.vision.capture_service.budgets = ctx.vision.budget_tracker

    first = await vision_inspect(
        ctx,
        runtime.session_id,
        window_id=window_id,
        purpose="first capture",
    )
    assert first.get("ok") is True

    second = await vision_inspect(
        ctx,
        runtime.session_id,
        window_id=window_id,
        purpose="second capture",
    )
    assert second.get("ok") is False
    assert second.get("error") == VisionErrorCode.VISUAL_RATE_LIMIT_EXCEEDED.value

    ctx.vision.budget_tracker = VisualBudgetTracker(
        VisualBudgets(max_image_bytes=16, max_visual_requests_per_session=5)
    )
    ctx.vision.capture_service.budgets = ctx.vision.budget_tracker
    oversized = await vision_inspect(
        ctx,
        runtime.session_id,
        window_id=window_id,
        purpose="oversized frame",
    )
    assert oversized.get("ok") is False
    assert oversized.get("error") == VisionErrorCode.IMAGE_TOO_LARGE.value


@pytest.mark.asyncio
async def test_sqlite_metadata_has_no_image_bytes(ctx: AppContext) -> None:
    runtime = ctx.create_session()
    window_id = await open_notepad(ctx, runtime.session_id)

    result = await vision_inspect(
        ctx,
        runtime.session_id,
        window_id=window_id,
        purpose="metadata only persistence check",
        run_analysis=True,
    )
    assert result.get("ok") is True
    rows = ctx.db._conn.execute("SELECT capture_id, image_hash FROM vision_captures").fetchall()
    assert rows
    assert_no_png_in_sqlite(ctx)
