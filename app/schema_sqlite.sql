-- SQLite fallback schema (sirf local demo; production Neon Postgres hai)

CREATE TABLE IF NOT EXISTS calls (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    call_uuid       TEXT UNIQUE,
    direction       TEXT NOT NULL DEFAULT 'inbound',
    from_number     TEXT,
    to_number       TEXT,
    agent_name      TEXT,
    agent_number    TEXT,
    status          TEXT NOT NULL DEFAULT 'ringing',
    query_type      TEXT DEFAULT 'general',
    intent_score    INTEGER DEFAULT 0,
    transcript      TEXT,
    summary         TEXT,
    notes           TEXT,
    disposition     TEXT,
    recording_url   TEXT,
    recording_id    TEXT,
    duration        INTEGER DEFAULT 0,
    bill_duration   INTEGER DEFAULT 0,
    hangup_cause    TEXT,
    started_at      TEXT,
    answered_at     TEXT,
    ended_at        TEXT,
    plan_item_id    BIGINT,
    created_at      TEXT NOT NULL,
    updated_at      TEXT
);

CREATE INDEX IF NOT EXISTS idx_calls_from ON calls (from_number);
CREATE INDEX IF NOT EXISTS idx_calls_started ON calls (started_at);
CREATE INDEX IF NOT EXISTS idx_calls_status ON calls (status);
CREATE INDEX IF NOT EXISTS idx_calls_direction ON calls (direction);

CREATE TABLE IF NOT EXISTS call_events (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    call_uuid   TEXT,
    event       TEXT,
    payload     TEXT,
    created_at  TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_events_uuid ON call_events (call_uuid);

CREATE TABLE IF NOT EXISTS customers (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    phone           TEXT UNIQUE NOT NULL,
    name            TEXT,
    source          TEXT,
    tags            TEXT,
    call_count      INTEGER DEFAULT 0,
    last_query_type TEXT,
    outstanding     REAL DEFAULT 0,
    notes           TEXT,
    first_call_at   TEXT,
    last_call_at    TEXT,
    created_at      TEXT NOT NULL,
    updated_at      TEXT
);

CREATE TABLE IF NOT EXISTS ledger (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    source      TEXT,
    party_name  TEXT,
    phone       TEXT,
    amount      REAL,
    entry_type  TEXT,
    note        TEXT,
    imported_at TEXT
);

CREATE TABLE IF NOT EXISTS kb_entries (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    source      TEXT NOT NULL DEFAULT 'manual',
    category    TEXT DEFAULT 'general',
    question    TEXT,
    answer      TEXT,
    tags        TEXT,
    priority    INTEGER DEFAULT 0,
    active      INTEGER DEFAULT 1,
    meta        TEXT,
    created_at  TEXT NOT NULL,
    updated_at  TEXT
);

CREATE INDEX IF NOT EXISTS idx_kb_category ON kb_entries (category);

CREATE TABLE IF NOT EXISTS kb_imports (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    source      TEXT,
    filename    TEXT,
    rows        INTEGER DEFAULT 0,
    note        TEXT,
    imported_at TEXT
);

CREATE TABLE IF NOT EXISTS plan_items (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    customer_id     BIGINT,
    phone           TEXT NOT NULL,
    name            TEXT,
    priority        INTEGER DEFAULT 50,
    reason          TEXT,
    query_type      TEXT,
    answer_text     TEXT,
    script          TEXT,
    origin          TEXT DEFAULT 'forwarded',
    status          TEXT NOT NULL DEFAULT 'pending',
    assigned_to     TEXT,
    attempts        INTEGER DEFAULT 0,
    last_attempt_at TEXT,
    outcome         TEXT,
    call_id         BIGINT,
    created_at      TEXT NOT NULL,
    updated_at      TEXT
);

CREATE INDEX IF NOT EXISTS idx_plan_status ON plan_items (status);
CREATE INDEX IF NOT EXISTS idx_plan_phone ON plan_items (phone);

CREATE TABLE IF NOT EXISTS settings (
    key   TEXT PRIMARY KEY,
    value TEXT
);

CREATE TABLE IF NOT EXISTS users (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    username      TEXT UNIQUE NOT NULL,
    password_hash TEXT NOT NULL,
    role          TEXT DEFAULT 'admin',
    created_at    TEXT
);

-- ---------------------------------------------------------------- sync layer

CREATE TABLE IF NOT EXISTS enquiries (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    external_id   TEXT,
    source        TEXT NOT NULL DEFAULT 'kisan_app',
    phone         TEXT NOT NULL,
    name          TEXT,
    product       TEXT,
    query_text    TEXT,
    query_type    TEXT DEFAULT 'general',
    status        TEXT NOT NULL DEFAULT 'open',
    answer_text   TEXT,
    answered_by   TEXT,
    answer_source TEXT,
    kb_entry_id   BIGINT,
    plan_item_id  BIGINT,
    intent        TEXT,
    call_id       TEXT,
    created_at    TEXT NOT NULL,
    updated_at    TEXT,
    UNIQUE (source, external_id)
);

CREATE INDEX IF NOT EXISTS idx_enq_status ON enquiries (status);
CREATE INDEX IF NOT EXISTS idx_enq_phone ON enquiries (phone);

CREATE TABLE IF NOT EXISTS sync_events (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    source      TEXT NOT NULL,
    kind        TEXT NOT NULL,
    external_id TEXT NOT NULL,
    status      TEXT DEFAULT 'received',
    payload     TEXT,
    received_at TEXT NOT NULL,
    UNIQUE (source, kind, external_id)
);

CREATE TABLE IF NOT EXISTS outbox (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    target      TEXT NOT NULL,
    event       TEXT NOT NULL,
    payload     TEXT,
    status      TEXT NOT NULL DEFAULT 'pending',
    attempts    INTEGER DEFAULT 0,
    last_error  TEXT,
    created_at  TEXT NOT NULL,
    updated_at  TEXT
);

CREATE INDEX IF NOT EXISTS idx_outbox_status ON outbox (status);

CREATE TABLE IF NOT EXISTS connectors (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    name         TEXT UNIQUE NOT NULL,
    base_url     TEXT,
    token        TEXT,
    active       INTEGER DEFAULT 1,
    last_sync_at TEXT,
    last_error   TEXT
);

CREATE TABLE IF NOT EXISTS call_instructions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    call_id INTEGER NOT NULL UNIQUE,
    plan_item_id INTEGER,
    instruction TEXT NOT NULL,
    created_at TEXT,
    updated_at TEXT
);

CREATE TABLE IF NOT EXISTS lead_sync (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    call_id INTEGER,
    mobile TEXT,
    intent TEXT,
    crop TEXT,
    quantity REAL,
    status TEXT,
    response TEXT,
    created_at TEXT
);
