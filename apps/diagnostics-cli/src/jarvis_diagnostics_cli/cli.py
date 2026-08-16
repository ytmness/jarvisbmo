from __future__ import annotations

import argparse
import json
import os
import sys
from typing import Any

import httpx

DEFAULT_BASE = os.environ.get("JARVIS_BASE_URL", "http://127.0.0.1:8741")


class DiagClient:
    def __init__(self, base: str) -> None:
        self.base = base.rstrip("/")
        self.session_id = os.environ.get("JARVIS_SESSION_ID")
        self.token = os.environ.get("JARVIS_SESSION_TOKEN")

    def _headers(self) -> dict[str, str]:
        if not self.session_id or not self.token:
            raise SystemExit("Missing session. Run: jarvis-diag session-new")
        return {
            "X-Jarvis-Session": self.session_id,
            "X-Jarvis-Token": self.token,
        }

    def _get(self, path: str, **kwargs: Any) -> Any:
        r = httpx.get(f"{self.base}{path}", headers=self._headers(), timeout=60.0, **kwargs)
        r.raise_for_status()
        return r.json()

    def _post(self, path: str, body: dict | None = None, timeout: float = 120.0) -> Any:
        r = httpx.post(f"{self.base}{path}", headers=self._headers(), json=body or {}, timeout=timeout)
        r.raise_for_status()
        return r.json()

    def health(self) -> Any:
        return httpx.get(f"{self.base}/v1/health", timeout=10.0).json()

    def session_new(self) -> Any:
        data = httpx.post(f"{self.base}/v1/sessions", timeout=10.0).json()
        self.session_id = data["session_id"]
        self.token = data["token"]
        print(json.dumps({"session_id": self.session_id, "token": "[REDACTED]", "state": data["state"]}))
        print(
            f"export JARVIS_SESSION_ID={self.session_id}\nexport JARVIS_SESSION_TOKEN={self.token}",
            file=sys.stderr,
        )
        return data

    def state(self) -> Any:
        return self._get(f"/v1/sessions/{self.session_id}/state")

    def request_send(self, tool_id: str, risk: str, args_json: str) -> Any:
        body = {
            "tool_id": tool_id,
            "expected_risk": risk,
            "arguments": json.loads(args_json) if args_json else {},
        }
        return self._post("/v1/requests", body, timeout=60.0)

    def confirm(
        self, action_id: str, confirmation_id: str, challenge: str, tool_id: str, risk: str, args_json: str
    ) -> Any:
        body = {
            "confirmation_id": confirmation_id,
            "challenge": challenge,
            "tool_id": tool_id,
            "expected_risk": risk,
            "arguments": json.loads(args_json) if args_json else {},
        }
        return self._post(f"/v1/actions/{action_id}/confirm", body, timeout=60.0)

    def cancel(self, action_id: str) -> Any:
        return self._post(f"/v1/actions/{action_id}/cancel")

    def audit(self, limit: int = 20) -> Any:
        return self._get("/v1/audit/recent", params={"limit": limit})


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="jarvis-diag", description="Jarvis diagnostics CLI")
    parser.add_argument("--base", default=DEFAULT_BASE)
    sub = parser.add_subparsers(dest="cmd", required=True)

    sub.add_parser("health")
    sub.add_parser("session-new")
    sub.add_parser("state")

    p_req = sub.add_parser("request")
    p_req.add_argument("tool_id")
    p_req.add_argument("--risk", default="L0")
    p_req.add_argument("--args", default="{}")

    p_confirm = sub.add_parser("confirm")
    p_confirm.add_argument("action_id")
    p_confirm.add_argument("confirmation_id")
    p_confirm.add_argument("challenge")
    p_confirm.add_argument("--tool-id", required=True)
    p_confirm.add_argument("--risk", default="L2")
    p_confirm.add_argument("--args", default="{}")

    p_cancel = sub.add_parser("cancel")
    p_cancel.add_argument("action_id")

    p_audit = sub.add_parser("audit")
    p_audit.add_argument("--limit", type=int, default=20)

    # Audio
    sub.add_parser("audio-devices")
    p_sel = sub.add_parser("audio-select")
    p_sel.add_argument("--signature", default=None)
    sub.add_parser("audio-config")
    sub.add_parser("audio-ptt")
    sub.add_parser("audio-cancel")
    sub.add_parser("audio-voices")
    p_speak = sub.add_parser("audio-speak")
    p_speak.add_argument("text")
    p_speak.add_argument("--voice-id", default=None)
    sub.add_parser("audio-stop")
    sub.add_parser("models-list")
    p_mi = sub.add_parser("models-install")
    p_mi.add_argument("name")
    p_mv = sub.add_parser("models-verify")
    p_mv.add_argument("name")
    p_demo = sub.add_parser("voice-demo")
    p_demo.add_argument("--text", default="Hola, soy Jarvis. Sistemas locales listos.")

    # Cursor / AI
    sub.add_parser("cursor-status")
    sub.add_parser("cursor-auth-check")
    sub.add_parser("cursor-models")
    sub.add_parser("cursor-models-refresh")
    sub.add_parser("cursor-profiles")
    p_ask = sub.add_parser("cursor-ask")
    p_ask.add_argument("prompt")
    p_ask.add_argument("--profile", default="general-assistant")
    p_ccancel = sub.add_parser("cursor-cancel")
    p_ccancel.add_argument("execution_id")
    sub.add_parser("cursor-usage")

    # Windows Phase 4
    sub.add_parser("windows-status")
    sub.add_parser("apps")
    sub.add_parser("windows")
    sub.add_parser("active-window")
    p_open = sub.add_parser("app-open")
    p_open.add_argument("executable_id")
    p_focus = sub.add_parser("window-focus")
    p_focus.add_argument("window_id")
    p_close = sub.add_parser("app-close")
    p_close.add_argument("window_id")
    p_insp = sub.add_parser("uia-inspect")
    p_insp.add_argument("window_id")
    p_find = sub.add_parser("uia-find")
    p_find.add_argument("window_id")
    p_find.add_argument("--auto-id", required=True)
    p_find.add_argument("--control-type", default="Button")
    sub.add_parser("volume")
    p_vs = sub.add_parser("volume-set")
    p_vs.add_argument("level", type=int)

    # Memory Phase 5
    sub.add_parser("memory-status")
    sub.add_parser("memory-init")
    p_ms = sub.add_parser("memory-search")
    p_ms.add_argument("query")
    p_mr = sub.add_parser("memory-read")
    p_mr.add_argument("note_id")
    p_mo = sub.add_parser("memory-open")
    p_mo.add_argument("note_id")
    p_mp = sub.add_parser("memory-propose")
    p_mp.add_argument("summary")
    p_mp.add_argument("--title", default="")
    p_mp.add_argument("--type", default="decision")
    p_mc = sub.add_parser("memory-confirm")
    p_mc.add_argument("proposal_id")
    p_mrej = sub.add_parser("memory-reject")
    p_mrej.add_argument("proposal_id")
    p_mu = sub.add_parser("memory-undo")
    p_mu.add_argument("action_id")
    sub.add_parser("memory-index-status")
    sub.add_parser("memory-index-rebuild")
    sub.add_parser("obsidian-status")

    sub.add_parser("graph-status")
    sub.add_parser("graph-projects")
    sub.add_parser("graph-runtime-status")
    p_gb = sub.add_parser("graph-build")
    p_gb.add_argument("project_id")
    p_gu = sub.add_parser("graph-update")
    p_gu.add_argument("project_id")
    p_gv = sub.add_parser("graph-verify")
    p_gv.add_argument("project_id")
    p_gq = sub.add_parser("graph-query")
    p_gq.add_argument("project_id")
    p_gq.add_argument("query")
    p_ge = sub.add_parser("graph-explain")
    p_ge.add_argument("project_id")
    p_ge.add_argument("node")
    p_gp = sub.add_parser("graph-path")
    p_gp.add_argument("project_id")
    p_gp.add_argument("source")
    p_gp.add_argument("target")

    sub.add_parser("dev-status")
    sub.add_parser("dev-projects")
    p_dplan = sub.add_parser("dev-plan")
    p_dplan.add_argument("project_id")
    p_dplan.add_argument("request")
    p_dplan.add_argument("--planner-model", default=None)
    p_dapr = sub.add_parser("dev-approve")
    p_dapr.add_argument("session_id")
    p_dapr.add_argument("change_plan_id")
    p_dapr.add_argument("plan_hash")
    p_dapr.add_argument("--confirmation-id", default=None)
    p_dapr.add_argument("--challenge", default=None)
    p_dapr.add_argument("--action-id", default=None)
    p_ds = sub.add_parser("dev-session")
    p_ds.add_argument("session_id")
    p_dd = sub.add_parser("dev-diff")
    p_dd.add_argument("session_id")
    p_dt = sub.add_parser("dev-test")
    p_dt.add_argument("session_id")
    p_dr = sub.add_parser("dev-review")
    p_dr.add_argument("session_id")
    p_dr.add_argument("--run", action="store_true", help="POST review instead of GET")
    p_dc = sub.add_parser("dev-cancel")
    p_dc.add_argument("session_id")
    p_dcl = sub.add_parser("dev-cleanup")
    p_dcl.add_argument("session_id")
    p_dcl.add_argument("--force", action="store_true")

    sub.add_parser("browser-status")
    sub.add_parser("browser-runtime-status")
    p_bo = sub.add_parser("browser-open")
    p_bo.add_argument("url")
    p_bo.add_argument("--session-id", default=None)
    p_bs = sub.add_parser("browser-search")
    p_bs.add_argument("query")
    p_bs.add_argument("--session-id", default=None)
    p_bs.add_argument("--freshness", action="store_true")
    p_bs.add_argument("--max-results", type=int, default=8)
    p_br = sub.add_parser("browser-read")
    p_br.add_argument("session_id")
    p_br.add_argument("--page-id", default=None)
    p_br.add_argument("--max-chars", type=int, default=8000)
    p_bf = sub.add_parser("browser-find")
    p_bf.add_argument("session_id")
    p_bf.add_argument("query")
    p_bf.add_argument("--max-matches", type=int, default=20)
    p_bl = sub.add_parser("browser-links")
    p_bl.add_argument("session_id")
    p_bc = sub.add_parser("browser-close")
    p_bc.add_argument("session_id")

    sub.add_parser("vision-status")
    sub.add_parser("vision-capture-active")
    p_via = sub.add_parser("vision-inspect-active")
    p_via.add_argument("purpose")
    p_via.add_argument("--release-to-ai", action="store_true")
    p_viw = sub.add_parser("vision-inspect-window")
    p_viw.add_argument("window_id")
    p_viw.add_argument("purpose")
    p_viw.add_argument("--release-to-ai", action="store_true")
    sub.add_parser("vision-models")
    sub.add_parser("vision-save-test-capture")
    sub.add_parser("voice-trace")
    sub.add_parser("capability-matrix")
    sub.add_parser("conversation-status")
    sub.add_parser("conversation-metrics")
    sub.add_parser("routing-last")
    sub.add_parser("context-last")
    sub.add_parser("persona")
    sub.add_parser("runtime-status")
    sub.add_parser("conversation-wake")
    sub.add_parser("conversation-turn")
    p_ctext = sub.add_parser("conversation-text")
    p_ctext.add_argument("text")
    p_laf = sub.add_parser("live-audio-fixture")
    p_laf.add_argument("wav")
    sub.add_parser("conversation-live-start")
    sub.add_parser("conversation-live-stop")
    sub.add_parser("conversation-live-status")
    sub.add_parser("conversation-sleep")
    sub.add_parser("skills")
    p_ss = sub.add_parser("skill-show")
    p_ss.add_argument("skill_id")
    p_sdr = sub.add_parser("skill-dry-run")
    p_sdr.add_argument("skill_id")
    p_se = sub.add_parser("skill-execute")
    p_se.add_argument("skill_id")
    sub.add_parser("learning-status")
    sub.add_parser("vocabulary")
    p_uir = sub.add_parser("ui-resolve")
    p_uir.add_argument("window_id")
    p_uir.add_argument("--automation-id", default=None)
    p_uir.add_argument("--control-type", default=None)
    p_uir.add_argument("--name", default=None)
    p_uig = sub.add_parser("ui-ground")
    p_uig.add_argument("--referenced-name", required=True)
    p_uig.add_argument("--window-id", default=None)
    p_dp = sub.add_parser("desktop-plan")
    p_dp.add_argument("text")
    p_dp.add_argument("--execute", action="store_true")
    sub.add_parser("desktop-capabilities")

    args = parser.parse_args(argv)
    client = DiagClient(args.base)

    try:
        if args.cmd == "health":
            print(json.dumps(client.health(), indent=2))
        elif args.cmd == "session-new":
            client.session_new()
        elif args.cmd == "state":
            print(json.dumps(client.state(), indent=2))
        elif args.cmd == "request":
            print(json.dumps(client.request_send(args.tool_id, args.risk, args.args), indent=2))
        elif args.cmd == "confirm":
            print(
                json.dumps(
                    client.confirm(
                        args.action_id,
                        args.confirmation_id,
                        args.challenge,
                        args.tool_id,
                        args.risk,
                        args.args,
                    ),
                    indent=2,
                )
            )
        elif args.cmd == "cancel":
            print(json.dumps(client.cancel(args.action_id), indent=2))
        elif args.cmd == "audit":
            print(json.dumps(client.audit(args.limit), indent=2))
        elif args.cmd == "audio-devices":
            print(json.dumps(client._get("/v1/audio/devices"), indent=2))
        elif args.cmd == "audio-select":
            print(json.dumps(client._post("/v1/audio/devices/select", {"signature": args.signature}), indent=2))
        elif args.cmd == "audio-config":
            print(json.dumps(client._get("/v1/audio/config"), indent=2))
        elif args.cmd == "audio-ptt":
            print(json.dumps(client._post("/v1/audio/capture/start", timeout=180.0), indent=2))
        elif args.cmd == "audio-cancel":
            print(json.dumps(client._post("/v1/audio/capture/cancel"), indent=2))
        elif args.cmd == "audio-voices":
            print(json.dumps(client._get("/v1/audio/voices"), indent=2))
        elif args.cmd == "audio-speak":
            print(
                json.dumps(
                    client._post("/v1/audio/speak", {"text": args.text, "voice_id": args.voice_id}),
                    indent=2,
                )
            )
        elif args.cmd == "audio-stop":
            print(json.dumps(client._post("/v1/audio/speak/stop"), indent=2))
        elif args.cmd == "models-list":
            print(json.dumps(client._get("/v1/audio/models"), indent=2))
        elif args.cmd == "models-install":
            print(json.dumps(client._post("/v1/audio/models/install", {"name": args.name}, timeout=600.0), indent=2))
        elif args.cmd == "models-verify":
            print(json.dumps(client._post("/v1/audio/models/verify", {"name": args.name}), indent=2))
        elif args.cmd == "voice-demo":
            print(
                json.dumps(
                    client._post("/v1/audio/speak", {"text": args.text}),
                    indent=2,
                )
            )
        elif args.cmd == "voice-trace":
            print(json.dumps(client._get("/v1/voice/trace"), indent=2))
        elif args.cmd == "capability-matrix":
            print(json.dumps(client._get("/v1/capabilities"), indent=2))
        elif args.cmd == "conversation-status":
            print(json.dumps(client._get("/v1/conversation/status"), indent=2))
        elif args.cmd == "conversation-metrics":
            print(json.dumps(client._get("/v1/conversation/metrics"), indent=2))
        elif args.cmd == "routing-last":
            print(json.dumps(client._get("/v1/conversation/routing-last"), indent=2))
        elif args.cmd == "context-last":
            print(json.dumps(client._get("/v1/conversation/context-last"), indent=2))
        elif args.cmd == "persona":
            print(json.dumps(client._get("/v1/conversation/persona"), indent=2))
        elif args.cmd == "runtime-status":
            print(json.dumps(httpx.get(f"{client.base}/v1/runtime/status", timeout=10.0).json(), indent=2))
        elif args.cmd == "conversation-wake":
            print(json.dumps(client._post("/v1/conversation/wake", timeout=120.0), indent=2))
        elif args.cmd == "conversation-turn":
            print(json.dumps(client._post("/v1/conversation/turn", timeout=300.0), indent=2))
        elif args.cmd == "conversation-text":
            print(
                json.dumps(
                    client._post("/v1/conversation/text", {"text": args.text}, timeout=300.0),
                    indent=2,
                )
            )
        elif args.cmd == "conversation-live-start":
            print(json.dumps(client._post("/v1/conversation/live/start", timeout=60.0), indent=2))
        elif args.cmd == "conversation-live-stop":
            print(json.dumps(client._post("/v1/conversation/live/stop", timeout=60.0), indent=2))
        elif args.cmd == "conversation-live-status":
            print(json.dumps(client._get("/v1/conversation/live/status"), indent=2))
        elif args.cmd == "live-audio-fixture":
            import base64
            import wave

            started = client._post("/v1/diagnostics/live-audio/start", timeout=60.0)
            print(json.dumps({"start": started}, indent=2, ensure_ascii=False))
            with wave.open(args.wav, "rb") as wf:
                rate = wf.getframerate()
                nch = wf.getnchannels()
                sampwidth = wf.getsampwidth()
                frames = wf.readframes(wf.getnframes())
            if nch != 1 or sampwidth != 2:
                print(json.dumps({"warning": "expected mono pcm_s16le; sending raw frames anyway"}))
            frame_bytes = max(2, int(rate * 2 * 0.032))  # ~32ms
            last = started
            for i in range(0, len(frames), frame_bytes):
                chunk = frames[i : i + frame_bytes]
                last = client._post(
                    "/v1/diagnostics/live-audio/chunk",
                    {"pcm_b64": base64.b64encode(chunk).decode("ascii"), "sample_rate_hz": rate},
                    timeout=60.0,
                )
            closed = client._post("/v1/diagnostics/live-audio/close", timeout=60.0)
            print(json.dumps({"last_chunk": last, "close": closed}, indent=2, ensure_ascii=False, default=str))
        elif args.cmd == "conversation-sleep":
            print(json.dumps(client._post("/v1/conversation/sleep"), indent=2))
        elif args.cmd == "skills":
            print(json.dumps(client._get("/v1/skills"), indent=2))
        elif args.cmd == "skill-show":
            print(json.dumps(client._get(f"/v1/skills/{args.skill_id}"), indent=2))
        elif args.cmd == "skill-dry-run":
            print(json.dumps(client._post(f"/v1/skills/{args.skill_id}/preview"), indent=2))
        elif args.cmd == "skill-execute":
            print(json.dumps(client._post(f"/v1/skills/{args.skill_id}/execute", timeout=120.0), indent=2))
        elif args.cmd == "learning-status":
            print(json.dumps(client._get("/v1/learning/status"), indent=2))
        elif args.cmd == "vocabulary":
            print(json.dumps(client._get("/v1/learning/vocabulary"), indent=2))
        elif args.cmd == "ui-resolve":
            selector = {
                k: v
                for k, v in {
                    "automation_id": args.automation_id,
                    "control_type": args.control_type,
                    "name": args.name,
                }.items()
                if v
            }
            print(
                json.dumps(
                    client.request_send(
                        "ui.find",
                        "L0",
                        json.dumps({"window_id": args.window_id, "selector": selector}),
                    ),
                    indent=2,
                )
            )
        elif args.cmd == "ui-ground":
            body = {"referenced_name": args.referenced_name}
            if args.window_id:
                body["window_id"] = args.window_id
            print(json.dumps(client._post("/v1/windows/ground", body), indent=2))
        elif args.cmd == "desktop-plan":
            planned = client._post("/v1/windows/actions/plan", {"text": args.text})
            print(json.dumps(planned, indent=2))
            if args.execute and planned.get("plan", {}).get("plan_id"):
                print(
                    json.dumps(
                        client._post(
                            f"/v1/windows/actions/{planned['plan']['plan_id']}/execute",
                            timeout=180.0,
                        ),
                        indent=2,
                    )
                )
        elif args.cmd == "desktop-capabilities":
            print(json.dumps(client._get("/v1/windows/desktop-capabilities"), indent=2))
        elif args.cmd == "cursor-status":
            print(json.dumps(client._get("/v1/ai/status"), indent=2))

        elif args.cmd == "cursor-auth-check":
            st = client._get("/v1/ai/status")
            print(json.dumps({"auth": st.get("auth"), "available": st.get("available"), "mode": st.get("mode")}, indent=2))
        elif args.cmd == "cursor-models":
            print(json.dumps(client._get("/v1/ai/models"), indent=2))
        elif args.cmd == "cursor-models-refresh":
            print(json.dumps(client._get("/v1/ai/models", params={"refresh": "true"}), indent=2))
        elif args.cmd == "cursor-profiles":
            print(json.dumps(client._get("/v1/ai/profiles"), indent=2))
        elif args.cmd == "cursor-ask":
            print(
                json.dumps(
                    client._post(
                        "/v1/ai/requests",
                        {"prompt": args.prompt, "profile_id": args.profile},
                        timeout=300.0,
                    ),
                    indent=2,
                )
            )
        elif args.cmd == "cursor-cancel":
            print(json.dumps(client._post(f"/v1/ai/executions/{args.execution_id}/cancel"), indent=2))
        elif args.cmd == "cursor-usage":
            print(json.dumps(client._get("/v1/ai/usage"), indent=2))
        elif args.cmd == "windows-status":
            print(json.dumps(client._get("/v1/windows/status"), indent=2))
        elif args.cmd == "apps":
            print(json.dumps(client._get("/v1/windows/apps"), indent=2))
        elif args.cmd == "windows":
            print(json.dumps(client._get("/v1/windows/windows"), indent=2))
        elif args.cmd == "active-window":
            print(json.dumps(client._get("/v1/windows/active"), indent=2))
        elif args.cmd == "app-open":
            print(
                json.dumps(
                    client._post("/v1/windows/apps/open", {"executable_id": args.executable_id}),
                    indent=2,
                )
            )
        elif args.cmd == "window-focus":
            print(
                json.dumps(
                    client._post(f"/v1/windows/windows/{args.window_id}/focus", {}),
                    indent=2,
                )
            )
        elif args.cmd == "app-close":
            print(
                json.dumps(
                    client._post(
                        "/v1/windows/apps/close-safe",
                        {"kind": "window_id", "window_id": args.window_id},
                    ),
                    indent=2,
                )
            )
        elif args.cmd == "uia-inspect":
            print(json.dumps(client._get(f"/v1/windows/windows/{args.window_id}/uia"), indent=2))
        elif args.cmd == "uia-find":
            print(
                json.dumps(
                    client.request_send(
                        "ui.find",
                        "L0",
                        json.dumps(
                            {
                                "window_id": args.window_id,
                                "selector": {
                                    "automation_id": args.auto_id,
                                    "control_type": args.control_type,
                                },
                            }
                        ),
                    ),
                    indent=2,
                )
            )
        elif args.cmd == "volume":
            print(json.dumps(client._get("/v1/windows/volume"), indent=2))
        elif args.cmd == "volume-set":
            print(json.dumps(client._post("/v1/windows/volume", {"level": args.level}), indent=2))
        elif args.cmd == "memory-status":
            print(json.dumps(client._get("/v1/memory/status"), indent=2))
        elif args.cmd == "memory-init":
            print(json.dumps(client._post("/v1/memory/init", {}), indent=2))
        elif args.cmd == "memory-search":
            print(json.dumps(client._post("/v1/memory/search", {"query": args.query}), indent=2))
        elif args.cmd == "memory-read":
            print(json.dumps(client._get(f"/v1/memory/notes/{args.note_id}"), indent=2))
        elif args.cmd == "memory-open":
            print(json.dumps(client._post(f"/v1/memory/notes/{args.note_id}/open", {}), indent=2))
        elif args.cmd == "memory-propose":
            print(
                json.dumps(
                    client._post(
                        "/v1/memory/proposals",
                        {
                            "operation": "create_note",
                            "summary_seed": args.summary,
                            "title": args.title or args.summary[:80],
                            "note_type": args.type,
                        },
                    ),
                    indent=2,
                )
            )
        elif args.cmd == "memory-confirm":
            print(json.dumps(client._post(f"/v1/memory/proposals/{args.proposal_id}/confirm", {}), indent=2))
        elif args.cmd == "memory-reject":
            print(json.dumps(client._post(f"/v1/memory/proposals/{args.proposal_id}/reject", {}), indent=2))
        elif args.cmd == "memory-undo":
            print(json.dumps(client._post(f"/v1/memory/actions/{args.action_id}/undo", {}), indent=2))
        elif args.cmd == "memory-index-status":
            print(json.dumps(client._get("/v1/memory/index/status"), indent=2))
        elif args.cmd == "memory-index-rebuild":
            print(json.dumps(client._post("/v1/memory/index/rebuild", {}), indent=2))
        elif args.cmd == "obsidian-status":
            print(json.dumps(client._get("/v1/obsidian/status"), indent=2))
        elif args.cmd == "graph-status":
            print(json.dumps(client._get("/v1/graph/status"), indent=2))
        elif args.cmd == "graph-projects":
            print(json.dumps(client._get("/v1/graph/projects"), indent=2))
        elif args.cmd == "graph-runtime-status":
            print(json.dumps(client._get("/v1/graph/runtime"), indent=2))
        elif args.cmd == "graph-build":
            print(
                json.dumps(
                    client._post(f"/v1/graph/projects/{args.project_id}/build", {}, timeout=900.0),
                    indent=2,
                )
            )
        elif args.cmd == "graph-update":
            print(
                json.dumps(
                    client._post(
                        f"/v1/graph/projects/{args.project_id}/build",
                        {},
                        timeout=900.0,
                    ),
                    indent=2,
                )
            )
        elif args.cmd == "graph-verify":
            print(json.dumps(client._get(f"/v1/graph/projects/{args.project_id}"), indent=2))
        elif args.cmd == "graph-query":
            print(
                json.dumps(
                    client._post(
                        f"/v1/graph/projects/{args.project_id}/query",
                        {"operation": "query", "query": args.query},
                    ),
                    indent=2,
                )
            )
        elif args.cmd == "graph-explain":
            print(
                json.dumps(
                    client._post(
                        f"/v1/graph/projects/{args.project_id}/query",
                        {"operation": "explain", "query": args.node},
                    ),
                    indent=2,
                )
            )
        elif args.cmd == "graph-path":
            print(
                json.dumps(
                    client._post(
                        f"/v1/graph/projects/{args.project_id}/path",
                        {"query": args.source, "target": args.target},
                    ),
                    indent=2,
                )
            )
        elif args.cmd == "dev-status":
            print(json.dumps(client._get("/v1/developer/status"), indent=2))
        elif args.cmd == "dev-projects":
            print(json.dumps(client._get("/v1/developer/projects"), indent=2))
        elif args.cmd == "dev-plan":
            body: dict[str, Any] = {"project_id": args.project_id, "request": args.request}
            if args.planner_model:
                body["planner_model"] = args.planner_model
            print(json.dumps(client._post("/v1/developer/plan", body), indent=2))
        elif args.cmd == "dev-approve":
            abr: dict[str, Any] = {
                "change_plan_id": args.change_plan_id,
                "plan_hash": args.plan_hash,
            }
            if args.confirmation_id:
                abr["confirmation_id"] = args.confirmation_id
            if args.challenge:
                abr["challenge"] = args.challenge
            if args.action_id:
                abr["action_id"] = args.action_id
            print(
                json.dumps(
                    client._post(f"/v1/developer/sessions/{args.session_id}/approve", abr),
                    indent=2,
                )
            )
        elif args.cmd == "dev-session":
            print(json.dumps(client._get(f"/v1/developer/sessions/{args.session_id}"), indent=2))
        elif args.cmd == "dev-diff":
            print(json.dumps(client._get(f"/v1/developer/sessions/{args.session_id}/changes"), indent=2))
        elif args.cmd == "dev-test":
            print(json.dumps(client._get(f"/v1/developer/sessions/{args.session_id}/tests"), indent=2))
        elif args.cmd == "dev-review":
            if args.run:
                print(
                    json.dumps(
                        client._post(f"/v1/developer/sessions/{args.session_id}/review", {}),
                        indent=2,
                    )
                )
            else:
                print(
                    json.dumps(
                        client._get(f"/v1/developer/sessions/{args.session_id}/review"),
                        indent=2,
                    )
                )
        elif args.cmd == "dev-cancel":
            print(
                json.dumps(
                    client._post(f"/v1/developer/sessions/{args.session_id}/cancel", {}),
                    indent=2,
                )
            )
        elif args.cmd == "dev-cleanup":
            print(
                json.dumps(
                    client._post(
                        f"/v1/developer/sessions/{args.session_id}/cleanup",
                        {"force": bool(args.force)},
                    ),
                    indent=2,
                )
            )
        elif args.cmd == "browser-status":
            print(json.dumps(client._get("/v1/browser/status"), indent=2))
        elif args.cmd == "browser-runtime-status":
            print(json.dumps(client._get("/v1/browser/runtime"), indent=2))
        elif args.cmd == "browser-open":
            body: dict[str, Any] = {"url": args.url}
            if args.session_id:
                body["session_id"] = args.session_id
            print(json.dumps(client._post("/v1/browser/open", body), indent=2))
        elif args.cmd == "browser-search":
            body = {
                "query": args.query,
                "freshness": bool(args.freshness),
                "max_results": int(args.max_results),
            }
            if args.session_id:
                body["session_id"] = args.session_id
            print(json.dumps(client._post("/v1/browser/search", body), indent=2))
        elif args.cmd == "browser-read":
            body = {
                "session_id": args.session_id,
                "max_chars": int(args.max_chars),
            }
            if args.page_id:
                body["page_id"] = args.page_id
            print(json.dumps(client._post("/v1/browser/read", body), indent=2))
        elif args.cmd == "browser-find":
            print(
                json.dumps(
                    client._post(
                        "/v1/browser/find",
                        {
                            "session_id": args.session_id,
                            "query": args.query,
                            "max_matches": int(args.max_matches),
                        },
                    ),
                    indent=2,
                )
            )
        elif args.cmd == "browser-links":
            print(
                json.dumps(
                    client._get(f"/v1/browser/sessions/{args.session_id}/links"),
                    indent=2,
                )
            )
        elif args.cmd == "browser-close":
            print(
                json.dumps(
                    client._post(f"/v1/browser/sessions/{args.session_id}/close", {}),
                    indent=2,
                )
            )
        elif args.cmd == "vision-status":
            print(json.dumps(client._get("/v1/vision/status"), indent=2))
        elif args.cmd == "vision-capture-active":
            print(
                json.dumps(
                    client._post(
                        "/v1/vision/inspect",
                        {"purpose": "capture active window", "include_uia": False},
                    ),
                    indent=2,
                )
            )
        elif args.cmd == "vision-inspect-active":
            print(
                json.dumps(
                    client._post(
                        "/v1/vision/inspect",
                        {
                            "purpose": args.purpose,
                            "release_to_ai": bool(args.release_to_ai),
                        },
                    ),
                    indent=2,
                )
            )
        elif args.cmd == "vision-inspect-window":
            print(
                json.dumps(
                    client._post(
                        "/v1/vision/inspect",
                        {
                            "purpose": args.purpose,
                            "window_id": args.window_id,
                            "release_to_ai": bool(args.release_to_ai),
                        },
                    ),
                    indent=2,
                )
            )
        elif args.cmd == "vision-models":
            st = client._get("/v1/vision/status")
            models = st.get("models") or []
            print("Model | Image transport | Vision capability")
            print("--- | --- | ---")
            for row in models:
                print(
                    f"{row.get('model_id', '?')} | {row.get('image_transport', 'ndjson_base64')} | {row.get('vision_capability', 'UNKNOWN')}"
                )
        elif args.cmd == "vision-save-test-capture":
            print(json.dumps(client._post("/v1/vision/dev/save-test-capture", {}), indent=2))
    except httpx.HTTPError as exc:
        print(json.dumps({"error": "http_error", "message": str(exc)}), file=sys.stderr)
        raise SystemExit(1) from exc


if __name__ == "__main__":
    main()
