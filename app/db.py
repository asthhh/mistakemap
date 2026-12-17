"""SQLite storage. One table: every row is one mistake and its review schedule."""

import os
import sqlite3
from contextlib import contextmanager

SCHEMA = """
CREATE TABLE IF NOT EXISTS mistakes (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    student_id     TEXT    NOT NULL,
    created_at     TEXT    NOT NULL,
    section        TEXT    NOT NULL,
    domain         TEXT    NOT NULL,
    question       TEXT    NOT NULL,
    my_answer      TEXT    NOT NULL,
    correct_answer TEXT    NOT NULL,
    time_spent_sec INTEGER,
    confidence     TEXT,
    error_type     TEXT    NOT NULL,
    explanation    TEXT    NOT NULL,
    tip            TEXT    NOT NULL,
    classified_by  TEXT    NOT NULL,
    stage          INTEGER NOT NULL DEFAULT 0,
    due_date       TEXT,
    mastered       INTEGER NOT NULL DEFAULT 0,
    reviews        INTEGER NOT NULL DEFAULT 0,
    lapses         INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_mistakes_student_due ON mistakes (student_id, mastered, due_date);
"""


def db_path() -> str:
    return os.environ.get("MISTAKEMAP_DB", "mistakemap.db")


def init_db() -> None:
    with connect() as conn:
        conn.executescript(SCHEMA)


@contextmanager
def connect():
    conn = sqlite3.connect(db_path())
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()
