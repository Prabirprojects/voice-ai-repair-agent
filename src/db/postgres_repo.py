"""PostgreSQL repository with automatic local SQLite fallback.

Both backends enforce the exact same relational schema and UNIQUE constraint:
    UNIQUE (technician_id, visit_date, slot_label)
on `final_schedule` so the same technician slot can NEVER be booked twice.
"""

from __future__ import annotations

import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from data.mock_data import CUSTOMERS, TECHNICIANS, get_initial_visits, get_initial_waiting_list
from src.config import DATABASE_URL, SQLITE_FALLBACK_PATH


SQLITE_SCHEMA = """
CREATE TABLE IF NOT EXISTS customers (
    customer_id   TEXT PRIMARY KEY,
    full_name     TEXT NOT NULL,
    phone         TEXT NOT NULL UNIQUE,
    language_pref TEXT NOT NULL DEFAULT 'en' CHECK (language_pref IN ('en', 'hi')),
    address       TEXT NOT NULL,
    do_not_call   INTEGER NOT NULL DEFAULT 0,
    created_at    TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS technicians (
    technician_id TEXT PRIMARY KEY,
    name          TEXT NOT NULL,
    specialty     TEXT NOT NULL,
    active        INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS visits (
    visit_id       TEXT PRIMARY KEY,
    customer_id    TEXT NOT NULL REFERENCES customers(customer_id),
    appliance      TEXT NOT NULL,
    problem_notes  TEXT,
    landmark       TEXT,
    visit_date     TEXT NOT NULL,
    original_slot  TEXT NOT NULL,
    requested_slot TEXT,
    status         TEXT NOT NULL DEFAULT 'scheduled',
    updated_at     TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS waiting_list (
    waitlist_id       TEXT PRIMARY KEY,
    customer_id       TEXT NOT NULL REFERENCES customers(customer_id),
    appliance         TEXT NOT NULL,
    problem_notes     TEXT NOT NULL,
    landmark          TEXT NOT NULL,
    preferred_date    TEXT NOT NULL,
    preferred_slot    TEXT NOT NULL,
    priority          INTEGER NOT NULL DEFAULT 1,
    status            TEXT NOT NULL DEFAULT 'waiting',
    assigned_visit_id TEXT REFERENCES visits(visit_id)
);

CREATE TABLE IF NOT EXISTS call_responses (
    response_id     TEXT PRIMARY KEY,
    visit_id        TEXT REFERENCES visits(visit_id),
    customer_id     TEXT NOT NULL REFERENCES customers(customer_id),
    call_sid        TEXT,
    dtmf_digit      TEXT,
    call_outcome    TEXT NOT NULL,
    attempts        INTEGER NOT NULL DEFAULT 1,
    reply_message   TEXT NOT NULL,
    raw_transcript  TEXT,
    created_at      TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS final_schedule (
    schedule_id     TEXT PRIMARY KEY,
    visit_date      TEXT NOT NULL,
    slot_label      TEXT NOT NULL,
    technician_id   TEXT NOT NULL REFERENCES technicians(technician_id),
    visit_id        TEXT REFERENCES visits(visit_id),
    customer_id     TEXT NOT NULL REFERENCES customers(customer_id),
    source_type     TEXT NOT NULL CHECK (source_type IN ('booked', 'rescheduled', 'waitlist')),
    decision_reason TEXT NOT NULL,
    created_at      TEXT NOT NULL,
    UNIQUE (technician_id, visit_date, slot_label)
);
"""


SCHEDULE_BY_TECH_SQL = """
SELECT
    t.name              AS technician_name,
    t.specialty         AS specialty,
    fs.visit_date       AS visit_date,
    fs.slot_label       AS time_slot,
    c.full_name         AS customer_name,
    c.phone             AS customer_phone,
    COALESCE(v.appliance, w.appliance, '-') AS appliance,
    COALESCE(v.landmark, w.landmark, '-')   AS landmark,
    fs.source_type      AS source,
    fs.decision_reason  AS reason
FROM final_schedule fs
JOIN technicians t ON t.technician_id = fs.technician_id
JOIN customers c   ON c.customer_id   = fs.customer_id
LEFT JOIN visits v ON v.visit_id      = fs.visit_id
LEFT JOIN waiting_list w ON w.assigned_visit_id = fs.visit_id
WHERE fs.visit_date = ?
ORDER BY t.name, fs.slot_label;
"""


class PostgresRepo:
    """Relational store using real PostgreSQL when reachable, else local SQLite."""

    def __init__(self, database_url: str = DATABASE_URL, sqlite_path: Path = SQLITE_FALLBACK_PATH) -> None:
        self.database_url = database_url
        self.sqlite_path = sqlite_path
        self.backend = "sqlite_fallback"
        self._pg_conn = None
        self._sqlite_conn: Optional[sqlite3.Connection] = None

        if database_url:
            try:
                import psycopg

                conn = psycopg.connect(database_url, autocommit=True)
                self._pg_conn = conn
                self.backend = "postgresql"
            except Exception:
                self._pg_conn = None

        if self.backend == "sqlite_fallback":
            self.sqlite_path.parent.mkdir(parents=True, exist_ok=True)
            self._sqlite_conn = sqlite3.connect(str(self.sqlite_path), check_same_thread=False)
            self._sqlite_conn.row_factory = sqlite3.Row
            self._sqlite_conn.execute("PRAGMA foreign_keys = ON;")

    def _exec(self, sql: str, params: Tuple[Any, ...] = ()) -> Any:
        if self.backend == "postgresql":
            pg_sql = sql.replace("?", "%s")
            with self._pg_conn.cursor() as cur:
                cur.execute(pg_sql, params)
                return cur
        cur = self._sqlite_conn.execute(sql, params)
        self._sqlite_conn.commit()
        return cur

    def _fetchall(self, sql: str, params: Tuple[Any, ...] = ()) -> List[Dict[str, Any]]:
        if self.backend == "postgresql":
            pg_sql = sql.replace("?", "%s")
            with self._pg_conn.cursor() as cur:
                cur.execute(pg_sql, params)
                cols = [d.name for d in cur.description]
                return [dict(zip(cols, row)) for row in cur.fetchall()]
        cur = self._sqlite_conn.execute(sql, params)
        return [dict(row) for row in cur.fetchall()]

    def reset_and_seed(self) -> None:
        """Create schema (if needed), clear prior demo data, and seed mock records."""
        now = datetime.now(timezone.utc).isoformat()
        if self.backend == "postgresql":
            schema_sql = (Path(__file__).resolve().parent.parent.parent / "db" / "postgres_schema.sql").read_text(encoding="utf-8")
            ddl_only = schema_sql.split("-- DEMO QUERY:")[0]
            with self._pg_conn.cursor() as cur:
                cur.execute(ddl_only)
                cur.execute("TRUNCATE TABLE final_schedule, call_responses, waiting_list, visits, technicians, customers CASCADE;")
        else:
            self._sqlite_conn.executescript(SQLITE_SCHEMA)
            for table in ("final_schedule", "call_responses", "waiting_list", "visits", "technicians", "customers"):
                self._sqlite_conn.execute(f"DELETE FROM {table};")
            self._sqlite_conn.commit()

        for c in CUSTOMERS:
            self._exec(
                "INSERT INTO customers (customer_id, full_name, phone, language_pref, address, do_not_call, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (c["customer_id"], c["full_name"], c["phone"], c["language_pref"], c["address"], False if self.backend == "postgresql" else 0, now),
            )
        for t in TECHNICIANS:
            self._exec(
                "INSERT INTO technicians (technician_id, name, specialty, active) VALUES (?, ?, ?, ?)",
                (t["technician_id"], t["name"], t["specialty"], True if self.backend == "postgresql" else 1),
            )
        for v in get_initial_visits():
            self._exec(
                "INSERT INTO visits (visit_id, customer_id, appliance, problem_notes, landmark, visit_date, original_slot, status, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, 'scheduled', ?)",
                (v["visit_id"], v["customer_id"], v["appliance"], v["problem_notes"], v["landmark"], v["visit_date"], v["original_slot"], now),
            )
        for w in get_initial_waiting_list():
            self._exec(
                "INSERT INTO waiting_list (waitlist_id, customer_id, appliance, problem_notes, landmark, preferred_date, preferred_slot, priority, status) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'waiting')",
                (w["waitlist_id"], w["customer_id"], w["appliance"], w["problem_notes"], w["landmark"], w["preferred_date"], w["preferred_slot"], w["priority"]),
            )

    def get_customer(self, customer_id: str) -> Optional[Dict[str, Any]]:
        rows = self._fetchall("SELECT * FROM customers WHERE customer_id = ?", (customer_id,))
        return rows[0] if rows else None

    def get_visit(self, visit_id: str) -> Optional[Dict[str, Any]]:
        rows = self._fetchall("SELECT * FROM visits WHERE visit_id = ?", (visit_id,))
        return rows[0] if rows else None

    def get_all_visits(self) -> List[Dict[str, Any]]:
        return self._fetchall(
            """
            SELECT v.*, c.full_name AS customer_name, c.phone, c.language_pref, c.do_not_call
            FROM visits v JOIN customers c ON c.customer_id = v.customer_id
            ORDER BY v.visit_id
            """
        )

    def get_technicians(self) -> List[Dict[str, Any]]:
        return self._fetchall("SELECT * FROM technicians WHERE active = ? ORDER BY technician_id", (True if self.backend == "postgresql" else 1,))

    def get_waiting_list(self, status: str = "waiting") -> List[Dict[str, Any]]:
        return self._fetchall(
            """
            SELECT w.*, c.full_name AS customer_name, c.phone, c.language_pref
            FROM waiting_list w JOIN customers c ON c.customer_id = w.customer_id
            WHERE w.status = ?
            ORDER BY w.priority ASC
            """,
            (status,),
        )

    def mark_do_not_call(self, customer_id: str) -> None:
        self._exec("UPDATE customers SET do_not_call = ? WHERE customer_id = ?", (True if self.backend == "postgresql" else 1, customer_id))

    def save_call_response(
        self,
        visit_id: Optional[str],
        customer_id: str,
        dtmf_digit: str,
        call_outcome: str,
        reply_message: str,
        raw_transcript: str,
        attempts: int = 1,
        call_sid: Optional[str] = None,
    ) -> str:
        response_id = f"RSP-{uuid.uuid4().hex[:8].upper()}"
        now = datetime.now(timezone.utc).isoformat()
        self._exec(
            """
            INSERT INTO call_responses
            (response_id, visit_id, customer_id, call_sid, dtmf_digit, call_outcome, attempts, reply_message, raw_transcript, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (response_id, visit_id, customer_id, call_sid, dtmf_digit, call_outcome, attempts, reply_message, raw_transcript, now),
        )
        return response_id

    def update_visit_status(
        self,
        visit_id: str,
        status: str,
        problem_notes: Optional[str] = None,
        landmark: Optional[str] = None,
        requested_slot: Optional[str] = None,
    ) -> None:
        now = datetime.now(timezone.utc).isoformat()
        existing = self.get_visit(visit_id)
        if not existing:
            return
        self._exec(
            """
            UPDATE visits
            SET status = ?, problem_notes = ?, landmark = ?, requested_slot = ?, updated_at = ?
            WHERE visit_id = ?
            """,
            (
                status,
                problem_notes if problem_notes is not None else existing["problem_notes"],
                landmark if landmark is not None else existing["landmark"],
                requested_slot if requested_slot is not None else existing["requested_slot"],
                now,
                visit_id,
            ),
        )

    def get_booked_tech_ids_for_slot(self, visit_date: str, slot_label: str) -> List[str]:
        rows = self._fetchall(
            "SELECT technician_id FROM final_schedule WHERE visit_date = ? AND slot_label = ?",
            (visit_date, slot_label),
        )
        return [r["technician_id"] for r in rows]

    def assign_schedule_slot(
        self,
        visit_date: str,
        slot_label: str,
        technician_id: str,
        customer_id: str,
        visit_id: Optional[str],
        source_type: str,
        decision_reason: str,
    ) -> str:
        """Insert a booking into final_schedule; raises DB IntegrityError on double-booking."""
        schedule_id = f"SCH-{uuid.uuid4().hex[:8].upper()}"
        now = datetime.now(timezone.utc).isoformat()
        self._exec(
            """
            INSERT INTO final_schedule
            (schedule_id, visit_date, slot_label, technician_id, visit_id, customer_id, source_type, decision_reason, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (schedule_id, visit_date, slot_label, technician_id, visit_id, customer_id, source_type, decision_reason, now),
        )
        return schedule_id

    def mark_waitlist_assigned(self, waitlist_id: str, new_visit_id: str, visit_date: str, slot_label: str, entry: Dict[str, Any]) -> None:
        now = datetime.now(timezone.utc).isoformat()
        self._exec(
            """
            INSERT INTO visits (visit_id, customer_id, appliance, problem_notes, landmark, visit_date, original_slot, requested_slot, status, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'waitlist_promoted', ?)
            """,
            (new_visit_id, entry["customer_id"], entry["appliance"], entry["problem_notes"], entry["landmark"], visit_date, slot_label, slot_label, now),
        )
        self._exec(
            "UPDATE waiting_list SET status = 'assigned', assigned_visit_id = ? WHERE waitlist_id = ?",
            (new_visit_id, waitlist_id),
        )

    def get_schedule_by_technician(self, visit_date: str) -> List[Dict[str, Any]]:
        """Run the assignment demo query: tomorrow's schedule ordered by technician."""
        return self._fetchall(SCHEDULE_BY_TECH_SQL, (visit_date,))

    def get_all_call_responses(self) -> List[Dict[str, Any]]:
        return self._fetchall("SELECT * FROM call_responses ORDER BY created_at")

    def close(self) -> None:
        if self._pg_conn is not None:
            self._pg_conn.close()
        if self._sqlite_conn is not None:
            self._sqlite_conn.close()
