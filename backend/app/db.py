"""SQLite database schema, connection helper, and startup migrations."""

import sqlite3
from collections.abc import Generator
from pathlib import Path

from backend.app.config import get_settings

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS repos (
    id TEXT PRIMARY KEY,
    source_type TEXT NOT NULL CHECK (source_type IN ('github', 'sample')),
    url TEXT,
    name TEXT NOT NULL,
    file_count INTEGER NOT NULL DEFAULT 0,
    total_bytes INTEGER NOT NULL DEFAULT 0,
    skipped_files_json TEXT NOT NULL DEFAULT '[]',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS files (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    repo_id TEXT NOT NULL,
    path TEXT NOT NULL,
    content TEXT NOT NULL,
    line_count INTEGER NOT NULL,
    sha256 TEXT NOT NULL,
    FOREIGN KEY (repo_id) REFERENCES repos(id) ON DELETE CASCADE,
    UNIQUE (repo_id, path)
);

CREATE TABLE IF NOT EXISTS symbols (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    repo_id TEXT NOT NULL,
    file_path TEXT NOT NULL,
    symbol_name TEXT NOT NULL,
    symbol_type TEXT NOT NULL CHECK (symbol_type IN ('function', 'async_function', 'class', 'import', 'decorator')),
    start_line INTEGER NOT NULL,
    end_line INTEGER NOT NULL,
    decorators_json TEXT NOT NULL DEFAULT '[]',
    imports_json TEXT NOT NULL DEFAULT '[]',
    code_excerpt TEXT NOT NULL DEFAULT '',
    has_try_finally INTEGER NOT NULL DEFAULT 0,
    has_await INTEGER NOT NULL DEFAULT 0,
    FOREIGN KEY (repo_id) REFERENCES repos(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS sessions (
    id TEXT PRIMARY KEY,
    repo_id TEXT NOT NULL,
    claimed_skills_json TEXT NOT NULL,
    mode TEXT NOT NULL CHECK (mode IN ('local_ollama', 'api')),
    model_name TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('created', 'in_progress', 'completed')),
    started_at TEXT NOT NULL,
    completed_at TEXT,
    FOREIGN KEY (repo_id) REFERENCES repos(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS session_skills (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id TEXT NOT NULL,
    skill_name TEXT NOT NULL,
    repo_evidence TEXT NOT NULL CHECK (repo_evidence IN ('FOUND', 'PARTIAL', 'NOT FOUND')),
    evidence_symbols_json TEXT NOT NULL DEFAULT '[]',
    understanding TEXT NOT NULL CHECK (understanding IN ('DEMONSTRATED', 'PARTIAL', 'NEEDS VERIFICATION', 'NOT ASSESSED')),
    summary TEXT NOT NULL DEFAULT '',
    next_step TEXT NOT NULL DEFAULT '',
    FOREIGN KEY (session_id) REFERENCES sessions(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS questions (
    id TEXT PRIMARY KEY,
    session_id TEXT NOT NULL,
    skill_name TEXT NOT NULL,
    order_index INTEGER NOT NULL,
    category TEXT NOT NULL CHECK (category IN ('code_flow', 'design_choice', 'planted_bug', 'adaptive_followup')),
    prompt_text TEXT NOT NULL,
    file_path TEXT NOT NULL,
    start_line INTEGER NOT NULL,
    end_line INTEGER NOT NULL,
    original_code TEXT NOT NULL,
    displayed_code TEXT NOT NULL,
    planted_bug_meta_json TEXT,
    time_limit_sec INTEGER NOT NULL DEFAULT 90,
    created_at TEXT NOT NULL,
    FOREIGN KEY (session_id) REFERENCES sessions(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS answers (
    id TEXT PRIMARY KEY,
    question_id TEXT NOT NULL,
    answer_text TEXT NOT NULL,
    selected_lines_json TEXT NOT NULL DEFAULT '[]',
    elapsed_sec REAL NOT NULL DEFAULT 0,
    location_score INTEGER,
    explanation_score INTEGER NOT NULL DEFAULT 0,
    total_score INTEGER NOT NULL DEFAULT 0,
    verdict_label TEXT NOT NULL CHECK (verdict_label IN ('SUPPORTED', 'PARTIALLY_SUPPORTED', 'CONTRADICTED', 'UNSUPPORTED_BY_CODE')),
    citations_json TEXT NOT NULL DEFAULT '[]',
    invalid_citations_json TEXT NOT NULL DEFAULT '[]',
    feedback_text TEXT NOT NULL DEFAULT '',
    raw_model_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL,
    FOREIGN KEY (question_id) REFERENCES questions(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_files_repo ON files(repo_id);
CREATE INDEX IF NOT EXISTS idx_symbols_repo ON symbols(repo_id);
CREATE INDEX IF NOT EXISTS idx_session_skills_session ON session_skills(session_id);
CREATE INDEX IF NOT EXISTS idx_questions_session ON questions(session_id);
CREATE INDEX IF NOT EXISTS idx_answers_question ON answers(question_id);
"""


def get_connection(db_path: str | None = None) -> sqlite3.Connection:
    """Open a SQLite connection with foreign keys enabled and dict-like rows."""
    target = db_path or get_settings().skillproof_db_path
    Path(target).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(target, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def init_db(db_path: str | None = None) -> None:
    """Create tables and indexes idempotently on startup."""
    conn = get_connection(db_path)
    try:
        conn.executescript(SCHEMA_SQL)
        conn.commit()
    finally:
        conn.close()


def get_db() -> Generator[sqlite3.Connection, None, None]:
    """FastAPI dependency yielding a managed SQLite connection."""
    conn = get_connection()
    try:
        yield conn
    finally:
        conn.close()
