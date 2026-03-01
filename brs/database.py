"""SQLite connection management and schema creation."""
from __future__ import annotations

import sqlite3
import logging
from pathlib import Path

logger = logging.getLogger(__name__)

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS brs_documents (
    id          TEXT PRIMARY KEY,
    title       TEXT NOT NULL,
    owner       TEXT NOT NULL DEFAULT '',
    status      TEXT NOT NULL DEFAULT 'draft',
    brs_json    TEXT NOT NULL DEFAULT '{}',
    schema_version TEXT NOT NULL DEFAULT '1.0',
    created_at  TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at  TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS messages (
    id          TEXT PRIMARY KEY,
    document_id TEXT NOT NULL REFERENCES brs_documents(id) ON DELETE CASCADE,
    role        TEXT NOT NULL,
    section_key TEXT,
    content     TEXT NOT NULL,
    created_at  TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS review_runs (
    id          TEXT PRIMARY KEY,
    document_id TEXT NOT NULL REFERENCES brs_documents(id) ON DELETE CASCADE,
    started_at  TEXT NOT NULL DEFAULT (datetime('now')),
    completed_at TEXT,
    status      TEXT NOT NULL DEFAULT 'running',
    iteration   INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS agent_results (
    id              TEXT PRIMARY KEY,
    review_run_id   TEXT NOT NULL REFERENCES review_runs(id) ON DELETE CASCADE,
    agent_key       TEXT NOT NULL,
    passed          INTEGER NOT NULL DEFAULT 0,
    score           REAL NOT NULL DEFAULT 0.0,
    output_json     TEXT NOT NULL,
    created_at      TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS issues (
    id              TEXT PRIMARY KEY,
    review_run_id   TEXT NOT NULL REFERENCES review_runs(id) ON DELETE CASCADE,
    document_id     TEXT NOT NULL REFERENCES brs_documents(id) ON DELETE CASCADE,
    severity        TEXT NOT NULL,
    section_key     TEXT,
    message         TEXT NOT NULL,
    suggested_fix   TEXT,
    status          TEXT NOT NULL DEFAULT 'open'
);

CREATE TABLE IF NOT EXISTS questions (
    id              TEXT PRIMARY KEY,
    document_id     TEXT NOT NULL REFERENCES brs_documents(id) ON DELETE CASCADE,
    review_run_id   TEXT REFERENCES review_runs(id) ON DELETE SET NULL,
    section_key     TEXT,
    question        TEXT NOT NULL,
    severity        TEXT NOT NULL DEFAULT 'major',
    status          TEXT NOT NULL DEFAULT 'open',
    answer          TEXT,
    created_at      TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS patches (
    id              TEXT PRIMARY KEY,
    review_run_id   TEXT NOT NULL REFERENCES review_runs(id) ON DELETE CASCADE,
    document_id     TEXT NOT NULL REFERENCES brs_documents(id) ON DELETE CASCADE,
    patch_json      TEXT NOT NULL,
    applied         INTEGER NOT NULL DEFAULT 0,
    applied_at      TEXT,
    created_at      TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS exports (
    id              TEXT PRIMARY KEY,
    document_id     TEXT NOT NULL REFERENCES brs_documents(id) ON DELETE CASCADE,
    export_type     TEXT NOT NULL,
    filepath        TEXT NOT NULL,
    created_at      TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE INDEX IF NOT EXISTS idx_messages_doc     ON messages(document_id);
CREATE INDEX IF NOT EXISTS idx_runs_doc         ON review_runs(document_id);
CREATE INDEX IF NOT EXISTS idx_results_run      ON agent_results(review_run_id);
CREATE INDEX IF NOT EXISTS idx_issues_doc       ON issues(document_id, status);
CREATE INDEX IF NOT EXISTS idx_questions_doc    ON questions(document_id, status);
CREATE INDEX IF NOT EXISTS idx_patches_doc      ON patches(document_id, applied);
CREATE INDEX IF NOT EXISTS idx_exports_doc      ON exports(document_id);
"""


def get_connection(db_path: str) -> sqlite3.Connection:
    """Return a SQLite connection with WAL mode and foreign keys enabled."""
    Path(db_path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


def create_tables(conn: sqlite3.Connection) -> None:
    """Create all tables and indexes if they don't exist."""
    conn.executescript(SCHEMA_SQL)
    conn.commit()
    logger.debug("Database schema initialised.")
