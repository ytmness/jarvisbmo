-- 0010_conversation_runtime.sql — Phase 10 conversation metadata (no audio/prompts/secrets)

CREATE TABLE IF NOT EXISTS conversation_turns (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id TEXT NOT NULL,
    turn_id TEXT,
    conversation_state TEXT,
    intent TEXT,
    route TEXT,
    tool_id TEXT,
    model_id TEXT,
    profile_id TEXT,
    reason_code TEXT,
    interruption_reason TEXT,
    latency_speech_end_to_first_audio_ms REAL,
    latency_total_turn_ms REAL,
    capability_ids_json TEXT,
    tool_result_status TEXT,
    occurred_at TEXT NOT NULL,
    FOREIGN KEY(session_id) REFERENCES sessions(session_id)
);

CREATE INDEX IF NOT EXISTS idx_conversation_turns_session
    ON conversation_turns(session_id, id DESC);
