"""
SQLite metadata store. This holds everything that ISN'T embeddings
(those live in Chroma, see vector_store.py): which folders are watched,
which files have been indexed and when, extracted memory facts, and
chat history per agent role.

Opens a fresh connection per call rather than holding one open — sqlite3
connections aren't safe to share across the watcher's background thread
and FastAPI's request threads without this.
"""
import sqlite3
import time
from contextlib import contextmanager

from config import get_settings

SCHEMA = """
CREATE TABLE IF NOT EXISTS watch_folders (
    path TEXT PRIMARY KEY,
    added_at REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS indexed_files (
    path TEXT PRIMARY KEY,
    last_modified REAL NOT NULL,
    last_indexed REAL NOT NULL,
    chunk_count INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS memories (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    category TEXT NOT NULL,
    content TEXT NOT NULL,
    source TEXT,
    created_at REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS chat_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    role_id TEXT NOT NULL,
    speaker TEXT NOT NULL,   -- 'user' or 'assistant'
    content TEXT NOT NULL,
    created_at REAL NOT NULL
);
"""


@contextmanager
def _conn():
    settings = get_settings()
    conn = sqlite3.connect(settings.db_path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")  # lets the watcher thread and API read/write concurrently
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db() -> None:
    with _conn() as conn:
        conn.executescript(SCHEMA)


# ---- watch folders ----

def add_watch_folder(path: str) -> None:
    with _conn() as conn:
        conn.execute(
            "INSERT OR IGNORE INTO watch_folders (path, added_at) VALUES (?, ?)",
            (path, time.time()),
        )


def remove_watch_folder(path: str) -> None:
    with _conn() as conn:
        conn.execute("DELETE FROM watch_folders WHERE path = ?", (path,))


def list_watch_folders() -> list[str]:
    with _conn() as conn:
        rows = conn.execute("SELECT path FROM watch_folders ORDER BY added_at").fetchall()
        return [r["path"] for r in rows]


# ---- indexed files ----

def upsert_indexed_file(path: str, last_modified: float, chunk_count: int) -> None:
    with _conn() as conn:
        conn.execute(
            """
            INSERT INTO indexed_files (path, last_modified, last_indexed, chunk_count)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(path) DO UPDATE SET
                last_modified = excluded.last_modified,
                last_indexed = excluded.last_indexed,
                chunk_count = excluded.chunk_count
            """,
            (path, last_modified, time.time(), chunk_count),
        )


def remove_indexed_file(path: str) -> None:
    with _conn() as conn:
        conn.execute("DELETE FROM indexed_files WHERE path = ?", (path,))


def get_indexed_file(path: str) -> sqlite3.Row | None:
    with _conn() as conn:
        return conn.execute("SELECT * FROM indexed_files WHERE path = ?", (path,)).fetchone()


def list_indexed_files() -> list[sqlite3.Row]:
    with _conn() as conn:
        return conn.execute("SELECT * FROM indexed_files ORDER BY last_indexed DESC").fetchall()


# ---- memories ----

def add_memory(category: str, content: str, source: str | None = None) -> None:
    with _conn() as conn:
        conn.execute(
            "INSERT INTO memories (category, content, source, created_at) VALUES (?, ?, ?, ?)",
            (category, content, source, time.time()),
        )


def list_memories() -> list[sqlite3.Row]:
    with _conn() as conn:
        return conn.execute("SELECT * FROM memories ORDER BY created_at DESC").fetchall()


# ---- chat history ----

def add_chat_message(role_id: str, speaker: str, content: str) -> None:
    with _conn() as conn:
        conn.execute(
            "INSERT INTO chat_history (role_id, speaker, content, created_at) VALUES (?, ?, ?, ?)",
            (role_id, speaker, content, time.time()),
        )


def get_chat_history(role_id: str, limit: int = 20) -> list[sqlite3.Row]:
    with _conn() as conn:
        rows = conn.execute(
            "SELECT * FROM chat_history WHERE role_id = ? ORDER BY created_at DESC, id DESC LIMIT ?",
            (role_id, limit),
        ).fetchall()
        return list(reversed(rows))
