# database.py
import sqlite3
from pathlib import Path
import json
from typing import List, Optional, Dict, Any

DB_PATH = Path(__file__).resolve().parent / "app.db"
print(f"[database] DB_PATH = {DB_PATH}")


def get_conn() -> sqlite3.Connection:
    """Return a new sqlite3 connection."""
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    """Initialize the database and create required tables if they do not exist."""
    with get_conn() as conn:
        conn.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            email TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            full_name TEXT,
            created_at TEXT DEFAULT (datetime('now'))
        );
        """)
        conn.execute("""
        CREATE TABLE IF NOT EXISTS profiles (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER UNIQUE NOT NULL,
            age_group TEXT,
            language TEXT,
            wellness_goals TEXT,
            updated_at TEXT DEFAULT (datetime('now')),
            FOREIGN KEY(user_id) REFERENCES users(id)
        );
        """)
        conn.execute("""
        CREATE TABLE IF NOT EXISTS chat_history (
         id INTEGER PRIMARY KEY AUTOINCREMENT,
         user_email TEXT NOT NULL,
         user_message TEXT NOT NULL,
         bot_response TEXT NOT NULL,
         intent TEXT,
         entities TEXT,
         metadata TEXT,
         language TEXT DEFAULT 'en',
         kb_key TEXT,
         created_at TEXT DEFAULT (datetime('now'))
        );
        """)


def migrate_chat_history():
    """Add language and kb_key columns to chat_history if they do not exist."""
    conn = get_conn()
    with conn:
        # Check existing columns
        cur = conn.execute("PRAGMA table_info(chat_history);")
        columns = [row["name"] for row in cur.fetchall()]

        if "language" not in columns:
            conn.execute("ALTER TABLE chat_history ADD COLUMN language TEXT DEFAULT 'en';")
            print("[migration] Added 'language' column to chat_history.")

        if "kb_key" not in columns:
            conn.execute("ALTER TABLE chat_history ADD COLUMN kb_key TEXT;")
            print("[migration] Added 'kb_key' column to chat_history.")
    conn.close()


def _row_to_dict(row: sqlite3.Row) -> Dict[str, Any]:
    return {k: row[k] for k in row.keys()} if row else {}


def _parse_metadata(meta: Optional[str]) -> Optional[Dict[str, Any]]:
    if not meta:
        return None
    try:
        return json.loads(meta)
    except Exception:
        return {"raw": meta}


def save_chat(
    user_message: str,
    bot_response: str,
    user_email: Optional[str] = None,
    metadata: Optional[Dict] = None,
    language: str = "en",
    kb_key: Optional[str] = None
) -> int:
    """Save a conversation turn and return inserted row ID."""
    meta_json = json.dumps(metadata, ensure_ascii=False) if metadata else None
    with get_conn() as conn:
        cur = conn.execute(
            """
            INSERT INTO chat_history (user_email, user_message, bot_response, metadata, language, kb_key)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (user_email, user_message, bot_response, meta_json, language, kb_key),
        )
        return cur.lastrowid


def get_chat_history(
    limit: int = 100,
    user_email: Optional[str] = None,
    since: Optional[str] = None
) -> List[Dict[str, Any]]:
    """Fetch recent chat history (newest first)."""
    sql = "SELECT id, user_email, user_message, bot_response, metadata, language, kb_key, created_at FROM chat_history"
    params: List[Any] = []
    clauses: List[str] = []

    if user_email is not None:
        clauses.append("user_email = ?")
        params.append(user_email)
    if since is not None:
        clauses.append("created_at >= ?")
        params.append(since)

    if clauses:
        sql += " WHERE " + " AND ".join(clauses)

    sql += " ORDER BY id DESC LIMIT ?"
    params.append(limit)

    with get_conn() as conn:
        cur = conn.execute(sql, tuple(params))
        rows = cur.fetchall()

    results: List[Dict[str, Any]] = []
    for r in rows:
        d = _row_to_dict(r)
        d["metadata"] = _parse_metadata(d.get("metadata"))
        results.append(d)
    return results


def get_chat_by_id(chat_id: int) -> Dict[str, Any]:
    with get_conn() as conn:
        cur = conn.execute("SELECT * FROM chat_history WHERE id = ?", (chat_id,))
        row = cur.fetchone()
    d = _row_to_dict(row)
    d["metadata"] = _parse_metadata(d.get("metadata"))
    return d


def clear_chat_history(user_email: Optional[str] = None) -> int:
    with get_conn() as conn:
        if user_email is None:
            cur = conn.execute("DELETE FROM chat_history")
        else:
            cur = conn.execute("DELETE FROM chat_history WHERE user_email = ?", (user_email,))
        return cur.rowcount


if __name__ == "__main__":
    init_db()
    migrate_chat_history()
    print("[database] Initialized DB and applied migrations.")
