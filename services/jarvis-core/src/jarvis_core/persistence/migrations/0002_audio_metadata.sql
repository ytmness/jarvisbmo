-- 0002_audio_metadata.sql — Phase 2 audio metadata (no PCM/transcripts)
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS audio_config (
  id INTEGER PRIMARY KEY CHECK (id = 1),
  sample_rate INTEGER NOT NULL,
  frame_ms INTEGER NOT NULL,
  model_name TEXT NOT NULL,
  voice_id TEXT,
  updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS audio_devices_selected (
  role TEXT PRIMARY KEY,
  signature TEXT NOT NULL,
  name TEXT NOT NULL,
  host_api TEXT NOT NULL,
  updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS audio_models (
  name TEXT PRIMARY KEY,
  source TEXT,
  path TEXT,
  size_bytes INTEGER,
  verified INTEGER NOT NULL DEFAULT 0,
  license TEXT,
  installed_at TEXT,
  checksum_manifest TEXT
);

CREATE TABLE IF NOT EXISTS audio_benchmarks (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  model_name TEXT NOT NULL,
  audio_duration_ms INTEGER NOT NULL,
  inference_ms INTEGER NOT NULL,
  real_time_factor REAL,
  ram_mb REAL,
  match_score REAL,
  created_at TEXT NOT NULL,
  notes TEXT
);

CREATE TABLE IF NOT EXISTS audio_metrics (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  session_id TEXT,
  metric_name TEXT NOT NULL,
  metric_value REAL NOT NULL,
  occurred_at TEXT NOT NULL
);
