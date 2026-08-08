-- Phase 8: browser metadata only (no body/html/cookies/storage_state/bytes)
CREATE TABLE IF NOT EXISTS browser_sessions (
  session_id TEXT PRIMARY KEY,
  jarvis_session_id TEXT,
  mode TEXT NOT NULL,
  status TEXT NOT NULL,
  page_count INTEGER NOT NULL DEFAULT 0,
  navigation_count INTEGER NOT NULL DEFAULT 0,
  bytes_downloaded INTEGER NOT NULL DEFAULT 0,
  created_at TEXT NOT NULL,
  expires_at TEXT,
  closed_at TEXT,
  error_code TEXT
);

CREATE TABLE IF NOT EXISTS browser_navigations (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  session_id TEXT NOT NULL,
  url_hash TEXT,
  origin TEXT,
  domain TEXT,
  status_code INTEGER,
  redirect_count INTEGER NOT NULL DEFAULT 0,
  duration_ms INTEGER NOT NULL DEFAULT 0,
  denied INTEGER NOT NULL DEFAULT 0,
  error_code TEXT,
  created_at TEXT NOT NULL,
  FOREIGN KEY (session_id) REFERENCES browser_sessions(session_id)
);

CREATE TABLE IF NOT EXISTS browser_context_packs (
  context_pack_id TEXT PRIMARY KEY,
  session_id TEXT,
  request_id TEXT,
  snippet_count INTEGER NOT NULL DEFAULT 0,
  total_chars INTEGER NOT NULL DEFAULT 0,
  truncation INTEGER NOT NULL DEFAULT 0,
  redaction_count INTEGER NOT NULL DEFAULT 0,
  created_at TEXT NOT NULL,
  expires_at TEXT,
  retrieved_at TEXT,
  FOREIGN KEY (session_id) REFERENCES browser_sessions(session_id)
);

CREATE TABLE IF NOT EXISTS browser_downloads (
  download_id TEXT PRIMARY KEY,
  session_id TEXT NOT NULL,
  url_hash TEXT,
  filename TEXT,
  mime_type TEXT,
  size_bytes INTEGER NOT NULL DEFAULT 0,
  sha256 TEXT,
  blocked INTEGER NOT NULL DEFAULT 0,
  block_reason TEXT,
  created_at TEXT NOT NULL,
  FOREIGN KEY (session_id) REFERENCES browser_sessions(session_id)
);

CREATE INDEX IF NOT EXISTS idx_browser_sessions_jarvis
  ON browser_sessions(jarvis_session_id);

CREATE INDEX IF NOT EXISTS idx_browser_navigations_session
  ON browser_navigations(session_id);

CREATE INDEX IF NOT EXISTS idx_browser_downloads_session
  ON browser_downloads(session_id);
