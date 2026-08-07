-- 0003_provider_executions.sql — Phase 3 AI provider metadata (no prompts/responses)
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS provider_executions (
  execution_id TEXT PRIMARY KEY,
  session_id TEXT NOT NULL,
  profile_id TEXT NOT NULL,
  status TEXT NOT NULL,
  model_requested TEXT,
  model_effective TEXT,
  provider_agent_id TEXT,
  provider_run_id TEXT,
  provider_request_id TEXT,
  prompt_chars INTEGER NOT NULL DEFAULT 0,
  response_chars INTEGER NOT NULL DEFAULT 0,
  error_code TEXT,
  created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
);

CREATE TABLE IF NOT EXISTS provider_tool_proposals (
  proposal_id TEXT PRIMARY KEY,
  execution_id TEXT NOT NULL,
  session_id TEXT NOT NULL,
  tool_id TEXT NOT NULL,
  argument_hash TEXT NOT NULL,
  action_id TEXT,
  status TEXT NOT NULL,
  created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
);

CREATE TABLE IF NOT EXISTS provider_usage (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  session_id TEXT NOT NULL,
  execution_id TEXT NOT NULL,
  input_tokens INTEGER NOT NULL DEFAULT 0,
  output_tokens INTEGER NOT NULL DEFAULT 0,
  cache_read_tokens INTEGER NOT NULL DEFAULT 0,
  cache_write_tokens INTEGER NOT NULL DEFAULT 0,
  total_tokens INTEGER NOT NULL DEFAULT 0,
  cost TEXT NOT NULL DEFAULT 'unknown',
  model_id TEXT,
  created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
);

CREATE TABLE IF NOT EXISTS provider_model_cache (
  model_id TEXT PRIMARY KEY,
  display_name TEXT NOT NULL,
  available INTEGER NOT NULL DEFAULT 1,
  parameters_json TEXT,
  fetched_at TEXT NOT NULL
);
