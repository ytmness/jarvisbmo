"""Interactive local runner for Jarvis Conversation Runtime (Phase 10)."""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
from pathlib import Path


def _print_banner(status: dict) -> None:
    print("Jarvis listo.")
    backends = status.get("backends") or {}
    fakeish = [k for k, v in backends.items() if str(v).lower() in {"fake", "simulated"}]
    if fakeish:
        print(f"Aviso: backends no reales: {', '.join(fakeish)}")
    warning = status.get("warning")
    if warning:
        print(f"!!! {warning} !!!")
    print("Wake «oye Jarvis»: diferido (falta modelo local con licencia comercial).")
    print("Sesión: escucha continua por voz · «detente» corta · «puedes dormir» cierra")
    print("Tras dormir: Enter para volver a despertar (temporal hasta wake comercial).")
    print()


def _print_turn(result: dict, *, diagnostic_logs: bool) -> None:
    debug = result.get("debug") if isinstance(result.get("debug"), dict) else {}
    transcript = debug.get("transcript") or result.get("transcript") or ""
    transcript_raw = debug.get("transcript_raw") or (result.get("routing") or {}).get("transcript_raw")
    reply = (
        debug.get("reply")
        or result.get("speak_text")
        or result.get("reply")
        or ""
    )
    if isinstance(result.get("ai"), dict) and not reply:
        reply = result["ai"].get("speak_text") or result["ai"].get("response_text") or ""
    route = result.get("route") or (result.get("routing") or {}).get("route")
    if transcript:
        if transcript_raw and transcript_raw != transcript:
            print(f"Tú (STT): {transcript_raw}")
            print(f"Tú (corregido): {transcript}")
        else:
            print(f"Tú: {transcript}")
    if route and not diagnostic_logs:
        tool = result.get("tool_id") or (result.get("routing") or {}).get("tool_id")
        reason = result.get("reason_code") or (result.get("routing") or {}).get("reason_code")
        bits = [f"ruta={route}"]
        if tool:
            bits.append(f"tool={tool}")
        if reason:
            bits.append(f"reason={reason}")
        print(f"  [{', '.join(bits)}]")
    if reply:
        print(f"Jarvis: {reply}")
    elif result.get("status"):
        print(f"Jarvis: ({result.get('status')}" + (f" / {route}" if route else "") + ")")
    if diagnostic_logs:
        print(json.dumps(result, ensure_ascii=False, default=str))
        if result.get("routing"):
            print(json.dumps({"routing": result.get("routing")}, ensure_ascii=False, default=str))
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
    else:
        # Keep transcripts for the human-readable line without dumping JSON.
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
    if issues:
        print("Validación:")
        for issue in issues:
            print(f"  - {issue}")
        print()

    runtime = ctx.create_session()
    conv = runtime.conversation
    assert conv is not None
    print(f"Sesión {runtime.session_id} · DORMANT")
    print()

    # Hands-free default: wake immediately (no Enter) unless --no-auto-wake.
    if text_turns:
        woke = await conv.activate(source="cli", speak_ack=False)
        if diagnostic_logs:
            print(json.dumps({"wake": woke.get("status"), "conversation": conv.activity}, ensure_ascii=False))
    elif auto_wake:
        woke = await conv.activate(source="cli", speak_ack=True)
        if diagnostic_logs:
            print(json.dumps({"wake": woke.get("status"), "conversation": conv.activity}, ensure_ascii=False))

    completed = 0
    try:
        if text_turns:
            for line in text_turns:
                if conv.activity == "DORMANT":
                    await conv.activate(source="cli", speak_ack=False)
                result = await _text_turn(runtime, line)
                _print_turn(result, diagnostic_logs=diagnostic_logs)
                completed += 1
                if result.get("slept") or result.get("activity") == "DORMANT":
                    break
        else:
            while completed < turns:
                if conv.activity == "DORMANT":
                    print("Enter para despertar (wake «oye Jarvis» aún no disponible)…", flush=True)
                    await asyncio.to_thread(sys.stdin.readline)
                    await conv.activate(source="ptt", speak_ack=True)
                try:
                    result = await conv.run_turn(source="ptt")
                except asyncio.CancelledError:
                    print("Turno cancelado.")
                    break
                if diagnostic_logs and conv.last_routing:
                    result = {
                        **result,
                        "routing": conv.last_routing,
                        "latency": getattr(runtime.audio, "last_latency", None),
                    }
                _print_turn(result, diagnostic_logs=diagnostic_logs)
                completed += 1
                if result.get("slept") or result.get("activity") == "DORMANT":
                    print("Descansando (DORMANT). Di «oye Jarvis» no está listo aún — Enter para reactivar.")
                    # Stay in loop so Enter re-wakes without restarting the process.
                    continue
    except (KeyboardInterrupt, asyncio.CancelledError):
        print("\nInterrumpido.")
    finally:
        if conv is not None:
            try:
                await conv.enter_dormant()
            except Exception:
                pass
            conv.stop()
        print("Cerrado.")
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
    if intent_result and intent_result.get("route") in {
        "fast_path",
        "sleep",
        "stop",
        "desktop_plan",
        "learned_skill",
    }:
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
    parser.add_argument("--auto-wake", action="store_true", default=True, help="Wake without Enter (default).")
    parser.add_argument(
        "--no-auto-wake",
        action="store_true",
        help="Require Enter before the first wake.",
    )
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
    auto_wake = bool(args.auto_wake) and not bool(args.no_auto_wake)
    try:
        code = asyncio.run(
            _run(
                turns=args.turns,
                auto_wake=auto_wake,
                text_turns=args.text or None,
                diagnostic_logs=args.diagnostic_logs,
            )
        )
    except KeyboardInterrupt:
        print("\nInterrumpido.")
        code = 0
    raise SystemExit(code)


if __name__ == "__main__":
    main()
