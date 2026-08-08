-- Phase 9: vision metadata only (no image bytes/PNG/observations/sensitive UI text)
CREATE TABLE IF NOT EXISTS vision_captures (
  capture_id TEXT PRIMARY KEY,
  session_id TEXT,
  request_id TEXT,
  window_id TEXT,
  application_id TEXT,
  image_hash TEXT,
  width INTEGER NOT NULL DEFAULT 0,
  height INTEGER NOT NULL DEFAULT 0,
  byte_count INTEGER NOT NULL DEFAULT 0,
  backend_id TEXT,
  degraded INTEGER NOT NULL DEFAULT 0,
  latency_ms REAL NOT NULL DEFAULT 0,
  status TEXT NOT NULL DEFAULT 'completed',
  created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS vision_context_packs (
  context_pack_id TEXT PRIMARY KEY,
  capture_id TEXT,
  session_id TEXT,
  request_id TEXT,
  release_to_ai INTEGER NOT NULL DEFAULT 0,
  image_hash TEXT,
  redaction_count INTEGER NOT NULL DEFAULT 0,
  created_at TEXT NOT NULL,
  expires_at TEXT,
  FOREIGN KEY (capture_id) REFERENCES vision_captures(capture_id)
);

CREATE TABLE IF NOT EXISTS vision_analyses (
  observation_id TEXT PRIMARY KEY,
  context_pack_id TEXT,
  capture_id TEXT,
  session_id TEXT,
  model_id TEXT,
  status TEXT NOT NULL DEFAULT 'completed',
  created_at TEXT NOT NULL,
  FOREIGN KEY (context_pack_id) REFERENCES vision_context_packs(context_pack_id),
  FOREIGN KEY (capture_id) REFERENCES vision_captures(capture_id)
);

CREATE TABLE IF NOT EXISTS vision_capabilities (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  model_id TEXT NOT NULL,
  provider TEXT NOT NULL DEFAULT 'cursor',
  status TEXT NOT NULL,
  sdk_version TEXT,
  probe_version TEXT,
  verified_at TEXT,
  created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_vision_captures_session
  ON vision_captures(session_id);

CREATE INDEX IF NOT EXISTS idx_vision_context_packs_capture
  ON vision_context_packs(capture_id);

CREATE INDEX IF NOT EXISTS idx_vision_analyses_capture
  ON vision_analyses(capture_id);

CREATE INDEX IF NOT EXISTS idx_vision_capabilities_model
  ON vision_capabilities(model_id);
