"""Gemini Live realtime backend — text (2A) + optional PCM wire (2B). Never executes tools."""

from __future__ import annotations

import array
import asyncio
import base64
import logging
import os
from collections.abc import AsyncIterator, Awaitable, Callable, Mapping
from dataclasses import dataclass, field
from typing import Any

from jarvis_ai_contracts.realtime import (
    BoundedRealtimeContext,
    ConversationBackendKind,
    RealtimeConversationEvent,
    RealtimeEventType,
)
from jarvis_ai_contracts.tool_intent import ToolIntentProposal
from jarvis_contracts.config import Environment
from jarvis_contracts.ids import new_id

log = logging.getLogger("jarvis")

# Live model that accepts TEXT + function calling. Override with JARVIS_GEMINI_LIVE_MODEL.
DEFAULT_GEMINI_LIVE_MODEL = "gemini-2.0-flash-live-001"
GEMINI_LIVE_INPUT_RATE_HZ = 16_000
GEMINI_LIVE_OUTPUT_RATE_HZ = 24_000

# L0/L1 conversational tools only — no risk levels, no full catalog, no L2+.
LIVE_FUNCTION_DECLARATIONS: list[dict[str, Any]] = [
    {
        "name": "audio.volume.get",
        "description": "Get current system output volume (0-100).",
        "parameters": {
            "type": "object",
            "properties": {},
            "additionalProperties": False,
        },
    },
    {
        "name": "audio.volume.set",
        "description": "Set system output volume.",
        "parameters": {
            "type": "object",
            "properties": {
                "level": {"type": "integer", "description": "Absolute volume 0-100"},
                "delta": {"type": "integer", "description": "Relative change"},
                "relative": {"type": "string", "enum": ["up", "down"]},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "window.list",
        "description": "List top-level windows.",
        "parameters": {
            "type": "object",
            "properties": {},
            "additionalProperties": False,
        },
    },
    {
        "name": "window.active",
        "description": "Get the foreground window.",
        "parameters": {
            "type": "object",
            "properties": {},
            "additionalProperties": False,
        },
    },
]

LiveSessionFactory = Callable[..., Awaitable[Any]]


class GeminiLiveUnavailableError(RuntimeError):
    """Raised in DEVELOPMENT/TEST when gemini_live is requested without key/SDK/factory."""


def _sdk_available() -> bool:
    try:
        import google.genai  # noqa: F401

        return True
    except Exception:
        return False


def _as_dict(value: Any) -> dict[str, Any]:
    if value is None:
        return {}
    if isinstance(value, Mapping):
        return dict(value)
    if hasattr(value, "model_dump"):
        try:
            dumped = value.model_dump()
            return dict(dumped) if isinstance(dumped, Mapping) else {}
        except Exception:
            return {}
    return {}


def _context_system_instruction(context: BoundedRealtimeContext) -> str:
    parts = [
        "You are Jarvis, a desktop assistant. Propose tools; never claim you executed them.",
        "Speak Spanish (es-MX) unless the user writes in another language.",
        context.identity_block,
        context.soul_block,
        context.user_block,
        context.response_style_block,
        context.active_referent_block,
        context.capability_summary,
    ]
    if context.active_task_summary:
        parts.append(f"Active task: {context.active_task_summary}")
    if context.recent_turns:
        lines = ["Recent turns:"]
        for role, text in context.recent_turns[-8:]:
            lines.append(f"{role}: {text}")
        parts.append("\n".join(lines))
    return "\n\n".join(p.strip() for p in parts if p and str(p).strip())


def _extract_text(message: Any) -> str:
    direct = getattr(message, "text", None)
    if isinstance(direct, str) and direct.strip():
        return direct.strip()
    payload = getattr(message, "server_content", None)
    turn = getattr(payload, "model_turn", None) if payload is not None else None
    parts = getattr(turn, "parts", None) if turn is not None else None
    chunks: list[str] = []
    for part in parts or []:
        text = getattr(part, "text", None)
        if isinstance(text, str) and text:
            chunks.append(text)
    return "".join(chunks).strip()


def _turn_complete(message: Any) -> bool:
    payload = getattr(message, "server_content", None)
    if payload is None:
        return bool(getattr(message, "turn_complete", False))
    return bool(
        getattr(payload, "turn_complete", False) or getattr(payload, "generation_complete", False)
    )


def _function_calls(message: Any) -> list[Any]:
    tool_call = getattr(message, "tool_call", None)
    if tool_call is None:
        return []
    calls = getattr(tool_call, "function_calls", None) or []
    return list(calls)


def resample_pcm_s16le(pcm: bytes, src_hz: int, dst_hz: int) -> bytes:
    """Linear resample of mono pcm_s16le. Gemini wire format, not a capture device."""
    if not pcm or src_hz == dst_hz or src_hz <= 0 or dst_hz <= 0:
        return pcm
    raw = pcm[: len(pcm) - (len(pcm) % 2)]
    samples = array.array("h")
    samples.frombytes(raw)
    n_src = len(samples)
    if n_src == 0:
        return b""
    n_dst = max(1, int(round(n_src * dst_hz / src_hz)))
    out = array.array("h")
    if n_src == 1:
        out.extend([samples[0]] * n_dst)
        return out.tobytes()
    last = n_src - 1
    scale = last / (n_dst - 1)
    for i in range(n_dst):
        pos = i * scale
        i0 = int(pos)
        i1 = min(i0 + 1, last)
        frac = pos - i0
        val = int(samples[i0] * (1.0 - frac) + samples[i1] * frac)
        if val > 32767:
            val = 32767
        elif val < -32768:
            val = -32768
        out.append(val)
    return out.tobytes()


def _extract_audio(message: Any) -> bytes:
    data = getattr(message, "data", None)
    if isinstance(data, (bytes, bytearray)):
        return bytes(data)
    payload = getattr(message, "server_content", None)
    turn = getattr(payload, "model_turn", None) if payload is not None else None
    for part in getattr(turn, "parts", None) or []:
        inline = getattr(part, "inline_data", None) or getattr(part, "inlineData", None)
        if inline is None:
            continue
        raw = getattr(inline, "data", None)
        if isinstance(raw, (bytes, bytearray)):
            return bytes(raw)
        if isinstance(raw, str) and raw:
            try:
                return base64.b64decode(raw)
            except Exception:
                return b""
    return b""


class _GoogleLiveSessionAdapter:
    """Wraps google-genai async context manager as start/close session."""

    def __init__(self, cm: Any, session: Any) -> None:
        self._cm = cm
        self._session = session

    async def send_client_content(self, **kwargs: Any) -> Any:
        return await self._session.send_client_content(**kwargs)

    async def send_tool_response(self, **kwargs: Any) -> Any:
        return await self._session.send_tool_response(**kwargs)

    async def send_realtime_input(self, **kwargs: Any) -> Any:
        return await self._session.send_realtime_input(**kwargs)

    def receive(self) -> AsyncIterator[Any]:
        return self._session.receive()

    async def close(self) -> None:
        await self._cm.__aexit__(None, None, None)


async def _connect_google_genai(*, api_key: str, model: str, config: dict[str, Any]) -> Any:
    from google import genai  # type: ignore[import-not-found]

    client = genai.Client(api_key=api_key)
    cm = client.aio.live.connect(model=model, config=config)
    session = await cm.__aenter__()
    return _GoogleLiveSessionAdapter(cm, session)


@dataclass
class GeminiRealtimeConversationBackend:
    """RealtimeConversationBackend over Gemini Live. Proposes tools; never executes."""

    kind: str = ConversationBackendKind.GEMINI_LIVE.value
    live_session_factory: LiveSessionFactory | None = None
    api_key: str | None = None
    model: str = DEFAULT_GEMINI_LIVE_MODEL
    environment: Environment | str | None = None
    enable_audio: bool = False
    _session_id: str | None = None
    _context: BoundedRealtimeContext | None = None
    _queue: asyncio.Queue[RealtimeConversationEvent | None] = field(default_factory=asyncio.Queue)
    _closed: bool = False
    _live: Any | None = None
    _pump: asyncio.Task[Any] | None = None
    _unavailable_reason: str | None = None
    _connect_attempts: int = 0
    _pending_calls: dict[str, str] = field(default_factory=dict)
    # Intentionally NO broker / windows / browser / submit_tool handles.

    @classmethod
    def from_env(
        cls,
        *,
        live_session_factory: LiveSessionFactory | None = None,
        environment: Environment | str | None = None,
    ) -> GeminiRealtimeConversationBackend:
        key = (os.environ.get("GEMINI_API_KEY") or "").strip() or None
        model = (os.environ.get("JARVIS_GEMINI_LIVE_MODEL") or "").strip() or DEFAULT_GEMINI_LIVE_MODEL
        backend = cls(
            live_session_factory=live_session_factory,
            api_key=key,
            model=model,
            environment=environment,
        )
        backend.ensure_ready()
        return backend

    def ensure_ready(self) -> None:
        if self.live_session_factory is not None:
            return
        missing: list[str] = []
        if not self.api_key:
            missing.append("GEMINI_API_KEY")
        if not _sdk_available():
            missing.append("google-genai")
        if not missing:
            return
        msg = f"gemini_live requested but unavailable: {', '.join(missing)}"
        log.error(msg)
        env = self.environment
        env_val = getattr(env, "value", env)
        if env in {Environment.DEVELOPMENT, Environment.TEST} or env_val in {
            Environment.DEVELOPMENT.value,
            Environment.TEST.value,
        }:
            raise GeminiLiveUnavailableError(msg)
        self._unavailable_reason = msg

    def _live_config(self, context: BoundedRealtimeContext) -> dict[str, Any]:
        return {
            "response_modalities": ["AUDIO"] if self.enable_audio else ["TEXT"],
            "system_instruction": _context_system_instruction(context),
            "tools": [{"function_declarations": list(LIVE_FUNCTION_DECLARATIONS)}],
        }

    async def _connect(self, context: BoundedRealtimeContext) -> Any:
        self._connect_attempts += 1
        factory = self.live_session_factory
        if factory is not None:
            return await factory(
                api_key=self.api_key,
                model=self.model,
                config=self._live_config(context),
            )
        if not self.api_key:
            raise GeminiLiveUnavailableError("GEMINI_API_KEY missing")
        return await _connect_google_genai(
            api_key=self.api_key,
            model=self.model,
            config=self._live_config(context),
        )

    async def start_session(
        self,
        *,
        session_id: str,
        context: BoundedRealtimeContext,
    ) -> dict[str, Any]:
        self._session_id = session_id
        self._context = context
        self._closed = False
        self._connect_attempts = 0
        await self._emit(
            RealtimeEventType.SESSION_STARTED,
            {
                "kind": self.kind,
                "included": list(context.included),
                "model": self.model,
                "audio": self.enable_audio,
            },
        )
        if self._unavailable_reason:
            await self._emit(
                RealtimeEventType.SESSION_ERROR,
                {"error": "GeminiLiveUnavailable", "detail": self._unavailable_reason},
            )
            return {"status": "error", "session_id": session_id, "kind": self.kind}

        last_exc: BaseException | None = None
        for _attempt in range(2):
            try:
                self._live = await self._connect(context)
                last_exc = None
                break
            except Exception as exc:
                last_exc = exc
                log.warning("gemini live connect failed (attempt %s): %s", self._connect_attempts, type(exc).__name__)
        if last_exc is not None:
            await self._emit(
                RealtimeEventType.SESSION_ERROR,
                {"error": type(last_exc).__name__, "detail": str(last_exc)[:200]},
            )
            return {
                "status": "error",
                "session_id": session_id,
                "kind": self.kind,
                "error": type(last_exc).__name__,
            }

        self._pump = asyncio.create_task(self._pump_live(), name=f"jarvis-gemini-live-{session_id}")
        return {"status": "started", "session_id": session_id, "kind": self.kind}

    async def send_audio_chunk(self, pcm: bytes, *, sample_rate_hz: int) -> None:
        live = self._live
        if live is None or self._closed:
            await self._emit(RealtimeEventType.SESSION_ERROR, {"error": "NO_LIVE_SESSION"})
            return
        if not pcm:
            return
        wire = resample_pcm_s16le(bytes(pcm), int(sample_rate_hz or GEMINI_LIVE_INPUT_RATE_HZ), GEMINI_LIVE_INPUT_RATE_HZ)
        blob = {"data": wire, "mime_type": f"audio/pcm;rate={GEMINI_LIVE_INPUT_RATE_HZ}"}
        try:
            await live.send_realtime_input(audio=blob)
        except TypeError:
            try:
                await live.send_realtime_input(media=blob)
            except Exception as exc:
                await self._emit(RealtimeEventType.SESSION_ERROR, {"error": type(exc).__name__})
        except Exception as exc:
            await self._emit(RealtimeEventType.SESSION_ERROR, {"error": type(exc).__name__})

    async def send_text(self, text: str) -> None:
        assert self._session_id is not None
        cleaned = " ".join((text or "").split()).strip()
        await self._emit(RealtimeEventType.USER_TRANSCRIPT, {"text": cleaned, "final": True})
        live = self._live
        if live is None:
            await self._emit(RealtimeEventType.SESSION_ERROR, {"error": "NO_LIVE_SESSION"})
            return
        try:
            await live.send_client_content(
                turns={"role": "user", "parts": [{"text": cleaned}]},
                turn_complete=True,
            )
        except TypeError:
            await live.send_client_content(turns={"parts": [{"text": cleaned}]})
        except Exception as exc:
            await self._emit(RealtimeEventType.SESSION_ERROR, {"error": type(exc).__name__})

    def receive_events(self) -> AsyncIterator[RealtimeConversationEvent]:
        return self._iter_events()

    async def _iter_events(self) -> AsyncIterator[RealtimeConversationEvent]:
        while True:
            item = await self._queue.get()
            if item is None:
                break
            yield item

    async def send_tool_result(self, *, call_id: str, result: dict[str, Any]) -> None:
        live = self._live
        if live is None:
            return
        name = str(result.get("tool_id") or self._pending_calls.pop(call_id, "") or "")
        payload = {
            "id": call_id,
            "name": name,
            "response": {"result": {k: result.get(k) for k in ("status", "tool_id", "error_code") if k in result}},
        }
        try:
            await live.send_tool_response(function_responses=[payload])
        except Exception as exc:
            log.warning("gemini send_tool_result failed: %s", type(exc).__name__)
            await self._emit(RealtimeEventType.SESSION_ERROR, {"error": type(exc).__name__})

    async def interrupt(self) -> None:
        if self._session_id is None:
            return
        live = self._live
        if live is not None and hasattr(live, "send_realtime_input"):
            try:
                await live.send_realtime_input(activity="INTERRUPT")
            except Exception:
                try:
                    await live.send_realtime_input(activity_end=True)
                except Exception:
                    pass
        await self._emit(RealtimeEventType.INTERRUPTED, {"reason": "client_interrupt"})

    async def close_session(self) -> None:
        self._closed = True
        pump = self._pump
        self._pump = None
        if pump is not None:
            pump.cancel()
            try:
                await pump
            except (asyncio.CancelledError, Exception):
                pass
        live = self._live
        self._live = None
        if live is not None and hasattr(live, "close"):
            try:
                await live.close()
            except Exception:
                pass
        if self._session_id:
            await self._emit(RealtimeEventType.SESSION_CLOSED, {})
        await self._queue.put(None)

    async def _pump_live(self) -> None:
        live = self._live
        if live is None:
            return
        try:
            async for message in live.receive():
                if self._closed:
                    break
                await self._ingest_message(message)
        except asyncio.CancelledError:
            return
        except Exception as exc:
            if not self._closed:
                await self._emit(RealtimeEventType.SESSION_ERROR, {"error": type(exc).__name__})

    async def _ingest_message(self, message: Any) -> None:
        assert self._session_id is not None
        usage = getattr(message, "usage_metadata", None)
        if usage is not None:
            await self._emit(RealtimeEventType.USAGE, {"usage": _as_dict(usage)})
        for fc in _function_calls(message):
            call_id = str(getattr(fc, "id", None) or new_id("call"))
            name = str(getattr(fc, "name", "") or "")
            args = _as_dict(getattr(fc, "args", None) or getattr(fc, "arguments", None))
            proposal = ToolIntentProposal(
                session_id=self._session_id,
                call_id=call_id,
                tool_id=name,
                arguments=args,
                source_backend=self.kind,
                reason="gemini_function_call",
            )
            self._pending_calls[call_id] = name
            await self._queue.put(
                RealtimeConversationEvent(
                    type=RealtimeEventType.TOOL_INTENT_PROPOSED,
                    session_id=self._session_id,
                    payload={"call_id": call_id, "tool_id": name},
                    tool_intent=proposal,
                )
            )
        text = _extract_text(message)
        if text:
            await self._emit(RealtimeEventType.ASSISTANT_TEXT, {"text": text})
        audio = _extract_audio(message)
        if audio:
            await self._emit(
                RealtimeEventType.ASSISTANT_AUDIO_CHUNK,
                {
                    "encoding": "pcm_s16le",
                    "sample_rate_hz": GEMINI_LIVE_OUTPUT_RATE_HZ,
                    "pcm": audio,
                    "bytes": len(audio),
                },
            )
        if _turn_complete(message):
            await self._emit(RealtimeEventType.TURN_COMPLETE, {"speak_text": text})

    async def _emit(self, event_type: RealtimeEventType, payload: dict[str, Any]) -> None:
        sid = self._session_id or "ses_unknown"
        # Never put secrets in events.
        safe = {k: v for k, v in payload.items() if k.lower() not in {"api_key", "gemini_api_key"}}
        await self._queue.put(
            RealtimeConversationEvent(type=event_type, session_id=sid, payload=safe)
        )
