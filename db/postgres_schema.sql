-- =============================================================================
-- Home Appliance Repair Voice AI Agent - PostgreSQL Schema
-- =============================================================================
-- Enforces double-booking prevention at the database level using a UNIQUE
-- constraint on (technician_id, visit_date, slot_label) in final_schedule.

CREATE TABLE IF NOT EXISTS customers (
    customer_id   TEXT PRIMARY KEY,
    full_name     TEXT NOT NULL,
    phone         TEXT NOT NULL UNIQUE,
    language_pref TEXT NOT NULL DEFAULT 'en' CHECK (language_pref IN ('en', 'hi')),
    address       TEXT NOT NULL,
    do_not_call   BOOLEAN NOT NULL DEFAULT FALSE,
    created_at    TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS technicians (
    technician_id TEXT PRIMARY KEY,
    name          TEXT NOT NULL,
    specialty     TEXT NOT NULL,
    active        BOOLEAN NOT NULL DEFAULT TRUE
);

CREATE TABLE IF NOT EXISTS visits (
    visit_id       TEXT PRIMARY KEY,
    customer_id    TEXT NOT NULL REFERENCES customers(customer_id),
    appliance      TEXT NOT NULL,
    problem_notes  TEXT,
    landmark       TEXT,
    visit_date     DATE NOT NULL,
    original_slot  TEXT NOT NULL,
    requested_slot TEXT,
    status         TEXT NOT NULL DEFAULT 'scheduled'
                   CHECK (status IN (
                       'scheduled', 'confirmed', 'cancelled', 'rescheduled',
                       'no_answer', 'wrong_key', 'needs_human', 'urgent_human',
                       'do_not_call', 'waitlist_promoted'
                   )),
    updated_at     TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS waiting_list (
    waitlist_id    TEXT PRIMARY KEY,
    customer_id    TEXT NOT NULL REFERENCES customers(customer_id),
    appliance      TEXT NOT NULL,
    problem_notes  TEXT NOT NULL,
    landmark       TEXT NOT NULL,
    preferred_date DATE NOT NULL,
    preferred_slot TEXT NOT NULL,
    priority       INTEGER NOT NULL DEFAULT 1,
    status         TEXT NOT NULL DEFAULT 'waiting'
                   CHECK (status IN ('waiting', 'assigned', 'expired')),
    assigned_visit_id TEXT REFERENCES visits(visit_id)
);

CREATE TABLE IF NOT EXISTS call_responses (
    response_id     TEXT PRIMARY KEY,
    visit_id        TEXT REFERENCES visits(visit_id),
    customer_id     TEXT NOT NULL REFERENCES customers(customer_id),
    call_sid        TEXT,
    dtmf_digit      TEXT,
    call_outcome    TEXT NOT NULL
                    CHECK (call_outcome IN (
                        'confirmed', 'cancelled', 'reschedule_requested',
                        'no_answer', 'wrong_key', 'do_not_call',
                        'urgent_human', 'needs_human', 'slot_full'
                    )),
    attempts        INTEGER NOT NULL DEFAULT 1,
    reply_message   TEXT NOT NULL,
    raw_transcript  TEXT,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS final_schedule (
    schedule_id    TEXT PRIMARY KEY,
    visit_date     DATE NOT NULL,
    slot_label     TEXT NOT NULL,
    technician_id  TEXT NOT NULL REFERENCES technicians(technician_id),
    visit_id       TEXT REFERENCES visits(visit_id),
    customer_id    TEXT NOT NULL REFERENCES customers(customer_id),
    source_type    TEXT NOT NULL CHECK (source_type IN ('booked', 'rescheduled', 'waitlist')),
    decision_reason TEXT NOT NULL,
    created_at     TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    -- CRITICAL CONSTRAINT: Guarantees the same technician slot CANNOT be booked twice.
    CONSTRAINT uq_technician_date_slot UNIQUE (technician_id, visit_date, slot_label)
);

CREATE INDEX IF NOT EXISTS idx_visits_date_status ON visits(visit_date, status);
CREATE INDEX IF NOT EXISTS idx_waitlist_status_prio ON waiting_list(status, priority);
CREATE INDEX IF NOT EXISTS idx_call_responses_customer ON call_responses(customer_id);

-- =============================================================================
-- DEMO QUERY: List tomorrow's final schedule grouped/ordered by technician
-- =============================================================================
SELECT
    t.name              AS technician_name,
    t.specialty         AS specialty,
    fs.visit_date       AS visit_date,
    fs.slot_label       AS time_slot,
    c.full_name         AS customer_name,
    c.phone             AS customer_phone,
    v.appliance         AS appliance,
    COALESCE(v.landmark, '-') AS landmark,
    fs.source_type      AS source,
    fs.decision_reason  AS reason
FROM final_schedule fs
JOIN technicians t ON t.technician_id = fs.technician_id
JOIN customers c   ON c.customer_id   = fs.customer_id
LEFT JOIN visits v ON v.visit_id      = fs.visit_id
WHERE fs.visit_date = CURRENT_DATE + INTERVAL '1 day'
ORDER BY t.name, fs.slot_label;
