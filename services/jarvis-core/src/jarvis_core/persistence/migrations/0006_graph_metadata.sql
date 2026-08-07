-- Phase 6: graph metadata only (no graph.json / snippets / prompts)
CREATE TABLE IF NOT EXISTS graph_projects (
  project_id TEXT PRIMARY KEY,
  display_name TEXT NOT NULL,
  enabled INTEGER NOT NULL DEFAULT 1,
  graph_enabled INTEGER NOT NULL DEFAULT 1,
  update_policy TEXT NOT NULL DEFAULT 'manual',
  registered_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS graph_artifacts (
  artifact_id TEXT PRIMARY KEY,
  project_id TEXT NOT NULL,
  graphify_version TEXT,
  repo_branch TEXT,
  repo_commit TEXT,
  node_count INTEGER,
  edge_count INTEGER,
  freshness TEXT,
  graph_hash TEXT,
  build_duration_ms INTEGER,
  created_at TEXT NOT NULL,
  activated_at TEXT
);

CREATE TABLE IF NOT EXISTS graph_queries (
  query_id TEXT PRIMARY KEY,
  project_id TEXT NOT NULL,
  operation TEXT NOT NULL,
  artifact_id TEXT,
  freshness TEXT,
  stale INTEGER NOT NULL DEFAULT 0,
  duration_ms INTEGER,
  node_count INTEGER,
  edge_count INTEGER,
  error_code TEXT,
  created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS graph_context_packs (
  context_pack_id TEXT PRIMARY KEY,
  project_id TEXT NOT NULL,
  artifact_id TEXT,
  freshness TEXT,
  stale INTEGER NOT NULL DEFAULT 0,
  node_count INTEGER,
  edge_count INTEGER,
  actual_chars INTEGER,
  truncation INTEGER NOT NULL DEFAULT 0,
  created_at TEXT NOT NULL,
  expires_at TEXT
);

CREATE TABLE IF NOT EXISTS graph_source_releases (
  release_id TEXT PRIMARY KEY,
  project_id TEXT NOT NULL,
  context_pack_id TEXT,
  file_count INTEGER,
  total_chars INTEGER,
  redacted_count INTEGER,
  created_at TEXT NOT NULL
);
