"""Real Windows acceptance for learned skills (Calculator + Notepad)."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from jarvis_contracts.enums import RiskLevel
from jarvis_core.app import AppContext
from jarvis_core.learning.contracts import LearnedSkill, SkillStep


pytestmark = pytest.mark.learned_skills_real


@pytest.fixture()
def app_ctx(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("JARVIS_WINDOWS_MODE", "real")
    monkeypatch.setenv("JARVIS_AUDIO_MODE", "fake")
    monkeypatch.setenv("JARVIS_CURSOR_MODE", "simulated")
    root = Path(__file__).resolve().parents[2]
    # Use isolated data dir under tmp by patching after create is awkward;
    # instead create normally and write skills into data/skills then cleanup.
    ctx = AppContext.create(root=root)
    assert ctx.learning is not None
    yield ctx
    # cleanup test skill if present
    try:
        ctx.learning.repository.delete("skill_modo_prueba_real")
    except Exception:
        pass
    ctx.db.close()


@pytest.mark.asyncio
async def test_learned_skill_teach_persist_execute(app_ctx: AppContext):
    learning = app_ctx.learning
    skill = LearnedSkill(
        skill_id="skill_modo_prueba_real",
        name="modo prueba",
        trigger_phrases=["modo prueba"],
        steps=[
            SkillStep(tool="app.open", args={"executable_id": "calculator"}),
            SkillStep(tool="app.open", args={"executable_id": "notepad"}),
            SkillStep(tool="audio.volume.set", args={"level": 25}),
        ],
    )
    # Remember current volume to restore
    session = app_ctx.create_session()

    async def submit(sid: str, **kwargs):
        return await app_ctx.submit_tool(sid, **kwargs)

    got = await app_ctx.submit_tool(
        session.session_id,
        tool_id="audio.volume.get",
        arguments={},
        expected_risk=RiskLevel.L0,
    )
    original = (getattr(got, "result", None) or {}).get("level", 50)

    saved = learning.repository.save(skill, confirm=True)
    assert saved.enabled

    # Simulate restart by reloading repository
    learning.repository.load_all()
    recovered = learning.repository.get("skill_modo_prueba_real")
    assert recovered is not None

    match = learning.try_resolve_skill("modo prueba")
    assert match and match["skill_id"] == "skill_modo_prueba_real"

    receipt, paused = await learning.executor.run(
        recovered,
        session_id=session.session_id,
        submit_tool=submit,
    )
    assert paused is None
    assert receipt.steps_completed >= 2
    assert receipt.result in {"success", "partial"}

    # Restore volume
    await app_ctx.submit_tool(
        session.session_id,
        tool_id="audio.volume.set",
        arguments={"level": int(original)},
        expected_risk=RiskLevel.L1,
    )
    learning.repository.delete("skill_modo_prueba_real")
