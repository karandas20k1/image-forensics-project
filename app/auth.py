"""Small SQLite-backed account and browser-session helpers for the local app."""

from __future__ import annotations

import hashlib
import hmac
import secrets
import sqlite3
from datetime import datetime, timedelta, timezone


SESSION_COOKIE = "image_forensics_session"
SESSION_HOURS = 12
PASSWORD_ITERATIONS = 310_000


def hash_password(password: str, salt: bytes | None = None) -> str:
    salt = salt or secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, PASSWORD_ITERATIONS)
    return f"pbkdf2_sha256${PASSWORD_ITERATIONS}${salt.hex()}${digest.hex()}"


def verify_password(password: str, encoded: str) -> bool:
    try:
        algorithm, rounds, salt_hex, expected = encoded.split("$", 3)
        if algorithm != "pbkdf2_sha256":
            return False
        actual = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), bytes.fromhex(salt_hex), int(rounds)).hex()
        return hmac.compare_digest(actual, expected)
    except (ValueError, TypeError):
        return False


def create_account(database_path, username: str, password: str, role: str = "user") -> None:
    if role not in {"user", "admin"}:
        raise ValueError("Role must be user or admin.")
    with sqlite3.connect(database_path) as database:
        database.execute(
            "INSERT INTO accounts (username, password_hash, role, created_at) VALUES (?, ?, ?, ?)",
            (username.casefold(), hash_password(password), role, datetime.now(timezone.utc).isoformat()),
        )


def new_session(database_path, username: str) -> str:
    token = secrets.token_urlsafe(36)
    token_hash = hashlib.sha256(token.encode("ascii")).hexdigest()
    expires = (datetime.now(timezone.utc) + timedelta(hours=SESSION_HOURS)).isoformat()
    with sqlite3.connect(database_path) as database:
        database.execute("DELETE FROM account_sessions WHERE expires_at < ?", (datetime.now(timezone.utc).isoformat(),))
        database.execute(
            "INSERT INTO account_sessions (token_hash, username, expires_at) VALUES (?, ?, ?)",
            (token_hash, username, expires),
        )
    return token


def get_account_for_token(database_path, token: str | None):
    if not token:
        return None
    token_hash = hashlib.sha256(token.encode("ascii", errors="ignore")).hexdigest()
    with sqlite3.connect(database_path) as database:
        database.row_factory = sqlite3.Row
        row = database.execute(
            "SELECT a.username, a.role FROM account_sessions s JOIN accounts a USING (username) "
            "WHERE s.token_hash = ? AND s.expires_at >= ?",
            (token_hash, datetime.now(timezone.utc).isoformat()),
        ).fetchone()
    return dict(row) if row else None


def delete_session(database_path, token: str | None) -> None:
    if not token:
        return
    token_hash = hashlib.sha256(token.encode("ascii", errors="ignore")).hexdigest()
    with sqlite3.connect(database_path) as database:
        database.execute("DELETE FROM account_sessions WHERE token_hash = ?", (token_hash,))
