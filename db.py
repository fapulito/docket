"""
db.py — SQLite schema creation and helpers.
Uses stdlib sqlite3; no ORM.
"""

import sqlite3
import threading
from contextlib import contextmanager
from pathlib import Path

from config import DB_PATH

# Thread-local connection pool keyed by resolved db_path string.
_local = threading.local()


# Single source of truth for the schema. Applied idempotently on every new
# connection so no caller can touch a table before it exists (clean clones).
_SCHEMA = """
    CREATE TABLE IF NOT EXISTS documents (
        id          INTEGER PRIMARY KEY AUTOINCREMENT,
        filename    TEXT    NOT NULL,
        kind        TEXT    NOT NULL,          -- pdf | eml | txt
        sender      TEXT,
        doc_date    TEXT,                      -- ISO-8601 or NULL
        received_at TEXT    NOT NULL,          -- ISO-8601 timestamp
        raw_text    TEXT    NOT NULL,
        summary     TEXT,
        status      TEXT    NOT NULL DEFAULT 'pending'
                             CHECK(status IN ('pending','processed','error'))
    );

    CREATE TABLE IF NOT EXISTS obligations (
        id              INTEGER PRIMARY KEY AUTOINCREMENT,
        document_id     INTEGER NOT NULL REFERENCES documents(id),
        title           TEXT    NOT NULL,
        counterparty    TEXT,
        due_date        TEXT,                  -- ISO-8601 date or NULL
        due_date_raw    TEXT,                  -- verbatim extracted string
        amount          TEXT,
        action_required TEXT,
        source_quote    TEXT    NOT NULL,
        confidence      REAL,
        status          TEXT    NOT NULL DEFAULT 'ok'
                                 CHECK(status IN ('ok','needs_review'))
    );

    CREATE TABLE IF NOT EXISTS api_calls (
        id             INTEGER PRIMARY KEY AUTOINCREMENT,
        ts             TEXT    NOT NULL,       -- ISO-8601 timestamp
        mode           TEXT    NOT NULL,       -- 'fixture' | 'live'
        model          TEXT    NOT NULL,
        purpose        TEXT,
        input_tokens   INTEGER NOT NULL DEFAULT 0,
        output_tokens  INTEGER NOT NULL DEFAULT 0,
        cost_usd       REAL    NOT NULL DEFAULT 0.0,
        prompt_summary TEXT
    );
"""


def _connect(db_path: Path = DB_PATH) -> sqlite3.Connection:
    conn = sqlite3.connect(str(db_path), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    conn.executescript(_SCHEMA)
    conn.commit()
    return conn


@contextmanager
def get_db(db_path: Path = DB_PATH):
    """Yield a sqlite3 connection; commits on success, rolls back on error."""
    key = str(db_path.resolve())
    if not hasattr(_local, "conns"):
        _local.conns = {}
    if key not in _local.conns:
        _local.conns[key] = _connect(db_path)
    conn = _local.conns[key]
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise


def init_db(db_path: Path = DB_PATH) -> None:
    """Create all tables if they do not already exist (idempotent)."""
    conn = _connect(db_path)   # _connect already applies _SCHEMA
    conn.commit()
    conn.close()
