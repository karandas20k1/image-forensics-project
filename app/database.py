"""MongoDB client and collection/index setup."""

import time
from datetime import datetime, timedelta, timezone

from pymongo import MongoClient
from pymongo import ReturnDocument
from pymongo.errors import DuplicateKeyError

from app.settings import MONGODB_DATABASE, MONGODB_URI

_client = (
    MongoClient(
        MONGODB_URI,
        appname="ImageForensicsWorkbench",
        serverSelectionTimeoutMS=5000,
    )
    if MONGODB_URI
    else None
)


def get_database():
    if _client is None:
        raise RuntimeError(
            "MongoDB Atlas is not configured. Set MONGODB_URI in the project .env file."
        )
    return _client[MONGODB_DATABASE]


def initialize_database() -> None:
    if _client is None:
        raise RuntimeError(
            "MongoDB Atlas is not configured. Set MONGODB_URI in the project .env file."
        )
    _client.admin.command("ping")
    database = get_database()
    database.analysis_sessions.create_index("id", unique=True)
    database.images.create_index("id", unique=True)
    database.images.create_index([("session_id", 1), ("uploaded_at", -1)])
    database.comparison_results.create_index("id", unique=True)
    database.comparison_results.create_index("session_id")
    database.accounts.create_index("username", unique=True)
    database.browser_sessions.create_index("token_hash", unique=True)
    database.browser_sessions.create_index("expires_at", expireAfterSeconds=0)
    database.audit_events.create_index("id", unique=True)
    database.audit_events.create_index([("session_id", 1), ("sequence", 1)], unique=True)
    database.audit_events.create_index([("actor", 1), ("occurred_at", -1)])
    database.ocr_review_cases.create_index("id", unique=True)
    database.ocr_review_cases.create_index([("status", 1), ("created_at", -1)])


def close_database() -> None:
    if _client is not None:
        _client.close()


def acquire_audit_lock(session_id: str, owner: str, timeout_seconds: float = 10) -> bool:
    locks = get_database().audit_locks
    now = datetime.now(timezone.utc)
    try:
        locks.update_one(
            {"_id": session_id},
            {"$setOnInsert": {"locked_until": now - timedelta(seconds=1)}},
            upsert=True,
        )
    except DuplicateKeyError:
        pass
    deadline = time.monotonic() + timeout_seconds
    while time.monotonic() < deadline:
        now = datetime.now(timezone.utc)
        lock = locks.find_one_and_update(
            {"_id": session_id, "locked_until": {"$lte": now}},
            {"$set": {"owner": owner, "locked_until": now + timedelta(seconds=30)}},
            return_document=ReturnDocument.AFTER,
        )
        if lock and lock.get("owner") == owner:
            return True
        time.sleep(0.01)
    return False


def release_audit_lock(session_id: str, owner: str) -> None:
    get_database().audit_locks.update_one(
        {"_id": session_id, "owner": owner},
        {"$set": {"locked_until": datetime.now(timezone.utc)}},
    )
