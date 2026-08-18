"""SQLite storage for the shortener, using Python's stdlib sqlite3.

Deliberately no ORM here — this project shows that FastAPI works fine
with plain SQL, and that you don't need SQLAlchemy for a small app.
"""
import os
import sqlite3
from pathlib import Path

DB_PATH = Path(os.getenv("SHORTENER_DB", "shortener.db"))

SCHEMA = """
CREATE TABLE IF NOT EXISTS links (
    code            TEXT PRIMARY KEY,
    url             TEXT NOT NULL,
    created_at      INTEGER NOT NULL,
    expires_at      INTEGER,
    clicks          INTEGER NOT NULL DEFAULT 0,
    last_clicked_at INTEGER
);

CREATE TABLE IF NOT EXISTS clicks (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    code        TEXT NOT NULL,
    clicked_at  INTEGER NOT NULL,
    FOREIGN KEY (code) REFERENCES links(code) ON DELETE CASCADE
);
"""


def get_conn() -> sqlite3.Connection:
    """Open a connection. check_same_thread=False because FastAPI's
    threadpool may use the connection pool across threads."""
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row  # rows behave like dicts
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db() -> None:
    with get_conn() as conn:
        conn.executescript(SCHEMA)
