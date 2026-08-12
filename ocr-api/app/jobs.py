"""SQLite-backed job store. Small, thread-safe (short-lived connections),
persists across restarts so a crashed worker resumes.
"""
import sqlite3
from datetime import datetime, timezone
from typing import Optional

from . import settings

QUEUED = "queued"
PROCESSING = "processing"
READY = "ready"
FAILED = "failed"

_COLUMNS = (
    "id", "status", "page_count", "processed_pages",
    "error", "workdir", "input_name", "created_at", "updated_at",
)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _conn() -> sqlite3.Connection:
    conn = sqlite3.connect(str(settings.DB_PATH), timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    return conn


def init_db() -> None:
    settings.ensure_dirs()
    with _conn() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS jobs (
                id             TEXT PRIMARY KEY,
                status         TEXT NOT NULL,
                page_count     INTEGER NOT NULL DEFAULT 0,
                processed_pages INTEGER NOT NULL DEFAULT 0,
                error          TEXT,
                workdir        TEXT NOT NULL,
                input_name     TEXT,
                created_at     TEXT NOT NULL,
                updated_at     TEXT NOT NULL
            )
            """
        )


def create_job(job_id: str, workdir: str, input_name: str) -> dict:
    now = _now()
    with _conn() as conn:
        conn.execute(
            "INSERT INTO jobs (id, status, workdir, input_name, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (job_id, QUEUED, workdir, input_name, now, now),
        )
    return get_job(job_id)


def get_job(job_id: str) -> Optional[dict]:
    with _conn() as conn:
        row = conn.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
    return dict(row) if row else None


def update_job(job_id: str, **fields) -> None:
    fields = {k: v for k, v in fields.items() if k in _COLUMNS}
    if not fields:
        return
    fields["updated_at"] = _now()
    cols = ", ".join(f"{k} = ?" for k in fields)
    with _conn() as conn:
        conn.execute(f"UPDATE jobs SET {cols} WHERE id = ?", (*fields.values(), job_id))


def claim_next_queued() -> Optional[dict]:
    """Atomically flip the oldest queued job to processing and return it."""
    with _conn() as conn:
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute(
            "SELECT * FROM jobs WHERE status = ? ORDER BY created_at LIMIT 1",
            (QUEUED,),
        ).fetchone()
        if row is None:
            conn.execute("ROLLBACK")
            return None
        conn.execute(
            "UPDATE jobs SET status = ?, updated_at = ? WHERE id = ?",
            (PROCESSING, _now(), row["id"]),
        )
        conn.execute("COMMIT")
        return dict(row) | {"status": PROCESSING}


def reset_orphaned() -> int:
    """On startup, requeue any job left mid-flight by a crash."""
    with _conn() as conn:
        cur = conn.execute(
            "UPDATE jobs SET status = ?, updated_at = ? WHERE status = ?",
            (QUEUED, _now(), PROCESSING),
        )
        return cur.rowcount
