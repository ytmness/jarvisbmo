-- Phase 12: Safe Desktop Actions metadata (no sensitive text values)

CREATE TABLE IF NOT EXISTS desktop_action_plans (
    plan_id TEXT PRIMARY KEY,
    session_id TEXT,
    application_id TEXT,
    steps_json TEXT NOT NULL,
    status TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS desktop_action_receipts (
    receipt_id TEXT PRIMARY KEY,
    plan_id TEXT,
    step_index INTEGER NOT NULL,
    tool_id TEXT NOT NULL,
    selector_hash TEXT,
    policy_decision TEXT,
    confirmation_id TEXT,
    verification_status TEXT,
    duration_ms INTEGER,
    result TEXT,
    created_at TEXT NOT NULL,
    FOREIGN KEY (plan_id) REFERENCES desktop_action_plans(plan_id)
);

CREATE TABLE IF NOT EXISTS ui_automation_enrollments (
    enrollment_id TEXT PRIMARY KEY,
    executable_id TEXT NOT NULL,
    control_semantic_id TEXT NOT NULL,
    selector_hash TEXT NOT NULL,
    stability_score REAL,
    confirmed_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS grounding_attempts (
    attempt_id TEXT PRIMARY KEY,
    observation_id TEXT,
    correlation_confidence REAL,
    grounded INTEGER NOT NULL DEFAULT 0,
    target_window TEXT,
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_desktop_plans_session ON desktop_action_plans(session_id);
CREATE INDEX IF NOT EXISTS idx_desktop_receipts_plan ON desktop_action_receipts(plan_id);
CREATE INDEX IF NOT EXISTS idx_uia_enroll_exe ON ui_automation_enrollments(executable_id);
