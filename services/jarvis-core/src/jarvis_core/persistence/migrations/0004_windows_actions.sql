-- 0004_windows_actions.sql — Phase 4 Windows action receipts (no UI trees/values)
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS action_receipts (
  action_id TEXT PRIMARY KEY,
  tool_id TEXT NOT NULL,
  target_type TEXT NOT NULL,
  target_identity TEXT NOT NULL,
  executable_id TEXT,
  window_internal_id TEXT,
  requested_at TEXT NOT NULL,
  authorized_at TEXT,
  executed_at TEXT,
  verification_status TEXT NOT NULL,
  duration_ms INTEGER NOT NULL DEFAULT 0,
  policy_decision_rule TEXT,
  confirmation_id TEXT,
  result_code TEXT NOT NULL,
  reversible INTEGER NOT NULL DEFAULT 0,
  undo_action_id TEXT,
  created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
);

CREATE TABLE IF NOT EXISTS windows_manifest_usage (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  manifest_id TEXT NOT NULL,
  manifest_version INTEGER NOT NULL,
  selector_hash TEXT,
  action TEXT NOT NULL,
  effective_risk TEXT NOT NULL,
  created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
);
