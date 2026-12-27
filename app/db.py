"""Storage. SQLite by default; PostgreSQL + pgvector when DATABASE_URL is set.

The rest of the app writes SQL with '?' placeholders, so one code path serves both.
"""
import sqlite3
from contextlib import contextmanager

import numpy as np

from . import config

SQLITE_SCHEMA = """
CREATE TABLE IF NOT EXISTS users(
  id INTEGER PRIMARY KEY, email TEXT UNIQUE NOT NULL, password_hash TEXT NOT NULL,
  created_at TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS policies(
  id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  filename TEXT NOT NULL, path TEXT NOT NULL, pages INTEGER NOT NULL DEFAULT 0,
  embedder TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'processing', error TEXT,
  uploaded_at TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS chunks(
  id INTEGER PRIMARY KEY, policy_id INTEGER NOT NULL REFERENCES policies(id) ON DELETE CASCADE,
  page INTEGER NOT NULL, section TEXT, text TEXT NOT NULL, embedding BLOB NOT NULL);
CREATE INDEX IF NOT EXISTS idx_chunks_policy ON chunks(policy_id);
CREATE VIRTUAL TABLE IF NOT EXISTS chunks_fts USING fts5(text, content='chunks', content_rowid='id', tokenize='porter');
CREATE TRIGGER IF NOT EXISTS chunks_ai AFTER INSERT ON chunks BEGIN
  INSERT INTO chunks_fts(rowid, text) VALUES (new.id, new.text); END;
CREATE TRIGGER IF NOT EXISTS chunks_ad AFTER DELETE ON chunks BEGIN
  INSERT INTO chunks_fts(chunks_fts, rowid, text) VALUES ('delete', old.id, old.text); END;
CREATE TABLE IF NOT EXISTS messages(
  id INTEGER PRIMARY KEY, policy_id INTEGER NOT NULL REFERENCES policies(id) ON DELETE CASCADE,
  role TEXT NOT NULL, content TEXT NOT NULL, latency_ms INTEGER, rating INTEGER,
  created_at TEXT DEFAULT CURRENT_TIMESTAMP);
"""

POSTGRES_SCHEMA = """
CREATE EXTENSION IF NOT EXISTS vector;
CREATE TABLE IF NOT EXISTS users(
  id SERIAL PRIMARY KEY, email TEXT UNIQUE NOT NULL, password_hash TEXT NOT NULL,
  created_at TIMESTAMPTZ DEFAULT now());
CREATE TABLE IF NOT EXISTS policies(
  id SERIAL PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  filename TEXT NOT NULL, path TEXT NOT NULL, pages INTEGER NOT NULL DEFAULT 0,
  embedder TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'processing', error TEXT,
  uploaded_at TIMESTAMPTZ DEFAULT now());
CREATE TABLE IF NOT EXISTS chunks(
  id SERIAL PRIMARY KEY, policy_id INTEGER NOT NULL REFERENCES policies(id) ON DELETE CASCADE,
  page INTEGER NOT NULL, section TEXT, text TEXT NOT NULL, embedding vector(768) NOT NULL,
  tsv tsvector GENERATED ALWAYS AS (to_tsvector('english', text)) STORED);
CREATE INDEX IF NOT EXISTS idx_chunks_policy ON chunks(policy_id);
CREATE INDEX IF NOT EXISTS idx_chunks_tsv ON chunks USING gin(tsv);
CREATE TABLE IF NOT EXISTS messages(
  id SERIAL PRIMARY KEY, policy_id INTEGER NOT NULL REFERENCES policies(id) ON DELETE CASCADE,
  role TEXT NOT NULL, content TEXT NOT NULL, latency_ms INTEGER, rating INTEGER,
  created_at TIMESTAMPTZ DEFAULT now());
"""


def is_postgres() -> bool:
    return config.DATABASE_URL.startswith("postgres")


class Connection:
    def __init__(self, raw):
        self.raw = raw

    def execute(self, sql: str, params: tuple = ()):
        if is_postgres():
            return self.raw.execute(sql.replace("?", "%s"), params)
        return self.raw.execute(sql, params)


@contextmanager
def connect():
    if is_postgres():
        import psycopg
        from psycopg.rows import dict_row
        raw = psycopg.connect(config.DATABASE_URL, row_factory=dict_row)
    else:
        raw = sqlite3.connect(config.DB_PATH, timeout=15)
        raw.row_factory = sqlite3.Row
        raw.execute("PRAGMA foreign_keys = ON")
        raw.execute("PRAGMA recursive_triggers = ON")
    try:
        yield Connection(raw)
        raw.commit()
    finally:
        raw.close()  # uncommitted work is rolled back


def vector(values: np.ndarray):
    """Encode an embedding for the active database."""
    if is_postgres():
        return "[" + ",".join(f"{v:.7f}" for v in values) + "]"
    return values.astype(np.float32).tobytes()


def init() -> None:
    with connect() as con:
        if is_postgres():
            for statement in POSTGRES_SCHEMA.split(";"):
                if statement.strip():
                    con.execute(statement)
        else:
            con.raw.executescript(SQLITE_SCHEMA)
        # an upload that was running when the server stopped can never finish
        con.execute("UPDATE policies SET status='failed', error='Interrupted. Please upload again.' "
                    "WHERE status='processing'")
