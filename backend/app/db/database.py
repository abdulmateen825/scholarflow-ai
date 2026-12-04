import sqlite3
import json
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from app.core.config import settings


def initialize_database() -> None:
    settings.database_path.parent.mkdir(parents=True, exist_ok=True)
    with connection() as db:
        db.executescript("""
        CREATE TABLE IF NOT EXISTS assignments (
            id TEXT PRIMARY KEY, title TEXT NOT NULL, description TEXT NOT NULL DEFAULT '',
            course TEXT NOT NULL DEFAULT '', due_date TEXT, status TEXT NOT NULL DEFAULT 'Not started',
            created_at TEXT NOT NULL, attachment_names TEXT NOT NULL DEFAULT '[]', extracted_text TEXT NOT NULL DEFAULT '', external_id TEXT UNIQUE, draft_json TEXT, humanized_draft_json TEXT,
            classroom_course_id TEXT, classroom_coursework_id TEXT, classroom_link TEXT,
            analysis_summary TEXT, analysis_requirements TEXT, analysis_outline TEXT
        );
        CREATE TABLE IF NOT EXISTS memories (
            id TEXT PRIMARY KEY, content TEXT NOT NULL, category TEXT NOT NULL DEFAULT 'general',
            created_at TEXT NOT NULL, updated_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS google_tokens (
            id INTEGER PRIMARY KEY CHECK (id = 1), access_token TEXT NOT NULL, refresh_token TEXT NOT NULL DEFAULT '',
            token_uri TEXT NOT NULL, client_id TEXT NOT NULL, scopes TEXT NOT NULL, expires_at TEXT, profile_name TEXT NOT NULL DEFAULT ''
        );
        """)
        _ensure_columns(db, "assignments", {
            "id": "TEXT NOT NULL DEFAULT ''", "title": "TEXT NOT NULL DEFAULT ''",
            "description": "TEXT NOT NULL DEFAULT ''", "course": "TEXT NOT NULL DEFAULT ''",
            "due_date": "TEXT", "status": "TEXT NOT NULL DEFAULT 'Not started'",
            "created_at": "TEXT NOT NULL DEFAULT ''", "attachment_names": "TEXT NOT NULL DEFAULT '[]'",
            "extracted_text": "TEXT NOT NULL DEFAULT ''", "external_id": "TEXT",
            "draft_json": "TEXT", "humanized_draft_json": "TEXT",
            "classroom_course_id": "TEXT", "classroom_coursework_id": "TEXT", "classroom_link": "TEXT",
            "analysis_summary": "TEXT", "analysis_requirements": "TEXT", "analysis_outline": "TEXT",
        })
        _ensure_columns(db, "memories", {
            "id": "TEXT NOT NULL DEFAULT ''", "content": "TEXT NOT NULL DEFAULT ''",
            "category": "TEXT NOT NULL DEFAULT 'general'", "created_at": "TEXT NOT NULL DEFAULT ''",
            "updated_at": "TEXT NOT NULL DEFAULT ''",
        })
        _ensure_columns(db, "google_tokens", {
            "id": "INTEGER NOT NULL DEFAULT 1", "access_token": "TEXT NOT NULL DEFAULT ''",
            "refresh_token": "TEXT NOT NULL DEFAULT ''", "token_uri": "TEXT NOT NULL DEFAULT 'https://oauth2.googleapis.com/token'",
            "client_id": "TEXT NOT NULL DEFAULT ''", "scopes": "TEXT NOT NULL DEFAULT ''", "expires_at": "TEXT",
            "profile_name": "TEXT NOT NULL DEFAULT ''",
        })
        db.executescript("""
        CREATE INDEX IF NOT EXISTS idx_assignments_created_at ON assignments(created_at DESC);
        CREATE INDEX IF NOT EXISTS idx_memories_updated_at ON memories(updated_at DESC);
        """)
        legacy_store = settings.database_path.parent / "assignments.json"
        existing = db.execute("SELECT COUNT(*) FROM assignments").fetchone()[0]
        if existing == 0 and legacy_store.exists():
            try:
                rows = json.loads(legacy_store.read_text(encoding="utf-8"))
                for item in rows:
                    db.execute("""INSERT OR IGNORE INTO assignments
                        (id,title,description,course,due_date,status,created_at,attachment_names,extracted_text)
                        VALUES(?,?,?,?,?,?,?,?,?)""", (
                        item["id"], item["title"], item.get("description", ""), item.get("course", ""),
                        item.get("due_date"), item.get("status", "Not started"), item["created_at"],
                        json.dumps(item.get("attachment_names", []), ensure_ascii=False), item.get("extracted_text", "")))
            except (OSError, ValueError, KeyError, TypeError):
                # Keep the legacy file intact if it is malformed; new writes use SQLite.
                pass


def _ensure_columns(db: sqlite3.Connection, table: str, definitions: dict[str, str]) -> None:
    columns = {row[1] for row in db.execute(f"PRAGMA table_info({table})").fetchall()}
    for name, definition in definitions.items():
        if name not in columns:
            db.execute(f"ALTER TABLE {table} ADD COLUMN {name} {definition}")


@contextmanager
def connection() -> Iterator[sqlite3.Connection]:
    db = sqlite3.connect(Path(settings.database_path), timeout=10)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys = ON")
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()
