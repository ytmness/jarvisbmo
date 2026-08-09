from __future__ import annotations

import hashlib
import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from jarvis_contracts.ids import new_id
from jarvis_contracts.models import EventEnvelope, PolicyDecision, ToolRequest, ToolResult

MIGRATIONS_DIR = Path(__file__).parent / "migrations"


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class Database:
    def __init__(self, path: Path) -> None:
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(self.path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA journal_mode=WAL;")
        self._conn.execute("PRAGMA foreign_keys=ON;")
        self._last_audit_hash: str | None = None

    def close(self) -> None:
        self._conn.close()

    def migrate(self) -> list[str]:
        self._conn.execute(
            "CREATE TABLE IF NOT EXISTS schema_migrations (version TEXT PRIMARY KEY, applied_at TEXT NOT NULL)"
        )
        applied = {
            row["version"]
            for row in self._conn.execute("SELECT version FROM schema_migrations").fetchall()
        }
        newly: list[str] = []
        for sql_path in sorted(MIGRATIONS_DIR.glob("*.sql")):
            version = sql_path.name
            if version in applied:
                continue
            script = sql_path.read_text(encoding="utf-8")
            self._conn.executescript(script)
            self._conn.execute(
                "INSERT OR IGNORE INTO schema_migrations(version, applied_at) VALUES (?, ?)",
                (version, utc_now_iso()),
            )
            newly.append(version)
        self._conn.commit()
        return newly

    def create_session(self, session_id: str, token_hash: str, state: str = "IDLE") -> None:
        self._conn.execute(
            "INSERT INTO sessions(session_id, created_at, state, token_hash) VALUES (?, ?, ?, ?)",
            (session_id, utc_now_iso(), state, token_hash),
        )
        self._conn.commit()

    def update_session_state(self, session_id: str, state: str) -> None:
        self._conn.execute(
            "UPDATE sessions SET state = ? WHERE session_id = ?",
            (state, session_id),
        )
        self._conn.commit()

    def get_session(self, session_id: str) -> dict[str, Any] | None:
        row = self._conn.execute(
            "SELECT * FROM sessions WHERE session_id = ?",
            (session_id,),
        ).fetchone()
        return dict(row) if row else None

    def insert_request(self, request: ToolRequest) -> None:
        self._conn.execute(
            """
            INSERT INTO requests(
              request_id, session_id, action_id, tool_id, requester, expected_risk,
              arguments_json, idempotency_key, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                request.request_id,
                request.session_id,
                request.action_id,
                request.tool_id,
                request.requester.value,
                request.expected_risk.value,
                json.dumps(request.arguments, ensure_ascii=False, sort_keys=True),
                request.idempotency_key,
                request.created_at.isoformat(),
            ),
        )
        self._conn.commit()

    def insert_execution(self, result: ToolResult, session_id: str) -> None:
        self._conn.execute(
            """
            INSERT OR REPLACE INTO executions(
              action_id, request_id, session_id, tool_id, status, started_at, finished_at,
              result_json, error_code, error_message
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                result.action_id,
                result.request_id,
                session_id,
                result.tool_id,
                result.status.value,
                result.started_at.isoformat(),
                result.finished_at.isoformat(),
                json.dumps(result.result, ensure_ascii=False) if result.result is not None else None,
                result.error_code,
                result.error_message,
            ),
        )
        self._conn.commit()

    def insert_policy_decision(self, action_id: str, session_id: str, decision: PolicyDecision) -> None:
        self._conn.execute(
            """
            INSERT INTO policy_decisions(
              action_id, session_id, decision, risk_level, rule_id, reason, created_at, payload_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                action_id,
                session_id,
                decision.decision.value,
                decision.risk_level.value,
                decision.rule_id,
                decision.reason,
                utc_now_iso(),
                decision.model_dump_json(),
            ),
        )
        self._conn.commit()

    def insert_confirmation(
        self,
        *,
        confirmation_id: str,
        action_id: str,
        session_id: str,
        tool_id: str,
        argument_hash: str,
        challenge: str,
        expires_at: str,
    ) -> None:
        self._conn.execute(
            """
            INSERT INTO confirmations(
              confirmation_id, action_id, session_id, tool_id, argument_hash, challenge,
              expires_at, used, rejected, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, 0, 0, ?)
            """,
            (
                confirmation_id,
                action_id,
                session_id,
                tool_id,
                argument_hash,
                challenge,
                expires_at,
                utc_now_iso(),
            ),
        )
        self._conn.commit()

    def record_audit_event(self, event: EventEnvelope, payload_redacted: dict[str, Any]) -> str:
        canonical = json.dumps(
            {
                "event_id": event.event_id,
                "event_type": event.event_type,
                "session_id": event.session_id,
                "occurred_at": event.occurred_at.isoformat(),
                "payload": payload_redacted,
                "previous": self._last_audit_hash,
            },
            sort_keys=True,
            ensure_ascii=False,
            separators=(",", ":"),
        )
        event_hash = "sha256:" + hashlib.sha256(canonical.encode("utf-8")).hexdigest()
        self._conn.execute(
            """
            INSERT INTO audit_events(
              event_id, session_id, correlation_id, causation_id, event_type, source,
              occurred_at, payload_redacted_json, previous_event_hash, event_hash
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                event.event_id,
                event.session_id,
                event.correlation_id,
                event.causation_id,
                event.event_type,
                event.source,
                event.occurred_at.isoformat(),
                json.dumps(payload_redacted, ensure_ascii=False),
                self._last_audit_hash,
                event_hash,
            ),
        )
        self._conn.commit()
        self._last_audit_hash = event_hash
        return event_hash

    def recent_audit(self, *, session_id: str | None = None, limit: int = 50) -> list[dict[str, Any]]:
        if session_id:
            rows = self._conn.execute(
                "SELECT * FROM audit_events WHERE session_id = ? ORDER BY occurred_at DESC LIMIT ?",
                (session_id, limit),
            ).fetchall()
        else:
            rows = self._conn.execute(
                "SELECT * FROM audit_events ORDER BY occurred_at DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [dict(r) for r in rows]

    def record_audio_metric(self, session_id: str | None, metric_name: str, metric_value: float) -> None:
        self._conn.execute(
            "INSERT INTO audio_metrics(session_id, metric_name, metric_value, occurred_at) VALUES (?, ?, ?, ?)",
            (session_id, metric_name, float(metric_value), utc_now_iso()),
        )
        self._conn.commit()

    def recent_audio_metrics(self, *, session_id: str | None = None, limit: int = 50) -> list[dict[str, Any]]:
        if session_id:
            rows = self._conn.execute(
                "SELECT * FROM audio_metrics WHERE session_id = ? ORDER BY id DESC LIMIT ?",
                (session_id, limit),
            ).fetchall()
        else:
            rows = self._conn.execute(
                "SELECT * FROM audio_metrics ORDER BY id DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [dict(r) for r in rows]

    def record_conversation_turn(
        self,
        session_id: str,
        *,
        turn_id: str | None = None,
        conversation_state: str | None = None,
        intent: str | None = None,
        route: str | None = None,
        tool_id: str | None = None,
        model_id: str | None = None,
        profile_id: str | None = None,
        reason_code: str | None = None,
        interruption_reason: str | None = None,
        latency_first_audio_ms: float | None = None,
        latency_total_ms: float | None = None,
        capability_ids: list[str] | None = None,
        tool_result_status: str | None = None,
    ) -> None:
        """Metadata only — never raw audio, prompts, responses or screenshots."""
        self._conn.execute(
            """
            INSERT INTO conversation_turns(
                session_id, turn_id, conversation_state, intent, route, tool_id,
                model_id, profile_id, reason_code, interruption_reason,
                latency_speech_end_to_first_audio_ms, latency_total_turn_ms,
                capability_ids_json, tool_result_status, occurred_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                session_id,
                turn_id,
                conversation_state,
                intent,
                route,
                tool_id,
                model_id,
                profile_id,
                reason_code,
                interruption_reason,
                float(latency_first_audio_ms) if latency_first_audio_ms is not None else None,
                float(latency_total_ms) if latency_total_ms is not None else None,
                json.dumps(capability_ids or [], ensure_ascii=False),
                tool_result_status,
                utc_now_iso(),
            ),
        )
        self._conn.commit()

    def recent_conversation_turns(self, *, session_id: str | None = None, limit: int = 50) -> list[dict[str, Any]]:
        if session_id:
            rows = self._conn.execute(
                "SELECT * FROM conversation_turns WHERE session_id = ? ORDER BY id DESC LIMIT ?",
                (session_id, limit),
            ).fetchall()
        else:
            rows = self._conn.execute(
                "SELECT * FROM conversation_turns ORDER BY id DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [dict(r) for r in rows]

    def insert_error(self, code: str, message: str, session_id: str | None = None, details: dict | None = None) -> str:
        error_id = new_id("err")
        self._conn.execute(
            "INSERT INTO errors(error_id, session_id, occurred_at, code, message, details_json) VALUES (?, ?, ?, ?, ?, ?)",
            (
                error_id,
                session_id,
                utc_now_iso(),
                code,
                message,
                json.dumps(details or {}, ensure_ascii=False),
            ),
        )
        self._conn.commit()
        return error_id

    def record_provider_execution(self, row: dict[str, Any]) -> None:
        self._conn.execute(
            """
            INSERT INTO provider_executions(
              execution_id, session_id, profile_id, status, model_requested, model_effective,
              provider_agent_id, provider_run_id, provider_request_id, prompt_chars, response_chars, error_code
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                row["execution_id"],
                row["session_id"],
                row["profile_id"],
                row["status"],
                row.get("model_requested"),
                row.get("model_effective"),
                row.get("provider_agent_id"),
                row.get("provider_run_id"),
                row.get("provider_request_id"),
                int(row.get("prompt_chars") or 0),
                int(row.get("response_chars") or 0),
                row.get("error_code"),
            ),
        )
        self._conn.commit()

    def record_tool_proposal(self, row: dict[str, Any]) -> None:
        self._conn.execute(
            """
            INSERT INTO provider_tool_proposals(
              proposal_id, execution_id, session_id, tool_id, argument_hash, action_id, status
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                row["proposal_id"],
                row["execution_id"],
                row["session_id"],
                row["tool_id"],
                row["argument_hash"],
                row.get("action_id"),
                row["status"],
            ),
        )
        self._conn.commit()

    def record_provider_usage(self, session_id: str, execution_id: str, usage: dict[str, Any]) -> None:
        self._conn.execute(
            """
            INSERT INTO provider_usage(
              session_id, execution_id, input_tokens, output_tokens, cache_read_tokens,
              cache_write_tokens, total_tokens, cost, model_id
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                session_id,
                execution_id,
                int(usage.get("input_tokens") or 0),
                int(usage.get("output_tokens") or 0),
                int(usage.get("cache_read_tokens") or 0),
                int(usage.get("cache_write_tokens") or 0),
                int(usage.get("total_tokens") or 0),
                str(usage.get("cost") or "unknown"),
                usage.get("model_id"),
            ),
        )
        self._conn.commit()

    def provider_usage_summary(self, session_id: str | None = None) -> dict[str, Any]:
        if session_id:
            row = self._conn.execute(
                """
                SELECT COUNT(*) AS runs,
                       COALESCE(SUM(input_tokens),0) AS input_tokens,
                       COALESCE(SUM(output_tokens),0) AS output_tokens,
                       COALESCE(SUM(total_tokens),0) AS total_tokens
                FROM provider_usage WHERE session_id = ?
                """,
                (session_id,),
            ).fetchone()
        else:
            row = self._conn.execute(
                """
                SELECT COUNT(*) AS runs,
                       COALESCE(SUM(input_tokens),0) AS input_tokens,
                       COALESCE(SUM(output_tokens),0) AS output_tokens,
                       COALESCE(SUM(total_tokens),0) AS total_tokens
                FROM provider_usage
                """
            ).fetchone()
        return dict(row) if row else {"runs": 0, "input_tokens": 0, "output_tokens": 0, "total_tokens": 0}

    def record_action_receipt(self, receipt: dict[str, Any]) -> None:
        self._conn.execute(
            """
            INSERT OR REPLACE INTO action_receipts(
              action_id, tool_id, target_type, target_identity, executable_id, window_internal_id,
              requested_at, authorized_at, executed_at, verification_status, duration_ms,
              policy_decision_rule, confirmation_id, result_code, reversible, undo_action_id
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                receipt["action_id"],
                receipt["tool_id"],
                receipt["target_type"],
                receipt["target_identity"],
                receipt.get("executable_id"),
                receipt.get("window_internal_id"),
                receipt.get("requested_at"),
                receipt.get("authorized_at"),
                receipt.get("executed_at"),
                receipt.get("verification_status"),
                int(receipt.get("duration_ms") or 0),
                receipt.get("policy_decision_rule"),
                receipt.get("confirmation_id"),
                receipt.get("result_code") or "ok",
                1 if receipt.get("reversible") else 0,
                receipt.get("undo_action_id"),
            ),
        )
        self._conn.commit()

    def record_developer_session(self, session_dict: dict[str, Any]) -> None:
        """Upsert developer session metadata (no source/diff/prompts/secrets)."""
        source_json = session_dict.get("source_json")
        if source_json is not None and not isinstance(source_json, str):
            source_json = json.dumps(source_json, ensure_ascii=False, sort_keys=True)
        updated_at = session_dict.get("updated_at") or utc_now_iso()
        self._conn.execute(
            """
            INSERT INTO developer_sessions(
              session_id, project_id, status, base_commit, worktree_branch, change_plan_id,
              plan_hash, confirmation_id, candidate_id, diff_hash, changed_file_count,
              source_json, created_at, expires_at, updated_at, last_error
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(session_id) DO UPDATE SET
              project_id=excluded.project_id,
              status=excluded.status,
              base_commit=excluded.base_commit,
              worktree_branch=excluded.worktree_branch,
              change_plan_id=excluded.change_plan_id,
              plan_hash=excluded.plan_hash,
              confirmation_id=excluded.confirmation_id,
              candidate_id=excluded.candidate_id,
              diff_hash=excluded.diff_hash,
              changed_file_count=excluded.changed_file_count,
              source_json=excluded.source_json,
              expires_at=excluded.expires_at,
              updated_at=excluded.updated_at,
              last_error=excluded.last_error
            """,
            (
                session_dict["session_id"],
                session_dict["project_id"],
                session_dict["status"],
                session_dict.get("base_commit"),
                session_dict.get("worktree_branch"),
                session_dict.get("change_plan_id"),
                session_dict.get("plan_hash"),
                session_dict.get("confirmation_id"),
                session_dict.get("candidate_id"),
                session_dict.get("diff_hash"),
                int(session_dict.get("changed_file_count") or 0),
                source_json,
                session_dict.get("created_at") or updated_at,
                session_dict.get("expires_at"),
                updated_at,
                session_dict.get("last_error"),
            ),
        )
        self._conn.commit()

    def record_developer_validation(self, session_id: str, result_dict: dict[str, Any]) -> None:
        self._conn.execute(
            """
            INSERT INTO developer_validation_results(
              session_id, step, passed, command_id, summary, exit_code, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                session_id,
                str(result_dict.get("step") or ""),
                1 if result_dict.get("passed") else 0,
                result_dict.get("command_id"),
                (result_dict.get("summary") or "")[:500],
                result_dict.get("exit_code"),
                result_dict.get("created_at") or utc_now_iso(),
            ),
        )
        self._conn.commit()

    def record_developer_review(self, session_id: str, review_dict: dict[str, Any]) -> None:
        self._conn.execute(
            """
            INSERT INTO developer_reviews(
              session_id, review_id, blocking, summary, finding_count, created_at
            ) VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(session_id) DO UPDATE SET
              review_id=excluded.review_id,
              blocking=excluded.blocking,
              summary=excluded.summary,
              finding_count=excluded.finding_count,
              created_at=excluded.created_at
            """,
            (
                session_id,
                str(review_dict.get("review_id") or ""),
                1 if review_dict.get("blocking") else 0,
                (review_dict.get("summary") or "")[:500],
                int(review_dict.get("finding_count") or 0),
                review_dict.get("created_at") or utc_now_iso(),
            ),
        )
        self._conn.commit()

    def get_developer_session(self, session_id: str) -> dict[str, Any] | None:
        row = self._conn.execute(
            "SELECT * FROM developer_sessions WHERE session_id = ?",
            (session_id,),
        ).fetchone()
        return dict(row) if row else None

    def list_developer_sessions(self, limit: int = 50) -> list[dict[str, Any]]:
        rows = self._conn.execute(
            """
            SELECT * FROM developer_sessions
            ORDER BY updated_at DESC
            LIMIT ?
            """,
            (int(limit),),
        ).fetchall()
        return [dict(r) for r in rows]

    def record_browser_session(self, session_dict: dict[str, Any]) -> None:
        """Upsert browser session metadata (no HTML/cookies/storage_state)."""
        self._conn.execute(
            """
            INSERT INTO browser_sessions(
              session_id, jarvis_session_id, mode, status, page_count, navigation_count,
              bytes_downloaded, created_at, expires_at, closed_at, error_code
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(session_id) DO UPDATE SET
              jarvis_session_id=excluded.jarvis_session_id,
              mode=excluded.mode,
              status=excluded.status,
              page_count=excluded.page_count,
              navigation_count=excluded.navigation_count,
              bytes_downloaded=excluded.bytes_downloaded,
              expires_at=excluded.expires_at,
              closed_at=excluded.closed_at,
              error_code=excluded.error_code
            """,
            (
                session_dict["session_id"],
                session_dict.get("jarvis_session_id"),
                session_dict.get("mode") or "ephemeral",
                session_dict.get("status") or "active",
                int(session_dict.get("page_count") or 0),
                int(session_dict.get("navigation_count") or 0),
                int(session_dict.get("bytes_downloaded") or 0),
                session_dict.get("created_at") or utc_now_iso(),
                session_dict.get("expires_at"),
                session_dict.get("closed_at"),
                session_dict.get("error_code"),
            ),
        )
        self._conn.commit()

    def record_browser_navigation(self, nav_dict: dict[str, Any]) -> None:
        self._conn.execute(
            """
            INSERT INTO browser_navigations(
              session_id, url_hash, origin, domain, status_code, redirect_count,
              duration_ms, denied, error_code, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                nav_dict["session_id"],
                nav_dict.get("url_hash"),
                nav_dict.get("origin"),
                nav_dict.get("domain"),
                nav_dict.get("status_code"),
                int(nav_dict.get("redirect_count") or 0),
                int(nav_dict.get("duration_ms") or 0),
                1 if nav_dict.get("denied") else 0,
                nav_dict.get("error_code"),
                nav_dict.get("created_at") or utc_now_iso(),
            ),
        )
        self._conn.commit()

    def record_browser_context_pack(self, pack_dict: dict[str, Any]) -> None:
        self._conn.execute(
            """
            INSERT INTO browser_context_packs(
              context_pack_id, session_id, request_id, snippet_count, total_chars,
              truncation, redaction_count, created_at, expires_at, retrieved_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(context_pack_id) DO UPDATE SET
              session_id=excluded.session_id,
              request_id=excluded.request_id,
              snippet_count=excluded.snippet_count,
              total_chars=excluded.total_chars,
              truncation=excluded.truncation,
              redaction_count=excluded.redaction_count,
              expires_at=excluded.expires_at,
              retrieved_at=excluded.retrieved_at
            """,
            (
                pack_dict["context_pack_id"],
                pack_dict.get("session_id"),
                pack_dict.get("request_id"),
                int(pack_dict.get("snippet_count") or 0),
                int(pack_dict.get("total_chars") or 0),
                1 if pack_dict.get("truncation") else 0,
                int(pack_dict.get("redaction_count") or 0),
                pack_dict.get("created_at") or utc_now_iso(),
                pack_dict.get("expires_at"),
                pack_dict.get("retrieved_at"),
            ),
        )
        self._conn.commit()

    def record_browser_download(self, download_dict: dict[str, Any]) -> None:
        self._conn.execute(
            """
            INSERT INTO browser_downloads(
              download_id, session_id, url_hash, filename, mime_type, size_bytes,
              sha256, blocked, block_reason, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(download_id) DO UPDATE SET
              session_id=excluded.session_id,
              url_hash=excluded.url_hash,
              filename=excluded.filename,
              mime_type=excluded.mime_type,
              size_bytes=excluded.size_bytes,
              sha256=excluded.sha256,
              blocked=excluded.blocked,
              block_reason=excluded.block_reason
            """,
            (
                download_dict["download_id"],
                download_dict["session_id"],
                download_dict.get("url_hash"),
                download_dict.get("filename"),
                download_dict.get("mime_type"),
                int(download_dict.get("size_bytes") or 0),
                download_dict.get("sha256"),
                1 if download_dict.get("blocked") else 0,
                download_dict.get("block_reason"),
                download_dict.get("created_at") or utc_now_iso(),
            ),
        )
        self._conn.commit()

    def record_vision_capture(self, capture_dict: dict[str, Any]) -> None:
        """Insert capture metadata (no image bytes)."""
        self._conn.execute(
            """
            INSERT INTO vision_captures(
              capture_id, session_id, request_id, window_id, application_id, image_hash,
              width, height, byte_count, backend_id, degraded, latency_ms, status, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(capture_id) DO UPDATE SET
              session_id=excluded.session_id,
              request_id=excluded.request_id,
              window_id=excluded.window_id,
              application_id=excluded.application_id,
              image_hash=excluded.image_hash,
              width=excluded.width,
              height=excluded.height,
              byte_count=excluded.byte_count,
              backend_id=excluded.backend_id,
              degraded=excluded.degraded,
              latency_ms=excluded.latency_ms,
              status=excluded.status
            """,
            (
                capture_dict["capture_id"],
                capture_dict.get("session_id"),
                capture_dict.get("request_id"),
                capture_dict.get("window_id"),
                capture_dict.get("application_id"),
                capture_dict.get("image_hash"),
                int(capture_dict.get("width") or 0),
                int(capture_dict.get("height") or 0),
                int(capture_dict.get("byte_count") or 0),
                capture_dict.get("backend_id"),
                1 if capture_dict.get("degraded") else 0,
                float(capture_dict.get("latency_ms") or 0),
                capture_dict.get("status") or "completed",
                capture_dict.get("created_at") or utc_now_iso(),
            ),
        )
        self._conn.commit()

    def get_vision_capture(self, capture_id: str) -> dict[str, Any] | None:
        row = self._conn.execute(
            "SELECT * FROM vision_captures WHERE capture_id = ?",
            (capture_id,),
        ).fetchone()
        return dict(row) if row else None

    def record_vision_context_pack(self, pack_dict: dict[str, Any]) -> None:
        self._conn.execute(
            """
            INSERT INTO vision_context_packs(
              context_pack_id, capture_id, session_id, request_id, release_to_ai,
              image_hash, redaction_count, created_at, expires_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(context_pack_id) DO UPDATE SET
              capture_id=excluded.capture_id,
              session_id=excluded.session_id,
              request_id=excluded.request_id,
              release_to_ai=excluded.release_to_ai,
              image_hash=excluded.image_hash,
              redaction_count=excluded.redaction_count,
              expires_at=excluded.expires_at
            """,
            (
                pack_dict["context_pack_id"],
                pack_dict.get("capture_id"),
                pack_dict.get("session_id"),
                pack_dict.get("request_id"),
                1 if pack_dict.get("release_to_ai") else 0,
                pack_dict.get("image_hash"),
                int(pack_dict.get("redaction_count") or 0),
                pack_dict.get("created_at") or utc_now_iso(),
                pack_dict.get("expires_at"),
            ),
        )
        self._conn.commit()

    def record_vision_analysis(self, analysis_dict: dict[str, Any]) -> None:
        self._conn.execute(
            """
            INSERT INTO vision_analyses(
              observation_id, context_pack_id, capture_id, session_id, model_id, status, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(observation_id) DO UPDATE SET
              context_pack_id=excluded.context_pack_id,
              capture_id=excluded.capture_id,
              session_id=excluded.session_id,
              model_id=excluded.model_id,
              status=excluded.status
            """,
            (
                analysis_dict["observation_id"],
                analysis_dict.get("context_pack_id"),
                analysis_dict.get("capture_id"),
                analysis_dict.get("session_id"),
                analysis_dict.get("model_id"),
                analysis_dict.get("status") or "completed",
                analysis_dict.get("created_at") or utc_now_iso(),
            ),
        )
        self._conn.commit()

    def record_vision_capability(self, capability_dict: dict[str, Any]) -> None:
        self._conn.execute(
            """
            INSERT INTO vision_capabilities(
              model_id, provider, status, sdk_version, probe_version, verified_at, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                capability_dict["model_id"],
                capability_dict.get("provider") or "cursor",
                capability_dict.get("status") or "UNKNOWN",
                capability_dict.get("sdk_version"),
                capability_dict.get("probe_version"),
                capability_dict.get("verified_at"),
                capability_dict.get("created_at") or utc_now_iso(),
            ),
        )
        self._conn.commit()

    # --- Phase 11 learned skills ---

    def upsert_learned_skill_metadata(
        self,
        *,
        skill_id: str,
        name: str,
        version: int,
        status: str,
        owner: str,
        created_via: str | None,
        created_from: str | None,
        risk_effective: str | None,
        file_checksum: str | None,
        trigger_metadata: list | None,
        step_metadata: list | None,
    ) -> None:
        now = utc_now_iso()
        self._conn.execute(
            """
            INSERT INTO learned_skills(
              skill_id, name, version, status, owner, created_via, created_from,
              created_at, updated_at, risk_effective, file_checksum,
              trigger_metadata_json, step_metadata_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(skill_id) DO UPDATE SET
              name=excluded.name,
              version=excluded.version,
              status=excluded.status,
              owner=excluded.owner,
              created_via=excluded.created_via,
              created_from=excluded.created_from,
              updated_at=excluded.updated_at,
              risk_effective=excluded.risk_effective,
              file_checksum=excluded.file_checksum,
              trigger_metadata_json=excluded.trigger_metadata_json,
              step_metadata_json=excluded.step_metadata_json
            """,
            (
                skill_id,
                name,
                version,
                status,
                owner,
                created_via,
                created_from,
                now,
                now,
                risk_effective,
                file_checksum,
                json.dumps(trigger_metadata or [], ensure_ascii=False),
                json.dumps(step_metadata or [], ensure_ascii=False),
            ),
        )
        self._conn.commit()

    def mark_learned_skill_deleted(self, skill_id: str) -> None:
        self._conn.execute(
            "UPDATE learned_skills SET status = ?, updated_at = ? WHERE skill_id = ?",
            ("deleted", utc_now_iso(), skill_id),
        )
        self._conn.commit()

    def insert_learned_skill_version(
        self,
        *,
        skill_id: str,
        version: int,
        status: str,
        snapshot: dict,
    ) -> None:
        self._conn.execute(
            """
            INSERT OR REPLACE INTO learned_skill_versions(
              skill_id, version, status, snapshot_json, created_at
            ) VALUES (?, ?, ?, ?, ?)
            """,
            (skill_id, version, status, json.dumps(snapshot, ensure_ascii=False), utc_now_iso()),
        )
        self._conn.commit()

    def upsert_learned_alias(self, alias: Any) -> None:
        from jarvis_core.learning.contracts import LearnedAlias

        if not isinstance(alias, LearnedAlias):
            alias = LearnedAlias.model_validate(alias)
        self._conn.execute(
            """
            INSERT INTO learned_aliases(
              alias_id, phrase, target_kind, target_value, application_id,
              confidence, source, enabled, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(alias_id) DO UPDATE SET
              phrase=excluded.phrase,
              target_kind=excluded.target_kind,
              target_value=excluded.target_value,
              application_id=excluded.application_id,
              confidence=excluded.confidence,
              source=excluded.source,
              enabled=excluded.enabled,
              updated_at=excluded.updated_at
            """,
            (
                alias.alias_id,
                alias.phrase,
                alias.target_kind,
                alias.target_value,
                alias.application_id,
                alias.confidence,
                alias.source,
                1 if alias.enabled else 0,
                alias.created_at.isoformat(),
                alias.updated_at.isoformat(),
            ),
        )
        self._conn.commit()

    def list_learned_aliases(self) -> list[Any]:
        from jarvis_core.learning.contracts import LearnedAlias

        rows = self._conn.execute("SELECT * FROM learned_aliases WHERE enabled = 1").fetchall()
        out: list[LearnedAlias] = []
        for row in rows:
            out.append(
                LearnedAlias(
                    alias_id=row["alias_id"],
                    phrase=row["phrase"],
                    target_kind=row["target_kind"],
                    target_value=row["target_value"],
                    application_id=row["application_id"],
                    confidence=row["confidence"],
                    source=row["source"] or "user_explicit",
                    enabled=bool(row["enabled"]),
                )
            )
        return out

    def delete_learned_alias(self, alias_id: str) -> None:
        self._conn.execute("DELETE FROM learned_aliases WHERE alias_id = ?", (alias_id,))
        self._conn.commit()

    def upsert_vocabulary_correction(self, correction: Any) -> None:
        from jarvis_core.learning.contracts import VocabularyCorrection

        if not isinstance(correction, VocabularyCorrection):
            correction = VocabularyCorrection.model_validate(correction)
        self._conn.execute(
            """
            INSERT INTO vocabulary_corrections(
              correction_id, recognized, canonical, applied_count, enabled, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(correction_id) DO UPDATE SET
              recognized=excluded.recognized,
              canonical=excluded.canonical,
              applied_count=excluded.applied_count,
              enabled=excluded.enabled,
              updated_at=excluded.updated_at
            """,
            (
                correction.correction_id,
                correction.recognized,
                correction.canonical,
                correction.applied_count,
                1 if correction.enabled else 0,
                correction.created_at.isoformat(),
                correction.updated_at.isoformat(),
            ),
        )
        self._conn.commit()

    def list_vocabulary_corrections(self) -> list[Any]:
        from jarvis_core.learning.contracts import VocabularyCorrection

        rows = self._conn.execute("SELECT * FROM vocabulary_corrections WHERE enabled = 1").fetchall()
        return [
            VocabularyCorrection(
                correction_id=row["correction_id"],
                recognized=row["recognized"],
                canonical=row["canonical"],
                applied_count=row["applied_count"],
                enabled=bool(row["enabled"]),
            )
            for row in rows
        ]

    def insert_skill_execution_receipt(self, receipt: Any) -> None:
        from jarvis_core.learning.contracts import SkillExecutionReceipt

        if not isinstance(receipt, SkillExecutionReceipt):
            receipt = SkillExecutionReceipt.model_validate(receipt)
        self._conn.execute(
            """
            INSERT INTO skill_execution_receipts(
              receipt_id, skill_id, version, session_id, steps_requested, steps_completed,
              steps_failed, policy_decisions_json, confirmations_json, duration_ms, result, occurred_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                receipt.receipt_id,
                receipt.skill_id,
                receipt.version,
                receipt.session_id,
                receipt.steps_requested,
                receipt.steps_completed,
                receipt.steps_failed,
                json.dumps(receipt.policy_decisions, ensure_ascii=False),
                json.dumps(receipt.confirmations, ensure_ascii=False),
                receipt.duration_ms,
                receipt.result,
                receipt.occurred_at.isoformat(),
            ),
        )
        self._conn.commit()

    def increment_skill_counters(self, skill_id: str, *, success: int = 0, failure: int = 0) -> None:
        self._conn.execute(
            """
            UPDATE learned_skills
            SET success_count = success_count + ?,
                failure_count = failure_count + ?,
                last_used_at = ?,
                updated_at = ?
            WHERE skill_id = ?
            """,
            (success, failure, utc_now_iso(), utc_now_iso(), skill_id),
        )
        self._conn.commit()

    def upsert_application_enrollment(self, enrollment: dict[str, Any]) -> None:
        self._conn.execute(
            """
            INSERT INTO application_enrollments(
              executable_id, display_name, launch_type, launch_target, publisher,
              source, confidence, file_checksum, confirmed_at, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(executable_id) DO UPDATE SET
              display_name=excluded.display_name,
              launch_type=excluded.launch_type,
              launch_target=excluded.launch_target,
              publisher=excluded.publisher,
              source=excluded.source,
              confidence=excluded.confidence,
              file_checksum=excluded.file_checksum,
              confirmed_at=excluded.confirmed_at
            """,
            (
                enrollment["executable_id"],
                enrollment["display_name"],
                enrollment["launch_type"],
                enrollment["launch_target"],
                enrollment.get("publisher"),
                enrollment.get("source"),
                enrollment.get("confidence"),
                enrollment.get("file_checksum"),
                enrollment.get("confirmed_at") or utc_now_iso(),
                enrollment.get("created_at") or utc_now_iso(),
            ),
        )
        self._conn.commit()

    def insert_behavior_correction_proposal(self, proposal: dict[str, Any]) -> None:
        self._conn.execute(
            """
            INSERT INTO behavior_correction_proposals(
              proposal_id, trigger_phrase, old_interpretation_json,
              proposed_interpretation_json, status, confirmed, created_at, resolved_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                proposal["proposal_id"],
                proposal["trigger_phrase"],
                json.dumps(proposal.get("old_interpretation") or {}, ensure_ascii=False),
                json.dumps(proposal.get("proposed_interpretation") or {}, ensure_ascii=False),
                proposal.get("status") or "pending",
                1 if proposal.get("confirmed") else 0,
                proposal.get("created_at") or utc_now_iso(),
                proposal.get("resolved_at"),
            ),
        )
        self._conn.commit()

    def resolve_behavior_correction(self, proposal_id: str, *, confirmed: bool) -> None:
        self._conn.execute(
            """
            UPDATE behavior_correction_proposals
            SET status = ?, confirmed = ?, resolved_at = ?
            WHERE proposal_id = ?
            """,
            ("confirmed" if confirmed else "rejected", 1 if confirmed else 0, utc_now_iso(), proposal_id),
        )
        self._conn.commit()

    def upsert_persona_override(self, key: str, value: Any, confirmation_id: str | None = None) -> None:
        now = utc_now_iso()
        self._conn.execute(
            """
            INSERT INTO persona_preference_overrides(key, value_json, confirmation_id, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(key) DO UPDATE SET
              value_json=excluded.value_json,
              confirmation_id=excluded.confirmation_id,
              updated_at=excluded.updated_at
            """,
            (key, json.dumps(value, ensure_ascii=False), confirmation_id, now, now),
        )
        self._conn.commit()

    def list_persona_overrides(self) -> dict[str, Any]:
        rows = self._conn.execute("SELECT key, value_json FROM persona_preference_overrides").fetchall()
        return {row["key"]: json.loads(row["value_json"]) for row in rows}

    def bump_adaptation_stat(self, field: str, absolute: int | None = None, delta: int = 0) -> None:
        allowed = {
            "learned_aliases",
            "learned_skills",
            "user_corrections",
            "skill_executions",
            "success_count",
            "failure_count",
            "ambiguous_matches",
            "suggestions_accepted",
            "suggestions_rejected",
        }
        if field not in allowed:
            raise ValueError(f"unknown adaptation stat: {field}")
        if absolute is not None:
            self._conn.execute(
                f"UPDATE learning_adaptation_stats SET {field} = ?, updated_at = ? WHERE id = 1",
                (int(absolute), utc_now_iso()),
            )
        else:
            self._conn.execute(
                f"UPDATE learning_adaptation_stats SET {field} = {field} + ?, updated_at = ? WHERE id = 1",
                (int(delta), utc_now_iso()),
            )
        self._conn.commit()

    def get_adaptation_stats(self) -> Any:
        from jarvis_core.learning.contracts import AssistantAdaptationStats

        row = self._conn.execute("SELECT * FROM learning_adaptation_stats WHERE id = 1").fetchone()
        if not row:
            return AssistantAdaptationStats()
        return AssistantAdaptationStats(
            learned_aliases=row["learned_aliases"],
            learned_skills=row["learned_skills"],
            user_corrections=row["user_corrections"],
            skill_executions=row["skill_executions"],
            success_count=row["success_count"],
            failure_count=row["failure_count"],
            ambiguous_matches=row["ambiguous_matches"],
            suggestions_accepted=row["suggestions_accepted"],
            suggestions_rejected=row["suggestions_rejected"],
        )


class AuditSink:
    def __init__(self, db: Database, redact) -> None:
        self.db = db
        self.redact = redact

    async def record_tool_result(
        self,
        request: ToolRequest,
        result: ToolResult,
        decision: PolicyDecision | None,
    ) -> None:
        self.db.insert_execution(result, request.session_id)
        if decision is not None:
            self.db.insert_policy_decision(request.action_id, request.session_id, decision)
        event = EventEnvelope(
            event_type="audit.tool_result",
            session_id=request.session_id,
            correlation_id=request.correlation_id or request.request_id,
            causation_id=request.request_id,
            source="persistence",
            payload=result.model_dump(mode="json"),
        )
        self.db.record_audit_event(event, self.redact(result.model_dump(mode="json")))
