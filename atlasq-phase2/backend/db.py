"""SQLite storage for users, alert subscriptions, and immutable audit_log."""

from __future__ import annotations

import hashlib
import hmac
import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional

from backend import config

PBKDF2_ITERATIONS = 120_000


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def hash_password(password: str, salt_hex: Optional[str] = None) -> str:
    """Hash password with PBKDF2-SHA256 and a random 16-byte salt."""
    salt = bytes.fromhex(salt_hex) if salt_hex else os.urandom(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, PBKDF2_ITERATIONS)
    return f"pbkdf2_sha256${PBKDF2_ITERATIONS}${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Constant-time PBKDF2-SHA256 password verification."""
    try:
        algo, iters_str, salt_hex, expected_hex = stored_hash.split("$", 3)
        if algo != "pbkdf2_sha256":
            return False
        iters = int(iters_str)
        salt = bytes.fromhex(salt_hex)
        computed = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iters).hex()
        return hmac.compare_digest(computed, expected_hex)
    except (ValueError, TypeError):
        return False


@contextmanager
def get_conn(db_path: Optional[Path] = None) -> Iterator[sqlite3.Connection]:
    path = Path(db_path) if db_path else config.DB_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path), timeout=10.0)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db(db_path: Optional[Path] = None) -> None:
    """Create tables and idempotently seed the 3 hashed demo accounts."""
    with get_conn(db_path) as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT UNIQUE NOT NULL,
                password_hash TEXT NOT NULL,
                role TEXT NOT NULL,
                display_name TEXT NOT NULL,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS subscriptions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT NOT NULL,
                ward_id TEXT NOT NULL,
                channel TEXT NOT NULL,
                language TEXT NOT NULL DEFAULT 'en',
                threshold_mm REAL NOT NULL DEFAULT 100.0,
                active INTEGER NOT NULL DEFAULT 1,
                updated_at TEXT NOT NULL,
                UNIQUE(username, ward_id, channel)
            );

            CREATE TABLE IF NOT EXISTS audit_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                ts_utc TEXT NOT NULL,
                actor TEXT,
                role TEXT,
                action TEXT NOT NULL,
                resource TEXT NOT NULL,
                status_code INTEGER NOT NULL,
                client_ip TEXT,
                detail TEXT
            );
            """
        )

        now = utc_now_iso()
        for username, plain_pw, role, display_name in config.SEED_ACCOUNTS:
            existing = conn.execute(
                "SELECT id FROM users WHERE username = ?", (username,)
            ).fetchone()
            if existing is None:
                conn.execute(
                    """
                    INSERT INTO users (username, password_hash, role, display_name, created_at)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (username, hash_password(plain_pw), role, display_name, now),
                )


def get_user_by_username(username: str, db_path: Optional[Path] = None) -> Optional[Dict[str, Any]]:
    with get_conn(db_path) as conn:
        row = conn.execute(
            "SELECT id, username, password_hash, role, display_name, created_at FROM users WHERE username = ?",
            (username,),
        ).fetchone()
        return dict(row) if row else None


def sanitize_user(user: Dict[str, Any]) -> Dict[str, Any]:
    """Strip sensitive fields before returning user objects via API."""
    return {
        "id": user["id"],
        "username": user["username"],
        "role": user["role"],
        "display_name": user["display_name"],
        "created_at": user["created_at"],
    }


def log_audit(
    action: str,
    resource: str,
    status_code: int,
    actor: Optional[str] = None,
    role: Optional[str] = None,
    client_ip: Optional[str] = None,
    detail: str = "",
    db_path: Optional[Path] = None,
) -> None:
    safe_detail = config.redact_secrets(detail)[:400]
    with get_conn(db_path) as conn:
        conn.execute(
            """
            INSERT INTO audit_log (ts_utc, actor, role, action, resource, status_code, client_ip, detail)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (utc_now_iso(), actor or "anonymous", role or "none", action, resource, int(status_code), client_ip or "unknown", safe_detail),
        )


def fetch_audit_logs(limit: int = 100, db_path: Optional[Path] = None) -> List[Dict[str, Any]]:
    clamped = max(1, min(int(limit), 500))
    with get_conn(db_path) as conn:
        rows = conn.execute(
            """
            SELECT id, ts_utc, actor, role, action, resource, status_code, client_ip, detail
            FROM audit_log
            ORDER BY id DESC
            LIMIT ?
            """,
            (clamped,),
        ).fetchall()
        return [dict(r) for r in rows]


def upsert_subscription(
    username: str,
    ward_id: str,
    channel: str,
    language: str,
    threshold_mm: float,
    active: bool,
    db_path: Optional[Path] = None,
) -> Dict[str, Any]:
    now = utc_now_iso()
    with get_conn(db_path) as conn:
        conn.execute(
            """
            INSERT INTO subscriptions (username, ward_id, channel, language, threshold_mm, active, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(username, ward_id, channel)
            DO UPDATE SET language=excluded.language,
                          threshold_mm=excluded.threshold_mm,
                          active=excluded.active,
                          updated_at=excluded.updated_at
            """,
            (username, ward_id, channel, language, float(threshold_mm), 1 if active else 0, now),
        )
        row = conn.execute(
            "SELECT id, username, ward_id, channel, language, threshold_mm, active, updated_at "
            "FROM subscriptions WHERE username=? AND ward_id=? AND channel=?",
            (username, ward_id, channel),
        ).fetchone()
        return dict(row)


def list_subscriptions(username: Optional[str] = None, db_path: Optional[Path] = None) -> List[Dict[str, Any]]:
    with get_conn(db_path) as conn:
        if username:
            rows = conn.execute(
                "SELECT id, username, ward_id, channel, language, threshold_mm, active, updated_at "
                "FROM subscriptions WHERE username=? ORDER BY updated_at DESC",
                (username,),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT id, username, ward_id, channel, language, threshold_mm, active, updated_at "
                "FROM subscriptions ORDER BY updated_at DESC"
            ).fetchall()
        return [dict(r) for r in rows]
