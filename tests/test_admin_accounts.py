import mongomock
from fastapi.testclient import TestClient

from app import database
from app import main
from app.auth import create_account, verify_password


def test_admin_can_create_admin_accounts_but_regular_users_cannot(tmp_path, monkeypatch):
    monkeypatch.setattr(database, "_client", mongomock.MongoClient())

    with TestClient(main.app) as client:
        create_account("primary-admin", "primary-password-123", role="admin")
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

        db = database.get_database()
        row = db.accounts.find_one({"username": "new-admin"})
        audit = db.audit_events.find_one({"event_type": "administrator_account_created"})
        assert row["role"] == "admin"
        assert row["password_hash"] != "new-admin-password-123"
        assert verify_password("new-admin-password-123", row["password_hash"])
        assert audit["actor"] == "primary-admin"
        assert "new-admin-password-123" not in str(audit["details"])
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

        create_account("regular-user", "regular-password-123", role="user")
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
