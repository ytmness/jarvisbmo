"""Multi-turn conversation lifecycle over wake + PTT turns."""

from __future__ import annotations

import asyncio
import os
import time
from collections.abc import Awaitable
from dataclasses import dataclass, field
from typing import Any, Callable

from jarvis_audio.voice_confirm import VoiceSleepMatcher
from jarvis_audio.wakeword import WakeBackendKind, WakeWordBackend
from jarvis_contracts.ids import new_id
from jarvis_state.conversation import ConversationState, ConversationStateMachine

ConversationStateHook = Callable[[ConversationState, str], None]
MultiModelTextHandler = Callable[[str], Awaitable[dict[str, Any]]]


@dataclass
class ConversationSession:
    """Keeps WAITING_FOLLOWUP without repeating activation each turn.

    Stage 1 multi-model: holds DelegatedTask bookkeeping + optional text dispatcher
    (wired by jarvis-core). No broker/Windows handles here — jarvis-audio stays thin.
    """

    session_id: str
    state_machine: Any  # global AssistantState machine (tools)
    audio: Any
    wake: WakeWordBackend
    conversation_sm: ConversationStateMachine | None = None
    submit_fast_path: Any | None = None
    followup_timeout_seconds: int = 45
    idle_sleep_seconds: int = 90
    sleep_matcher: VoiceSleepMatcher = field(default_factory=VoiceSleepMatcher)
    last_activity_monotonic: float = field(default_factory=time.monotonic)
    last_trace: dict[str, Any] | None = None
    last_routing: dict[str, Any] | None = None
    last_context: dict[str, Any] | None = None
    db: Any | None = None
    # Multi-model session state (duck-typed DelegatedTask / DeepTaskResult).
    active_tasks: dict[str, Any] = field(default_factory=dict)
    recent_turns: list[tuple[str, str]] = field(default_factory=list)
    last_deep_result: Any | None = None
    last_referent: dict[str, Any] | None = None
    multi_model_handler: MultiModelTextHandler | None = None
    max_recent_turns: int = 16
    _running: bool = False
    _state_history: list[str] = field(default_factory=list)

    def __post_init__(self) -> None:
        if self.conversation_sm is None:
            self.conversation_sm = ConversationStateMachine(session_id=self.session_id)
        try:
            self.followup_timeout_seconds = int(
                os.environ.get("JARVIS_CONVERSATION_FOLLOWUP_TIMEOUT_SECONDS", self.followup_timeout_seconds)
            )
            self.idle_sleep_seconds = int(
                os.environ.get("JARVIS_CONVERSATION_IDLE_SLEEP_SECONDS", self.idle_sleep_seconds)
            )
        except ValueError:
            pass
        # Mirror AudioPipeline conversational states into ConversationStateMachine.
        if self.audio is not None:
            self.audio.on_conversation_state = self._on_pipeline_state

    @property
    def activity(self) -> str:
        assert self.conversation_sm is not None
        return self.conversation_sm.state.value

    def touch(self) -> None:
        self.last_activity_monotonic = time.monotonic()

    def idle_expired(self) -> bool:
        return (time.monotonic() - self.last_activity_monotonic) >= float(self.idle_sleep_seconds)

    def followup_expired(self) -> bool:
        return (time.monotonic() - self.last_activity_monotonic) >= float(self.followup_timeout_seconds)

    def register_task(self, task: Any) -> None:
        task_id = getattr(task, "task_id", None)
        if not task_id:
            return
        self.active_tasks[str(task_id)] = task

    def complete_task(self, task_id: str, result: Any) -> None:
        task = self.active_tasks.get(task_id)
        status = getattr(result, "status", None)
        if task is not None and hasattr(task, "touch"):
            try:
                task.touch(status=status)
            except Exception:
                if status is not None:
                    try:
                        task.status = status
                    except Exception:
                        pass
            summary = getattr(result, "speak_text", None) or getattr(result, "response_text", None) or ""
            try:
                task.result_summary = str(summary)[:200]
            except Exception:
                pass
        self.last_deep_result = result
        status_val = getattr(status, "value", status)
        if status_val in {"COMPLETED", "FAILED", "CANCELLED"}:
            self.active_tasks.pop(task_id, None)

    async def cancel_active_deep_tasks(self) -> list[str]:
        cancelled: list[str] = []
        for tid, task in list(self.active_tasks.items()):
            status = getattr(task, "status", None)
            status_val = getattr(status, "value", status)
            if status_val != "RUNNING":
                continue
            if hasattr(task, "touch"):
                try:
                    # Prefer enum on task if present.
                    from enum import Enum

                    st = getattr(type(status), "CANCELLED", None) if status is not None else None
                    if isinstance(status, Enum) and hasattr(type(status), "CANCELLED"):
                        task.touch(status=type(status).CANCELLED)
                    elif st is not None:
                        task.touch(status=st)
                    else:
                        task.status = "CANCELLED"
                except Exception:
                    try:
                        task.status = "CANCELLED"
                    except Exception:
                        pass
            else:
                try:
                    task.status = "CANCELLED"
                except Exception:
                    pass
            cancelled.append(tid)
            self.active_tasks.pop(tid, None)
        return cancelled

    def remember_turn(self, role: str, text: str) -> None:
        cleaned = " ".join((text or "").split()).strip()
        if not cleaned:
            return
        self.recent_turns.append((role, cleaned))
        if len(self.recent_turns) > self.max_recent_turns:
            self.recent_turns = self.recent_turns[-self.max_recent_turns :]

    def referent_snapshot(self) -> dict[str, Any]:
        return dict(self.last_referent or {})

    def snapshot_session_context(self) -> dict[str, Any]:
        running = []
        for tid, task in self.active_tasks.items():
            status = getattr(task, "status", None)
            if getattr(status, "value", status) == "RUNNING":
                running.append(tid)
        return {
            "session_id": self.session_id,
            "activity": self.activity,
            "recent_turns": list(self.recent_turns),
            "active_task_ids": running,
            "last_referent": dict(self.last_referent or {}),
            "last_deep_result_status": getattr(
                getattr(self.last_deep_result, "status", None),
                "value",
                getattr(self.last_deep_result, "status", None),
            ),
        }

    async def run_text_turn(self, text: str) -> dict[str, Any]:
        """Text entry for Stage 1 multi-model dispatcher (no mic required)."""
        cleaned = " ".join((text or "").split()).strip()
        self.touch()
        turn_id = new_id("trn")
        if self.multi_model_handler is not None:
            result = await self.multi_model_handler(cleaned)
        else:
            handler = getattr(self.audio, "intent_handler", None) if self.audio is not None else None
            if handler is None:
                return {
                    "status": "no_handler",
                    "speak_text": "No hay handler de texto.",
                    "turn_id": turn_id,
                    "activity": self.activity,
                }
            handled = await handler(cleaned)
            result = dict(handled or {"status": "unhandled", "speak_text": "No entendí."})
        if not isinstance(result, dict):
            result = {"status": "error", "speak_text": "Error interno.", "raw": result}
        out = {**result, "turn_id": turn_id, "activity": self.activity}
        # Mirror routing onto session for persistence / diagnostics.
        routing = dict(self.last_routing or {})
        for key in ("route", "intent", "tool_id", "reason_code", "task_route", "profile_id"):
            if key in out and out[key] is not None:
                routing[key] = out[key]
        tr = out.get("task_route")
        if isinstance(tr, dict):
            routing["task_route_kind"] = tr.get("route_kind")
            routing["task_complexity"] = tr.get("complexity")
        self.last_routing = routing
        self._persist_turn(out, turn_id=turn_id)
        self.touch()
        return out

    def _mirror(self, target: ConversationState, *, reason: str) -> None:
        sm = self.conversation_sm
        assert sm is not None
        try:
            if sm.state == target:
                return
            if sm.can_transition(target):
                sm.transition(target, reason=reason)
            else:
                sm.force(target, reason=reason)
        except Exception:
            sm.force(target, reason=f"{reason}_force")
        self._state_history.append(target.value)
        if len(self._state_history) > 64:
            del self._state_history[:-64]

    def _on_pipeline_state(self, state: ConversationState | str, reason: str = "") -> None:
        if isinstance(state, str):
            try:
                state = ConversationState(state)
            except ValueError:
                return
        self._mirror(state, reason=reason or "pipeline")

    async def enter_dormant(self) -> None:
        sm = self.conversation_sm
        try:
            if sm.state == ConversationState.SPEAKING and sm.can_transition(ConversationState.SLEEPING):
                sm.transition(ConversationState.SLEEPING, reason="sleep")
            if sm.state == ConversationState.SLEEPING:
                sm.transition(ConversationState.DORMANT, reason="sleep_done")
            elif sm.state != ConversationState.DORMANT:
                sm.force(ConversationState.DORMANT, reason="sleep")
        except Exception:
            sm.force(ConversationState.DORMANT, reason="sleep_force")

    def _arm_wake(self, *, source: str) -> None:
        """Explicit activation is the push-to-talk gesture."""
        # start() arms PushToTalkWakeBackend; arm() is belt-and-suspenders.
        try:
            # start is async — caller must await activate()
            pass
        except Exception:
            pass
        if getattr(self.wake, "kind", None) == WakeBackendKind.PUSH_TO_TALK and hasattr(self.wake, "arm"):
            self.wake.arm()
        _ = source

    async def activate(self, *, source: str = "ptt", speak_ack: bool = True) -> dict[str, Any]:
        """Arm wake backend and transition DORMANT → AWAKE.

        Calling activate (API / CLI / interactive Enter) *is* the PTT gesture.
        """
        await self.wake.start()
        self._arm_wake(source=source)
        result = await self.wake.wait_for_wake()
        if not result.get("detected"):
            return {"status": "still_dormant", "source": source, **result}
        sm = self.conversation_sm
        try:
            if sm.state == ConversationState.DORMANT:
                sm.transition(ConversationState.AWAKE, reason=f"wake:{source}")
            elif sm.can_transition(ConversationState.AWAKE):
                sm.transition(ConversationState.AWAKE, reason=f"wake:{source}")
            else:
                sm.force(ConversationState.AWAKE, reason=f"wake:{source}")
        except Exception:
            sm.force(ConversationState.AWAKE, reason=f"wake_force:{source}")
        self._state_history.append(ConversationState.AWAKE.value)
        self.touch()
        if speak_ack and self.audio is not None and getattr(self.audio, "speech", None) is not None:
            from jarvis_audio_contracts.models import SpeechRequest

            try:
                await self.audio.speech.speak(
                    SpeechRequest(text="Te escucho.", session_id=self.session_id, language="es-MX", rate=1)
                )
            except Exception:
                pass
        return {"status": "awake", "source": source, "conversation_state": sm.state.value, **result}

    async def wake_up(self) -> dict[str, Any]:
        """Backward-compatible alias — arms PTT then wakes."""
        return await self.activate(source="api", speak_ack=True)

    def _persist_turn(self, turn: dict[str, Any], *, turn_id: str) -> None:
        db = self.db
        if db is None or not hasattr(db, "record_conversation_turn"):
            return
        routing = self.last_routing or {}
        latency = self.last_trace or {}
        spans = latency.get("spans_ms") or {}
        try:
            db.record_conversation_turn(
                self.session_id,
                turn_id=turn_id,
                conversation_state=self.activity,
                intent=routing.get("intent") or turn.get("intent"),
                route=routing.get("route") or turn.get("route"),
                tool_id=routing.get("tool_id") or turn.get("tool_id"),
                model_id=routing.get("model_id"),
                profile_id=routing.get("profile_id"),
                reason_code=routing.get("reason_code"),
                interruption_reason="barge_in" if turn.get("barge_in") else None,
                latency_first_audio_ms=latency.get("speech_end_to_first_audio_ms")
                or spans.get("speech_end_to_first_audio_ms"),
                latency_total_ms=latency.get("total_turn_latency_ms")
                or spans.get("total_turn_latency_ms")
                or latency.get("total_perceived_ms"),
                capability_ids=[routing["tool_id"]] if routing.get("tool_id") else None,
                tool_result_status=routing.get("tool_result_status") or turn.get("tool_result_status"),
            )
        except Exception:
            pass

    async def run_turn(self, *, source: str = "ptt") -> dict[str, Any]:
        csm = self.conversation_sm
        if self.idle_expired() and csm.state not in {ConversationState.DORMANT, ConversationState.SLEEPING}:
            await self.enter_dormant()
            return {"status": "idle_timeout", "activity": self.activity}

        if csm.state == ConversationState.WAITING_FOLLOWUP and self.followup_expired():
            await self.enter_dormant()
            return {"status": "followup_timeout", "activity": self.activity}

        if csm.state == ConversationState.DORMANT:
            woke = await self.activate(source=source, speak_ack=True)
            if woke.get("status") != "awake":
                return woke

        try:
            if csm.state in {ConversationState.AWAKE, ConversationState.WAITING_FOLLOWUP}:
                if csm.can_transition(ConversationState.LISTENING):
                    csm.transition(ConversationState.LISTENING, reason="turn_start")
                else:
                    csm.force(ConversationState.LISTENING, reason="turn_start")
                self._state_history.append(ConversationState.LISTENING.value)
        except Exception:
            csm.force(ConversationState.LISTENING, reason="turn_start_force")

        if hasattr(self.audio, "keep_conversation_active"):
            self.audio.keep_conversation_active = True

        self.touch()
        turn_id = new_id("trn")
        try:
            turn = await self.audio.push_to_talk()
        except Exception as exc:
            self._mirror(ConversationState.ERROR, reason=type(exc).__name__)
            err = {"status": "error", "error": type(exc).__name__, "activity": self.activity, "turn_id": turn_id}
            self._persist_turn(err, turn_id=turn_id)
            return err

        self.last_trace = getattr(self.audio, "last_latency", None)
        if isinstance(turn, dict):
            # Preserve richer routing from intent_handler if already attached.
            base_routing = dict(self.last_routing or {})
            base_routing.update(
                {
                    "route": turn.get("route") or base_routing.get("route"),
                    "intent": turn.get("intent") or base_routing.get("intent"),
                    "tool_id": turn.get("tool_id")
                    or (turn.get("ai") or {}).get("tool_id")
                    or base_routing.get("tool_id"),
                    "tool_result_status": turn.get("tool_result_status") or base_routing.get("tool_result_status"),
                    "reason_code": turn.get("reason_code") or base_routing.get("reason_code"),
                    "profile_id": base_routing.get("profile_id"),
                }
            )
            self.last_routing = base_routing
            dbg = turn.get("debug") or {}
            transcript = dbg.get("transcript") or turn.get("transcript") or ""
            if turn.get("barge_in"):
                self._mirror(ConversationState.CANCELLED, reason="barge_in")
            if (
                turn.get("route") == "sleep"
                or turn.get("barge_reason") == "sleep_keyword"
                or self.sleep_matcher.is_sleep(transcript)
            ):
                await self.enter_dormant()
                out = {**turn, "activity": self.activity, "slept": True, "turn_id": turn_id}
                self._persist_turn(out, turn_id=turn_id)
                return out

        try:
            if csm.state not in {
                ConversationState.DORMANT,
                ConversationState.SLEEPING,
                ConversationState.CANCELLED,
                ConversationState.ERROR,
            }:
                if csm.can_transition(ConversationState.WAITING_FOLLOWUP):
                    csm.transition(ConversationState.WAITING_FOLLOWUP, reason="await_followup")
                else:
                    csm.force(ConversationState.WAITING_FOLLOWUP, reason="await_followup")
                self._state_history.append(ConversationState.WAITING_FOLLOWUP.value)
            elif csm.state == ConversationState.CANCELLED:
                if csm.can_transition(ConversationState.WAITING_FOLLOWUP):
                    csm.transition(ConversationState.WAITING_FOLLOWUP, reason="after_cancel")
                else:
                    csm.force(ConversationState.WAITING_FOLLOWUP, reason="after_cancel")
        except Exception:
            pass
        self.touch()
        out = {**turn, "activity": self.activity, "turn_id": turn_id, "conversation": csm.to_public()}
        self._persist_turn(out, turn_id=turn_id)
        return out

    async def run_until_sleep(self, *, max_turns: int = 50) -> list[dict[str, Any]]:
        self._running = True
        await self.wake.start()
        self._arm_wake(source="loop")
        results: list[dict[str, Any]] = []
        try:
            for _ in range(max_turns):
                if not self._running:
                    break
                if getattr(self.wake, "kind", None) == WakeBackendKind.PUSH_TO_TALK and hasattr(self.wake, "arm"):
                    self.wake.arm()
                results.append(await self.run_turn(source="loop"))
                if results[-1].get("activity") == "DORMANT" or results[-1].get("slept"):
                    break
                await asyncio.sleep(0)
        finally:
            await self.wake.stop()
            self._running = False
        return results

    def stop(self) -> None:
        self._running = False
