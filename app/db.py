"""SQLite database initialization for QMS measurements, wafer dies, and 8D reports."""

import sqlite3
from pathlib import Path
from app.config import settings


SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS spc_measurements (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    eqp_id TEXT NOT NULL,
    param_name TEXT NOT NULL,
    subgroup_id INTEGER NOT NULL,
    sample_idx INTEGER NOT NULL,
    measured_value REAL NOT NULL,
    lsl REAL NOT NULL,
    usl REAL NOT NULL,
    target REAL NOT NULL,
    timestamp TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS wafer_dies (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    wafer_id TEXT NOT NULL,
    lot_id TEXT NOT NULL,
    eqp_id TEXT NOT NULL,
    chamber_id TEXT NOT NULL,
    shift TEXT NOT NULL,
    x INTEGER NOT NULL,
    y INTEGER NOT NULL,
    bin_code INTEGER NOT NULL,
    is_pass INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS reports_8d (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    eqp_id TEXT NOT NULL,
    wafer_id TEXT,
    status TEXT NOT NULL,  -- DRAFT | ENGINEER_REVIEWED | APPROVED
    hallucination_check TEXT NOT NULL,
    evidence_json TEXT NOT NULL,
    report_json TEXT NOT NULL,
    approved_by TEXT,
    final_root_cause TEXT,
    created_at TEXT NOT NULL,
    approved_at TEXT
);
"""


def get_connection(db_path: Path | None = None) -> sqlite3.Connection:
    target = db_path or settings.resolved_db_path
    target.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(target))
    conn.row_factory = sqlite3.Row
    return conn


def init_db(db_path: Path | None = None) -> Path:
    target = db_path or settings.resolved_db_path
    conn = get_connection(target)
    try:
        conn.executescript(SCHEMA_SQL)
        conn.commit()
    finally:
        conn.close()
    return target
