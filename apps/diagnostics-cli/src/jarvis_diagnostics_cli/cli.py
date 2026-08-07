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
            raise SystemExit("Missing session. Run: jarvis-diag session new")
        return {
            "X-Jarvis-Session": self.session_id,
            "X-Jarvis-Token": self.token,
        }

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
        r = httpx.get(
            f"{self.base}/v1/sessions/{self.session_id}/state",
            headers=self._headers(),
            timeout=10.0,
        )
        r.raise_for_status()
        return r.json()

    def request_send(self, tool_id: str, risk: str, args_json: str) -> Any:
        body = {
            "tool_id": tool_id,
            "expected_risk": risk,
            "arguments": json.loads(args_json) if args_json else {},
        }
        r = httpx.post(
            f"{self.base}/v1/requests",
            headers=self._headers(),
            json=body,
            timeout=60.0,
        )
        r.raise_for_status()
        return r.json()

    def confirm(self, action_id: str, confirmation_id: str, challenge: str, tool_id: str, risk: str, args_json: str) -> Any:
        body = {
            "confirmation_id": confirmation_id,
            "challenge": challenge,
            "tool_id": tool_id,
            "expected_risk": risk,
            "arguments": json.loads(args_json) if args_json else {},
        }
        r = httpx.post(
            f"{self.base}/v1/actions/{action_id}/confirm",
            headers=self._headers(),
            json=body,
            timeout=60.0,
        )
        r.raise_for_status()
        return r.json()

    def cancel(self, action_id: str) -> Any:
        r = httpx.post(
            f"{self.base}/v1/actions/{action_id}/cancel",
            headers=self._headers(),
            timeout=10.0,
        )
        r.raise_for_status()
        return r.json()

    def audit(self, limit: int = 20) -> Any:
        r = httpx.get(
            f"{self.base}/v1/audit/recent",
            headers=self._headers(),
            params={"limit": limit},
            timeout=10.0,
        )
        r.raise_for_status()
        return r.json()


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
    except httpx.HTTPError as exc:
        print(json.dumps({"error": "http_error", "message": str(exc)}), file=sys.stderr)
        raise SystemExit(1) from exc


if __name__ == "__main__":
    main()
