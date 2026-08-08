-- Phase 7: developer session metadata only (no source / diff / prompts / secrets)
CREATE TABLE IF NOT EXISTS developer_sessions (
  session_id TEXT PRIMARY KEY,
  project_id TEXT NOT NULL,
  status TEXT NOT NULL,
  base_commit TEXT,
  worktree_branch TEXT,
  change_plan_id TEXT,
  plan_hash TEXT,
  confirmation_id TEXT,
  candidate_id TEXT,
  diff_hash TEXT,
  changed_file_count INTEGER NOT NULL DEFAULT 0,
  source_json TEXT,
  created_at TEXT NOT NULL,
  expires_at TEXT,
  updated_at TEXT NOT NULL,
  last_error TEXT
);

CREATE TABLE IF NOT EXISTS developer_validation_results (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  session_id TEXT NOT NULL,
  step TEXT NOT NULL,
  passed INTEGER NOT NULL,
  command_id TEXT,
  summary TEXT,
  exit_code INTEGER,
  created_at TEXT NOT NULL,
  FOREIGN KEY (session_id) REFERENCES developer_sessions(session_id)
);

CREATE TABLE IF NOT EXISTS developer_reviews (
  session_id TEXT PRIMARY KEY,
  review_id TEXT NOT NULL,
  blocking INTEGER NOT NULL DEFAULT 0,
  summary TEXT,
  finding_count INTEGER NOT NULL DEFAULT 0,
  created_at TEXT NOT NULL,
  FOREIGN KEY (session_id) REFERENCES developer_sessions(session_id)
);

CREATE INDEX IF NOT EXISTS idx_developer_sessions_project
  ON developer_sessions(project_id);

CREATE INDEX IF NOT EXISTS idx_developer_validation_session
  ON developer_validation_results(session_id);
