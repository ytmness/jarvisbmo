from __future__ import annotations

from jarvis_core.ai.orchestrator import AiOrchestrator
from jarvis_events.bus import InMemoryEventBus


class _NoopAdapter:
    last_status: dict = {}

    async def send(self, msg: dict) -> None:
        return None

    def subscribe_execution(self, execution_id: str):
        raise NotImplementedError

    def unsubscribe_execution(self, execution_id: str) -> None:
        return None

    async def request_models(self, *, refresh: bool = False) -> dict:
        return {}


def test_session_turns_are_remembered_and_formatted() -> None:
    orch = AiOrchestrator(root=".", bus=InMemoryEventBus(), adapter=_NoopAdapter())  # type: ignore[arg-type]
    orch._remember_turn("ses_a", "hola jarvis", "Hola, soy Jarvis.")
    orch._remember_turn("ses_a", "qué dijiste", "Que soy Jarvis.")
    block = orch._format_session_turns("ses_a")
    assert block is not None
    assert "Usuario: hola jarvis" in block
    assert "Jarvis: Hola, soy Jarvis." in block
    assert "qué dijiste" in block
    assert orch._format_session_turns("ses_other") is None


def test_session_turns_stay_bounded() -> None:
    orch = AiOrchestrator(root=".", bus=InMemoryEventBus(), adapter=_NoopAdapter())  # type: ignore[arg-type]
    orch.max_session_turns = 4
    for i in range(6):
        orch._remember_turn("ses_a", f"u{i}", f"a{i}")
    turns = orch.session_turns["ses_a"]
    assert len(turns) == 4
    assert turns[0][1] == "u4"


def test_compose_prompt_includes_conversation_before_user() -> None:
    orch = AiOrchestrator(root=".", bus=InMemoryEventBus(), adapter=_NoopAdapter())  # type: ignore[arg-type]
    text = orch._compose_prompt(
        "ahora sí",
        instructions="Eres Jarvis.",
        conversation="Usuario: hola\nJarvis: hola",
    )
    assert text.index("Eres Jarvis.") < text.index("Usuario: hola")
    assert text.index("Usuario: hola") < text.index("ahora sí")


def test_clear_session_memory() -> None:
    orch = AiOrchestrator(root=".", bus=InMemoryEventBus(), adapter=_NoopAdapter())  # type: ignore[arg-type]
    orch._remember_turn("ses_a", "hola", "hola")
    orch.clear_session_memory("ses_a")
    assert orch._format_session_turns("ses_a") is None
