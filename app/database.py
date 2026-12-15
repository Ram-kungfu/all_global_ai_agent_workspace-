"""SQLite connection + schema init + migrations."""
import logging
import sqlite3
from contextlib import contextmanager
from typing import Iterator

from app.config import get_settings

log = logging.getLogger(__name__)

SCHEMA = """
CREATE TABLE IF NOT EXISTS agents (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    purpose TEXT NOT NULL DEFAULT '',
    system_prompt TEXT NOT NULL,
    languages TEXT NOT NULL DEFAULT '["Hindi","English"]',
    rules TEXT NOT NULL DEFAULT '[]',
    escalation TEXT NOT NULL DEFAULT '{}',
    custom_slots TEXT NOT NULL DEFAULT '{}',
    use_rag INTEGER NOT NULL DEFAULT 1,
    active INTEGER NOT NULL DEFAULT 1,
    custom_llm_api_key TEXT NOT NULL DEFAULT '',
    custom_elevenlabs_key TEXT NOT NULL DEFAULT '',
    ivr_digit TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS sessions (
    id TEXT PRIMARY KEY,
    agent_id TEXT NOT NULL,
    channel TEXT NOT NULL DEFAULT 'chat',
    external_id TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    FOREIGN KEY(agent_id) REFERENCES agents(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id TEXT NOT NULL,
    role TEXT NOT NULL,
    content TEXT NOT NULL,
    created_at TEXT NOT NULL,
    FOREIGN KEY(session_id) REFERENCES sessions(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS records (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    agent_id TEXT NOT NULL,
    session_id TEXT,
    caller_name TEXT NOT NULL DEFAULT '',
    phone TEXT NOT NULL DEFAULT '',
    address TEXT NOT NULL DEFAULT '',
    summary TEXT NOT NULL DEFAULT '',
    needs_human INTEGER NOT NULL DEFAULT 0,
    source TEXT NOT NULL DEFAULT 'chat',
    slots_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS knowledge (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    agent_id TEXT NOT NULL,
    doc_id INTEGER,
    title TEXT NOT NULL DEFAULT '',
    content TEXT NOT NULL,
    tags TEXT NOT NULL DEFAULT '',
    embedding BLOB,
    embedding_model TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    FOREIGN KEY(agent_id) REFERENCES agents(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS documents (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    agent_id TEXT NOT NULL,
    filename TEXT NOT NULL,
    file_type TEXT NOT NULL,
    file_size INTEGER NOT NULL DEFAULT 0,
    char_count INTEGER NOT NULL DEFAULT 0,
    chunk_count INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL DEFAULT 'processing',
    error TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    FOREIGN KEY(agent_id) REFERENCES agents(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS webhook_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    channel TEXT NOT NULL,
    status TEXT NOT NULL,
    agent_id TEXT NOT NULL DEFAULT '',
    record_id INTEGER,
    session_id TEXT NOT NULL DEFAULT '',
    payload TEXT NOT NULL DEFAULT '{}',
    error TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS whatsapp_sessions (
    phone TEXT PRIMARY KEY,
    session_id TEXT NOT NULL,
    agent_id TEXT NOT NULL,
    last_message_at TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS call_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    call_sid TEXT NOT NULL UNIQUE,
    session_id TEXT NOT NULL DEFAULT '',
    agent_id TEXT NOT NULL DEFAULT '',
    from_number TEXT NOT NULL DEFAULT '',
    to_number TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'in_progress',
    turn_count INTEGER NOT NULL DEFAULT 0,
    duration_sec INTEGER NOT NULL DEFAULT 0,
    transcript TEXT NOT NULL DEFAULT '',
    recording_url TEXT NOT NULL DEFAULT '',
    error TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    ended_at TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS phone_numbers (
    phone TEXT PRIMARY KEY,
    agent_id TEXT NOT NULL,
    client_name TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    FOREIGN KEY(agent_id) REFERENCES agents(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_phone_numbers_agent ON phone_numbers(agent_id);

CREATE INDEX IF NOT EXISTS idx_messages_session ON messages(session_id);
CREATE INDEX IF NOT EXISTS idx_records_agent ON records(agent_id);
CREATE INDEX IF NOT EXISTS idx_knowledge_agent ON knowledge(agent_id);
CREATE INDEX IF NOT EXISTS idx_knowledge_doc ON knowledge(doc_id);
CREATE INDEX IF NOT EXISTS idx_documents_agent ON documents(agent_id);
CREATE INDEX IF NOT EXISTS idx_webhook_logs_created ON webhook_logs(created_at);
CREATE INDEX IF NOT EXISTS idx_sessions_channel ON sessions(channel);
CREATE INDEX IF NOT EXISTS idx_call_logs_sid ON call_logs(call_sid);
"""


def _column_names(conn: sqlite3.Connection, table: str) -> set[str]:
    return {r["name"] for r in conn.execute(f"PRAGMA table_info({table})").fetchall()}


def _migrate(conn: sqlite3.Connection) -> None:
    cols = _column_names(conn, "agents")
    for col, ddl in [
        ("rules", "ALTER TABLE agents ADD COLUMN rules TEXT NOT NULL DEFAULT '[]'"),
        ("escalation", "ALTER TABLE agents ADD COLUMN escalation TEXT NOT NULL DEFAULT '{}'"),
        ("custom_slots", "ALTER TABLE agents ADD COLUMN custom_slots TEXT NOT NULL DEFAULT '{}'"),
        ("use_rag", "ALTER TABLE agents ADD COLUMN use_rag INTEGER NOT NULL DEFAULT 1"),
        ("custom_llm_api_key", "ALTER TABLE agents ADD COLUMN custom_llm_api_key TEXT NOT NULL DEFAULT ''"),
        ("custom_elevenlabs_key", "ALTER TABLE agents ADD COLUMN custom_elevenlabs_key TEXT NOT NULL DEFAULT ''"),
        ("ivr_digit", "ALTER TABLE agents ADD COLUMN ivr_digit TEXT NOT NULL DEFAULT ''"),
    ]:
        if col not in cols:
            conn.execute(ddl)
            log.info("Migrated: agents.%s added", col)

    cols = _column_names(conn, "records")
    for col, ddl in [
        ("source", "ALTER TABLE records ADD COLUMN source TEXT NOT NULL DEFAULT 'chat'"),
        ("slots_json", "ALTER TABLE records ADD COLUMN slots_json TEXT NOT NULL DEFAULT '{}'"),
    ]:
        if col not in cols:
            conn.execute(ddl)
            log.info("Migrated: records.%s added", col)

    cols = _column_names(conn, "knowledge")
    for col, ddl in [
        ("embedding", "ALTER TABLE knowledge ADD COLUMN embedding BLOB"),
        ("embedding_model", "ALTER TABLE knowledge ADD COLUMN embedding_model TEXT NOT NULL DEFAULT ''"),
        ("doc_id", "ALTER TABLE knowledge ADD COLUMN doc_id INTEGER"),
    ]:
        if col not in cols:
            conn.execute(ddl)
            log.info("Migrated: knowledge.%s added", col)

    cols = _column_names(conn, "sessions")
    for col, ddl in [
        ("channel", "ALTER TABLE sessions ADD COLUMN channel TEXT NOT NULL DEFAULT 'chat'"),
        ("external_id", "ALTER TABLE sessions ADD COLUMN external_id TEXT NOT NULL DEFAULT ''"),
    ]:
        if col not in cols:
            conn.execute(ddl)
            log.info("Migrated: sessions.%s added", col)


def init_db() -> None:
    db_path = get_settings().resolved_db_path()
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        conn.executescript(SCHEMA)
        _migrate(conn)
        conn.commit()
    finally:
        conn.close()
    log.info("Database initialised at %s", db_path)


@contextmanager
def get_conn() -> Iterator[sqlite3.Connection]:
    db_path = get_settings().resolved_db_path()
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
