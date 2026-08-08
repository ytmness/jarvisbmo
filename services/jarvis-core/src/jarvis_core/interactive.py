"""Interactive local runner for Jarvis Conversation Runtime (Phase 10)."""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
from pathlib import Path


def _print_banner(status: dict) -> None:
    print("=== Jarvis Interactive Runtime ===")
    print(f"Startup mode: {status.get('startup_mode', 'unknown')}")
    backends = status.get("backends") or {}
    for key in ("AI", "Windows", "Audio", "Memory", "Graphify", "Browser", "Vision", "Wake"):
        print(f"  {key:10} {backends.get(key, 'unknown')}")
    warning = status.get("warning")
    if warning:
        print()
        print(f"!!! {warning} !!!")
        print("Interactive session may use fake/simulated backends.")
    print()


def _validate_runtime(ctx, caps) -> list[str]:
    """Explicit validation step before entering DORMANT/ready."""
    issues: list[str] = []
    modes = getattr(ctx, "effective_modes", {}) or {}
    for plane in ("windows", "audio", "memory", "browser", "graph", "vision", "cursor"):
        if plane not in modes:
            issues.append(f"mode_missing:{plane}")
    speech = (getattr(ctx, "audio_services", {}) or {}).get("speech")
    if speech is None:
        issues.append("speech_backend_missing")
    else:
        try:
            voices = speech.list_voices() if hasattr(speech, "list_voices") else []
            if not voices:
                issues.append("sapi_voices_empty")
        except Exception as exc:
            issues.append(f"sapi_error:{type(exc).__name__}")
    wake = os.environ.get("JARVIS_WAKE_MODE", "push_to_talk")
    if wake in {"local", "commercial_local"}:
        issues.append("wake_model_missing_or_unwired")
    warning = caps.warning_code()
    if warning:
        issues.append(warning)
    return issues


async def _run(
    *,
    turns: int,
    auto_wake: bool,
    text_turns: list[str] | None,
    diagnostic_logs: bool,
) -> int:
    from jarvis_contracts.config import Environment, JarvisRuntimeConfig
    from jarvis_core.app import AppContext
    from jarvis_core.diagnostics.capability_registry import build_capability_registry
    from jarvis_core.diagnostics.runtime_mode import resolve_startup_mode

    if diagnostic_logs:
        os.environ.setdefault("JARVIS_VOICE_DEBUG", "1")

    root = Path(__file__).resolve().parents[4]
    ctx = AppContext.create(root=root, config=JarvisRuntimeConfig(environment=Environment.DEVELOPMENT))
    caps = build_capability_registry(ctx)
    startup = resolve_startup_mode(ctx)
    status = {
        "startup_mode": startup,
        "backends": {
            "AI": ctx.effective_modes.get("cursor"),
            "Windows": ctx.effective_modes.get("windows"),
            "Audio": ctx.effective_modes.get("audio"),
            "Memory": ctx.effective_modes.get("memory"),
            "Graphify": ctx.effective_modes.get("graph"),
            "Browser": ctx.effective_modes.get("browser"),
            "Vision": ctx.effective_modes.get("vision"),
            "Wake": "fake" if os.environ.get("JARVIS_WAKE_MODE") == "fake" else "push_to_talk",
        },
        "warning": caps.warning_code(),
    }
    _print_banner(status)

    issues = _validate_runtime(ctx, caps)
    print("Runtime validation:")
    if issues:
        for issue in issues:
            print(f"  - {issue}")
    else:
        print("  - ok")
    print()

    runtime = ctx.create_session()
    conv = runtime.conversation
    assert conv is not None
    print(f"Session: {runtime.session_id}")
    print(f"State: conversation={conv.activity} assistant={runtime.state_machine.state.value}")
    print("Ready (DORMANT). Push-to-talk / wake then speak, or use --text.")
    print("Sleep phrases: 'puedes dormir', 'eso es todo', 'gracias Jarvis'.")
    print()

    if auto_wake or text_turns:
        woke = await conv.activate(source="cli", speak_ack=not bool(text_turns))
        print(json.dumps({"wake": woke.get("status"), "conversation": conv.activity}, ensure_ascii=False))

    completed = 0
    try:
        if text_turns:
            for line in text_turns:
                if conv.activity == "DORMANT":
                    await conv.activate(source="cli", speak_ack=False)
                result = await _text_turn(runtime, line)
                print(json.dumps(result, ensure_ascii=False, default=str))
                if diagnostic_logs and conv.last_routing:
                    print(json.dumps({"routing": conv.last_routing}, ensure_ascii=False, default=str))
                completed += 1
                if result.get("slept") or result.get("activity") == "DORMANT":
                    break
        else:
            while completed < turns:
                if conv.activity == "DORMANT":
                    print("Press Enter to activate (push-to-talk wake)…", flush=True)
                    await asyncio.to_thread(sys.stdin.readline)
                    await conv.activate(source="ptt", speak_ack=True)
                result = await conv.run_turn(source="ptt")
                print(json.dumps(result, ensure_ascii=False, default=str))
                if diagnostic_logs:
                    print(
                        json.dumps(
                            {
                                "routing": conv.last_routing,
                                "latency": getattr(runtime.audio, "last_latency", None),
                            },
                            ensure_ascii=False,
                            default=str,
                        )
                    )
                completed += 1
                if result.get("slept") or result.get("activity") == "DORMANT":
                    print("DORMANT — session sleeping.")
                    break
    finally:
        if conv is not None:
            await conv.enter_dormant()
            conv.stop()
        print("Shutdown clean.")
    return 0


async def _text_turn(runtime, text: str) -> dict:
    audio = runtime.audio
    conv = runtime.conversation
    from jarvis_state.conversation import ConversationState

    sm = conv.conversation_sm
    if sm.state == ConversationState.DORMANT:
        sm.force(ConversationState.AWAKE, reason="text_wake")
    sm.force(ConversationState.ROUTING, reason="text")

    intent_result = None
    if audio.intent_handler is not None:
        intent_result = await audio.intent_handler(text)
    if intent_result and intent_result.get("route") in {"fast_path", "sleep", "stop"}:
        speak = intent_result.get("speak_text") or ""
        if speak and audio.speech is not None:
            from jarvis_audio_contracts.models import SpeechRequest
            from jarvis_contracts.ids import new_id

            await audio.speech.speak(
                SpeechRequest(text=speak, session_id=runtime.session_id, request_id=new_id("req"), language="es-MX")
            )
        if intent_result.get("route") == "sleep":
            await conv.enter_dormant()
            return {**intent_result, "activity": conv.activity, "slept": True, "transcript": text}
        if sm.can_transition(ConversationState.WAITING_FOLLOWUP):
            sm.transition(ConversationState.WAITING_FOLLOWUP, reason="text_done")
        else:
            sm.force(ConversationState.WAITING_FOLLOWUP, reason="text_done")
        conv.touch()
        conv.last_routing = {
            "route": intent_result.get("route"),
            "intent": intent_result.get("intent"),
            "tool_id": intent_result.get("tool_id"),
            "capability_status": intent_result.get("capability_status"),
            "reason_code": intent_result.get("reason_code"),
        }
        return {**intent_result, "activity": conv.activity, "transcript": text}

    if audio.ai_ask is None:
        return {"status": "no_ai", "activity": conv.activity, "transcript": text}
    if sm.can_transition(ConversationState.THINKING):
        sm.transition(ConversationState.THINKING, reason="ai")
    ai = await audio.ai_ask(text)
    reply = (ai or {}).get("speak_text") or (ai or {}).get("response_text") or ""
    if reply and audio.speech is not None:
        from jarvis_audio_contracts.models import SpeechRequest
        from jarvis_contracts.ids import new_id

        await audio.speech.speak(
            SpeechRequest(text=reply, session_id=runtime.session_id, request_id=new_id("req"), language="es-MX")
        )
    if sm.can_transition(ConversationState.WAITING_FOLLOWUP):
        sm.transition(ConversationState.WAITING_FOLLOWUP, reason="ai_done")
    else:
        sm.force(ConversationState.WAITING_FOLLOWUP, reason="ai_done")
    conv.touch()
    return {"status": "ai", "ai": ai, "activity": conv.activity, "transcript": text, "route": "cursor"}


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="jarvis-interactive")
    parser.add_argument("--turns", type=int, default=20)
    parser.add_argument("--auto-wake", action="store_true")
    parser.add_argument(
        "--text",
        action="append",
        default=[],
        help="Run a text turn (repeatable). Skips microphone.",
    )
    parser.add_argument(
        "--diagnostic-logs",
        action="store_true",
        help="Print routing/latency diagnostics after each turn (also sets JARVIS_VOICE_DEBUG=1).",
    )
    args = parser.parse_args(argv)
    # Never surprise a real-feel session with silent fakes.
    if os.environ.get("JARVIS_BROWSER_MODE") == "fake" or os.environ.get("JARVIS_GRAPH_MODE") == "fake":
        print("Note: fake plane env vars detected — will show INTERACTIVE_RUNTIME_HAS_FAKE_BACKENDS if applicable.")
    raise SystemExit(
        asyncio.run(
            _run(
                turns=args.turns,
                auto_wake=args.auto_wake,
                text_turns=args.text or None,
                diagnostic_logs=args.diagnostic_logs,
            )
        )
    )


if __name__ == "__main__":
    main()
