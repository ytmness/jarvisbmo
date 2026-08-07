from __future__ import annotations

import asyncio
from typing import Any

from fastapi import Depends, FastAPI, Header, HTTPException, WebSocket, WebSocketDisconnect
from pydantic import BaseModel, Field

from jarvis_contracts.enums import RiskLevel
from jarvis_contracts.models import EventEnvelope
from jarvis_core.app import AppContext


class CreateSessionResponse(BaseModel):
    session_id: str
    token: str
    state: str


class ToolInvokeRequest(BaseModel):
    tool_id: str
    arguments: dict[str, Any] = Field(default_factory=dict)
    expected_risk: RiskLevel
    action_id: str | None = None
    confirmation_id: str | None = None
    user_challenge: str | None = None
    deadline_ms: int = 30_000
    dry_run: bool = False
    idempotency_key: str | None = None


class ConfirmRequest(BaseModel):
    challenge: str
    arguments: dict[str, Any] = Field(default_factory=dict)
    tool_id: str
    expected_risk: RiskLevel
    confirmation_id: str


def create_app(ctx: AppContext | None = None) -> FastAPI:
    ctx = ctx or AppContext.create()
    app = FastAPI(title="Jarvis Core", version="0.1.0")
    app.state.ctx = ctx

    def require_session(
        x_jarvis_session: str = Header(...),
        x_jarvis_token: str = Header(...),
    ) -> str:
        if not ctx.verify_token(x_jarvis_session, x_jarvis_token):
            raise HTTPException(status_code=401, detail="invalid session token")
        if x_jarvis_session not in ctx.sessions:
            # Reconstruct in-memory session for process restart scenarios is out of scope;
            # Phase 1 requires live process session.
            raise HTTPException(status_code=401, detail="session not active in process")
        return x_jarvis_session

    @app.get("/v1/health")
    async def health() -> dict[str, Any]:
        return {
            "status": "ok",
            "bind": "127.0.0.1",
            "components": {
                "api": "up",
                "sqlite": "up",
                "broker": "up",
                "policy": "up",
            },
        }

    @app.post("/v1/sessions", response_model=CreateSessionResponse)
    async def create_session() -> CreateSessionResponse:
        runtime = ctx.create_session()
        return CreateSessionResponse(
            session_id=runtime.session_id,
            token=runtime.token,
            state=runtime.state_machine.state.value,
        )

    @app.get("/v1/sessions/{session_id}/state")
    async def get_state(session_id: str, _: str = Depends(require_session)) -> dict[str, Any]:
        runtime = ctx.get_session(session_id)
        if runtime is None:
            raise HTTPException(status_code=404, detail="session not found")
        return {"session_id": session_id, "state": runtime.state_machine.state.value}

    @app.post("/v1/requests")
    async def submit_request(
        body: ToolInvokeRequest,
        session_id: str = Depends(require_session),
    ) -> dict[str, Any]:
        result = await ctx.submit_tool(
            session_id,
            tool_id=body.tool_id,
            arguments=body.arguments,
            expected_risk=body.expected_risk,
            confirmation_id=body.confirmation_id,
            user_challenge=body.user_challenge,
            action_id=body.action_id,
            deadline_ms=body.deadline_ms,
            dry_run=body.dry_run,
            idempotency_key=body.idempotency_key,
        )
        return result.model_dump(mode="json")

    @app.post("/v1/actions/{action_id}/cancel")
    async def cancel_action(action_id: str, session_id: str = Depends(require_session)) -> dict[str, Any]:
        runtime = ctx.get_session(session_id)
        assert runtime is not None
        state = await runtime.state_machine.cancel(correlation_id=action_id)
        await ctx.bus.publish(
            EventEnvelope(
                event_type="action.cancelled",
                session_id=session_id,
                correlation_id=action_id,
                source="api",
                payload={"action_id": action_id, "state": state.value},
            )
        )
        ctx.db.update_session_state(session_id, state.value)
        return {"action_id": action_id, "state": state.value}

    @app.post("/v1/actions/{action_id}/confirm")
    async def confirm_action(
        action_id: str,
        body: ConfirmRequest,
        session_id: str = Depends(require_session),
    ) -> dict[str, Any]:
        result = await ctx.submit_tool(
            session_id,
            tool_id=body.tool_id,
            arguments=body.arguments,
            expected_risk=body.expected_risk,
            confirmation_id=body.confirmation_id,
            user_challenge=body.challenge,
            action_id=action_id,
        )
        return result.model_dump(mode="json")

    @app.get("/v1/audit/recent")
    async def recent_audit(
        session_id: str = Depends(require_session),
        limit: int = 50,
    ) -> dict[str, Any]:
        return {"events": ctx.db.recent_audit(session_id=session_id, limit=limit)}

    @app.websocket("/v1/sessions/{session_id}/events")
    async def session_events(websocket: WebSocket, session_id: str) -> None:
        token = websocket.query_params.get("token")
        if not token or not ctx.verify_token(session_id, token):
            await websocket.close(code=4401)
            return
        await websocket.accept()
        queue: asyncio.Queue[EventEnvelope] = asyncio.Queue()

        async def handler(event: EventEnvelope) -> None:
            if event.session_id == session_id:
                await queue.put(event)

        ctx.bus.subscribe(None, handler)
        try:
            while True:
                event = await queue.get()
                await websocket.send_json(event.model_dump(mode="json"))
        except WebSocketDisconnect:
            return

    return app


LOOPBACK_HOSTS = {"127.0.0.1", "localhost", "::1"}


def assert_loopback_host(host: str) -> None:
    if host not in LOOPBACK_HOSTS:
        raise RuntimeError(f"Refusing to bind non-loopback host: {host}")
