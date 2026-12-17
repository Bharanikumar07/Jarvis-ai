"""SQLite database initialization and connection helpers for CivicLens."""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator, Optional

import backend.config as cfg
from backend.config import DEPARTMENTS, LOCATIONS_CATALOG

SCHEMA_SQL = """
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS citizens (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    citizen_code TEXT NOT NULL UNIQUE,
    masked_name TEXT NOT NULL,
    preferred_language TEXT NOT NULL DEFAULT 'en',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS departments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,
    sla_hours INTEGER NOT NULL DEFAULT 48,
    officer_title TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS locations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,
    zone TEXT NOT NULL,
    lat REAL NOT NULL,
    lng REAL NOT NULL,
    svg_x INTEGER NOT NULL,
    svg_y INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS duplicate_groups (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    group_code TEXT NOT NULL UNIQUE,
    department_id INTEGER REFERENCES departments(id),
    location_id INTEGER REFERENCES locations(id),
    primary_tracking_id TEXT NOT NULL,
    member_count INTEGER NOT NULL DEFAULT 1,
    similarity_score REAL NOT NULL DEFAULT 0.0,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS petitions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tracking_id TEXT NOT NULL UNIQUE,
    citizen_id INTEGER NOT NULL REFERENCES citizens(id),
    location_id INTEGER NOT NULL REFERENCES locations(id),
    department_id INTEGER NOT NULL REFERENCES departments(id),
    raw_text TEXT NOT NULL,
    translated_text TEXT NOT NULL,
    language TEXT NOT NULL DEFAULT 'en',
    input_channel TEXT NOT NULL DEFAULT 'text',
    attachment_path TEXT DEFAULT '',
    urgency TEXT NOT NULL DEFAULT 'Medium',
    confidence REAL NOT NULL DEFAULT 0.5,
    status TEXT NOT NULL DEFAULT 'Received',
    status_step INTEGER NOT NULL DEFAULT 0,
    needs_human_review INTEGER NOT NULL DEFAULT 0,
    duplicate_group_id INTEGER REFERENCES duplicate_groups(id),
    duplicate_count INTEGER NOT NULL DEFAULT 0,
    matching_ids TEXT NOT NULL DEFAULT '[]',
    summary TEXT NOT NULL DEFAULT '',
    explanation TEXT NOT NULL DEFAULT '',
    is_escalated INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    due_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS assignments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    petition_id INTEGER NOT NULL REFERENCES petitions(id) ON DELETE CASCADE,
    department_id INTEGER NOT NULL REFERENCES departments(id),
    assigned_to TEXT NOT NULL,
    assigned_by TEXT NOT NULL,
    notes TEXT NOT NULL DEFAULT '',
    assigned_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS status_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    petition_id INTEGER NOT NULL REFERENCES petitions(id) ON DELETE CASCADE,
    old_status TEXT NOT NULL,
    new_status TEXT NOT NULL,
    changed_by TEXT NOT NULL,
    note TEXT NOT NULL DEFAULT '',
    changed_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS ai_predictions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    petition_id INTEGER NOT NULL REFERENCES petitions(id) ON DELETE CASCADE,
    predicted_department TEXT NOT NULL,
    predicted_urgency TEXT NOT NULL,
    confidence REAL NOT NULL,
    summary TEXT NOT NULL,
    explanation TEXT NOT NULL,
    language_detected TEXT NOT NULL,
    model_pipeline TEXT NOT NULL,
    human_review_required INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS audit_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    petition_id INTEGER REFERENCES petitions(id) ON DELETE SET NULL,
    actor_role TEXT NOT NULL,
    actor_name TEXT NOT NULL,
    action_type TEXT NOT NULL,
    previous_value TEXT NOT NULL DEFAULT '',
    new_value TEXT NOT NULL DEFAULT '',
    details TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_petitions_tracking ON petitions(tracking_id);
CREATE INDEX IF NOT EXISTS idx_petitions_dept ON petitions(department_id);
CREATE INDEX IF NOT EXISTS idx_petitions_urgency ON petitions(urgency);
CREATE INDEX IF NOT EXISTS idx_petitions_location ON petitions(location_id);
CREATE INDEX IF NOT EXISTS idx_petitions_status ON petitions(status);
"""

_DEPARTMENT_META = {
    "Water Supply": (24, "Water Distribution Engineer"),
    "Electricity": (12, "TANGEDCO Junior Engineer"),
    "Roads and Transportation": (72, "Highways & Roads Inspector"),
    "Sanitation": (36, "Sanitary Officer"),
    "Public Health": (24, "Municipal Health Officer"),
    "Public Safety": (6, "Emergency Safety Officer"),
    "Municipal Administration": (96, "Zonal Administrative Officer"),
    "Other": (72, "General Grievance Officer"),
}


def get_connection(db_path: Optional[Path] = None) -> sqlite3.Connection:
    path = Path(db_path or cfg.DATABASE_PATH)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


@contextmanager
def db_session(db_path: Optional[Path] = None) -> Iterator[sqlite3.Connection]:
    conn = get_connection(db_path)
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db(db_path: Optional[Path] = None) -> None:
    """Create all tables and populate canonical departments & locations."""
    with db_session(db_path) as conn:
        conn.executescript(SCHEMA_SQL)

        for dept in DEPARTMENTS:
            sla, officer = _DEPARTMENT_META[dept]
            conn.execute(
                """
                INSERT OR IGNORE INTO departments (name, sla_hours, officer_title)
                VALUES (?, ?, ?)
                """,
                (dept, sla, officer),
            )

        for loc in LOCATIONS_CATALOG:
            conn.execute(
                """
                INSERT OR IGNORE INTO locations (name, zone, lat, lng, svg_x, svg_y)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (loc["name"], loc["zone"], loc["lat"], loc["lng"], loc["svg_x"], loc["svg_y"]),
            )
