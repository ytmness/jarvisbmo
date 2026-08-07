-- 0005_memory_metadata.sql — Phase 5 human memory metadata (no note bodies)
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS memory_notes (
  note_id TEXT PRIMARY KEY,
  relative_path TEXT NOT NULL,
  content_hash TEXT NOT NULL,
  note_type TEXT,
  sensitivity TEXT NOT NULL DEFAULT 'normal',
  created_at TEXT,
  updated_at TEXT
);

CREATE TABLE IF NOT EXISTS memory_proposals (
  proposal_id TEXT PRIMARY KEY,
  operation TEXT NOT NULL,
  target_note_id TEXT,
  sensitivity TEXT NOT NULL,
  created_at TEXT NOT NULL,
  expires_at TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'pending'
);

CREATE TABLE IF NOT EXISTS memory_actions (
  action_id TEXT PRIMARY KEY,
  tool_id TEXT NOT NULL,
  note_id TEXT,
  verification_status TEXT NOT NULL,
  confirmation_id TEXT,
  undo_available INTEGER NOT NULL DEFAULT 0,
  result_code TEXT NOT NULL,
  created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
);

CREATE TABLE IF NOT EXISTS memory_context_packs (
  context_pack_id TEXT PRIMARY KEY,
  request_id TEXT,
  snippet_count INTEGER NOT NULL DEFAULT 0,
  total_chars INTEGER NOT NULL DEFAULT 0,
  redaction_count INTEGER NOT NULL DEFAULT 0,
  sensitivity_max TEXT,
  created_at TEXT NOT NULL,
  expires_at TEXT
);
