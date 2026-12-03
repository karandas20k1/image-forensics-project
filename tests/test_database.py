import pytest

from app import database


def test_startup_requires_a_mongodb_connection_string(monkeypatch):
    monkeypatch.setattr(database, "_client", None)

    with pytest.raises(RuntimeError, match="MONGODB_URI"):
        database.initialize_database()
