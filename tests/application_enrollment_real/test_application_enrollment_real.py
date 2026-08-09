"""Real application enrollment using innocuous Calculator fixture (no permanent personal apps)."""

from __future__ import annotations

from pathlib import Path

import pytest

from jarvis_core.app import AppContext
from jarvis_core.learning.app_enrollment import ApplicationEnrollmentService
from jarvis_core.learning.contracts import ApplicationCandidate


pytestmark = pytest.mark.application_enrollment_real


@pytest.mark.asyncio
async def test_application_enrollment_roundtrip(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("JARVIS_WINDOWS_MODE", "fake")
    monkeypatch.setenv("JARVIS_AUDIO_MODE", "fake")
    monkeypatch.setenv("JARVIS_CURSOR_MODE", "simulated")
    root = Path(__file__).resolve().parents[2]
    ctx = AppContext.create(root=root)
    assert ctx.learning is not None

    class Discovery:
        def discover(self, query: str, *, limit: int = 8):
            return [
                ApplicationCandidate(
                    display_name="Fixture Notes",
                    publisher="ArchStack LLC",
                    resolved_identity="notepad",
                    launch_type="shell_app",
                    source="test_fixture",
                    confidence=0.99,
                )
            ]

    apps_dir = tmp_path / "learned_apps"
    svc = ApplicationEnrollmentService(
        data_apps_dir=apps_dir,
        db=ctx.db,
        executable_registry=ctx.windows.registry,
        discovery=Discovery(),
    )
    proposal = svc.propose("Fixture Notes")
    assert proposal.status == "pending"
    result = svc.confirm(yes=True)
    assert result["executable_id"] == "fixture_notes"
    assert (apps_dir / "fixture_notes.yaml").exists()
    # Do not permanently pollute production registry beyond this process
    ctx.db.close()
