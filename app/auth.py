"""MongoDB-backed account and browser-session helpers."""

from __future__ import annotations

import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone

from app.database import get_database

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


def create_account(username: str, password: str, role: str = "user") -> None:
    if role not in {"user", "admin"}:
        raise ValueError("Role must be user or admin.")
    get_database().accounts.insert_one({
        "username": username.casefold(),
        "password_hash": hash_password(password),
        "role": role,
        "created_at": datetime.now(timezone.utc).isoformat(),
    })


def new_session(username: str) -> str:
    token = secrets.token_urlsafe(36)
    token_hash = hashlib.sha256(token.encode("ascii")).hexdigest()
    expires = datetime.now(timezone.utc) + timedelta(hours=SESSION_HOURS)
    database = get_database()
    database.browser_sessions.delete_many({"expires_at": {"$lt": datetime.now(timezone.utc)}})
    database.browser_sessions.insert_one({
        "token_hash": token_hash,
        "username": username,
        "expires_at": expires,
    })
    return token


def get_account_for_token(token: str | None):
    if not token:
        return None
    token_hash = hashlib.sha256(token.encode("ascii", errors="ignore")).hexdigest()
    database = get_database()
    session = database.browser_sessions.find_one({
        "token_hash": token_hash,
        "expires_at": {"$gte": datetime.now(timezone.utc)},
    })
    if not session:
        return None
    account = database.accounts.find_one(
        {"username": session["username"]},
        {"_id": 0, "username": 1, "role": 1},
    )
    return account


def delete_session(token: str | None) -> None:
    if not token:
        return
    token_hash = hashlib.sha256(token.encode("ascii", errors="ignore")).hexdigest()
    get_database().browser_sessions.delete_one({"token_hash": token_hash})


def set_account_role(username: str, role: str) -> bool:
    result = get_database().accounts.update_one(
        {"username": username.casefold(), "role": {"$ne": role}},
        {"$set": {"role": role}},
    )
    return result.modified_count > 0
