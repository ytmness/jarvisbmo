-- 0011_learned_skills.sql — Phase 11 learned skills metadata (no credentials/code/audio/prompts)

CREATE TABLE IF NOT EXISTS learned_skills (
    skill_id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    version INTEGER NOT NULL DEFAULT 1,
    status TEXT NOT NULL DEFAULT 'enabled',
    owner TEXT NOT NULL DEFAULT 'local_user',
    created_via TEXT,
    created_from TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    last_used_at TEXT,
    success_count INTEGER NOT NULL DEFAULT 0,
    failure_count INTEGER NOT NULL DEFAULT 0,
    risk_effective TEXT,
    file_checksum TEXT,
    trigger_metadata_json TEXT,
    step_metadata_json TEXT
);

CREATE TABLE IF NOT EXISTS learned_skill_versions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    skill_id TEXT NOT NULL,
    version INTEGER NOT NULL,
    status TEXT NOT NULL,
    snapshot_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    UNIQUE(skill_id, version),
    FOREIGN KEY(skill_id) REFERENCES learned_skills(skill_id)
);

CREATE TABLE IF NOT EXISTS learned_aliases (
    alias_id TEXT PRIMARY KEY,
    phrase TEXT NOT NULL,
    target_kind TEXT NOT NULL,
    target_value TEXT NOT NULL,
    application_id TEXT,
    confidence REAL NOT NULL DEFAULT 1.0,
    source TEXT,
    enabled INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE(phrase, target_kind)
);

CREATE TABLE IF NOT EXISTS application_enrollments (
    executable_id TEXT PRIMARY KEY,
    display_name TEXT NOT NULL,
    launch_type TEXT NOT NULL,
    launch_target TEXT NOT NULL,
    publisher TEXT,
    source TEXT,
    confidence REAL,
    file_checksum TEXT,
    confirmed_at TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS skill_execution_receipts (
    receipt_id TEXT PRIMARY KEY,
    skill_id TEXT NOT NULL,
    version INTEGER NOT NULL,
    session_id TEXT,
    steps_requested INTEGER NOT NULL,
    steps_completed INTEGER NOT NULL,
    steps_failed INTEGER NOT NULL,
    policy_decisions_json TEXT,
    confirmations_json TEXT,
    duration_ms REAL,
    result TEXT NOT NULL,
    occurred_at TEXT NOT NULL,
    FOREIGN KEY(skill_id) REFERENCES learned_skills(skill_id)
);

CREATE TABLE IF NOT EXISTS behavior_correction_proposals (
    proposal_id TEXT PRIMARY KEY,
    trigger_phrase TEXT NOT NULL,
    old_interpretation_json TEXT,
    proposed_interpretation_json TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending',
    confirmed INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    resolved_at TEXT
);

CREATE TABLE IF NOT EXISTS vocabulary_corrections (
    correction_id TEXT PRIMARY KEY,
    recognized TEXT NOT NULL,
    canonical TEXT NOT NULL,
    applied_count INTEGER NOT NULL DEFAULT 0,
    enabled INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE(recognized)
);

CREATE TABLE IF NOT EXISTS persona_preference_overrides (
    key TEXT PRIMARY KEY,
    value_json TEXT NOT NULL,
    confirmation_id TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS learning_adaptation_stats (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    learned_aliases INTEGER NOT NULL DEFAULT 0,
    learned_skills INTEGER NOT NULL DEFAULT 0,
    user_corrections INTEGER NOT NULL DEFAULT 0,
    skill_executions INTEGER NOT NULL DEFAULT 0,
    success_count INTEGER NOT NULL DEFAULT 0,
    failure_count INTEGER NOT NULL DEFAULT 0,
    ambiguous_matches INTEGER NOT NULL DEFAULT 0,
    suggestions_accepted INTEGER NOT NULL DEFAULT 0,
    suggestions_rejected INTEGER NOT NULL DEFAULT 0,
    updated_at TEXT NOT NULL
);

INSERT OR IGNORE INTO learning_adaptation_stats(
    id, learned_aliases, learned_skills, user_corrections, skill_executions,
    success_count, failure_count, ambiguous_matches,
    suggestions_accepted, suggestions_rejected, updated_at
) VALUES (1, 0, 0, 0, 0, 0, 0, 0, 0, 0, datetime('now'));

CREATE INDEX IF NOT EXISTS idx_learned_skills_status ON learned_skills(status);
CREATE INDEX IF NOT EXISTS idx_skill_receipts_skill ON skill_execution_receipts(skill_id, occurred_at DESC);
CREATE INDEX IF NOT EXISTS idx_learned_aliases_phrase ON learned_aliases(phrase);
