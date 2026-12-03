import sqlite3

from fastapi.testclient import TestClient

from app import main
from app.auth import create_account, verify_password


def test_admin_can_create_admin_accounts_but_regular_users_cannot(tmp_path, monkeypatch):
    database_path = tmp_path / "forensics.sqlite3"
    monkeypatch.setattr(main, "DATABASE_PATH", database_path)

    with TestClient(main.app) as client:
        create_account(database_path, "primary-admin", "primary-password-123", role="admin")
        login = client.post(
            "/api/auth/login",
            json={"username": "primary-admin", "password": "primary-password-123"},
        )
        assert login.status_code == 200
        admin_page = client.get("/admin")
        assert admin_page.status_code == 200
        assert 'id="administrators"' in admin_page.text
        assert 'id="review"' not in admin_page.text
        assert 'id="service-health"' not in admin_page.text

        created = client.post(
            "/api/admin/accounts",
            json={"username": "  New-Admin  ", "password": "new-admin-password-123"},
        )
        assert created.status_code == 201
        assert created.json() == {"created": True, "username": "new-admin"}
        assert "new-admin-password-123" not in created.text

        with sqlite3.connect(database_path) as database:
            row = database.execute(
                "SELECT password_hash, role FROM accounts WHERE username = ?",
                ("new-admin",),
            ).fetchone()
            audit = database.execute(
                "SELECT event_type, actor, details_json FROM audit_events"
            ).fetchone()
        assert row[1] == "admin"
        assert row[0] != "new-admin-password-123"
        assert verify_password("new-admin-password-123", row[0])
        assert audit[0] == "administrator_account_created"
        assert audit[1] == "primary-admin"
        assert "new-admin-password-123" not in audit[2]
        overview = client.get("/api/admin/overview").json()
        assert overview["stats"]["audit_events"] == 1
        assert "pending_reviews" not in overview["stats"]
        assert "services" not in overview

        duplicate = client.post(
            "/api/admin/accounts",
            json={"username": "NEW-ADMIN", "password": "another-password-123"},
        )
        assert duplicate.status_code == 409

        short_password = client.post(
            "/api/admin/accounts",
            json={"username": "second-admin", "password": "short"},
        )
        assert short_password.status_code == 400

        create_account(database_path, "regular-user", "regular-password-123", role="user")
        user_login = client.post(
            "/api/auth/login",
            json={"username": "regular-user", "password": "regular-password-123"},
        )
        assert user_login.status_code == 200
        forbidden = client.post(
            "/api/admin/accounts",
            json={"username": "blocked-admin", "password": "another-password-123"},
        )
        assert forbidden.status_code == 403
