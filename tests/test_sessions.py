import hashlib
import io

import mongomock
from fastapi.testclient import TestClient
from PIL import Image

from app import database, main
from app.auth import create_account
from app.main import app
from app.services import image_validation


def png_bytes(color):
    stream = io.BytesIO()
    Image.new("RGB", (12, 9), color).save(stream, format="PNG")
    return stream.getvalue()


def _configure_test_database(tmp_path, monkeypatch):
    data_dir = tmp_path / "data"
    data_dir.mkdir()
    monkeypatch.setattr(database, "_client", mongomock.MongoClient())
    monkeypatch.setattr(main, "STORAGE_DIR", data_dir)
    monkeypatch.setattr(main, "ORIGINALS_DIR", data_dir / "originals")
    monkeypatch.setattr(main, "THUMBNAILS_DIR", data_dir / "thumbnails")
    monkeypatch.setattr(main, "COMPARISONS_DIR", data_dir / "comparisons")
    monkeypatch.setattr(image_validation, "ORIGINALS_DIR", data_dir / "originals")
    monkeypatch.setattr(image_validation, "THUMBNAILS_DIR", data_dir / "thumbnails")
    return data_dir


def test_create_session_upload_multiple_and_record_hashes(tmp_path, monkeypatch):
    data_dir = _configure_test_database(tmp_path, monkeypatch)
    create_account("test-user", "test-password-123")

    with TestClient(app) as client:
        assert client.post(
            "/api/auth/login",
            json={"username": "test-user", "password": "test-password-123"},
        ).status_code == 200
        created = client.post("/api/sessions", json={"name": "Evidence set"})
        assert created.status_code == 201
        session_id = created.json()["id"]
        first, second = png_bytes("red"), png_bytes("blue")
        response = client.post(f"/api/sessions/{session_id}/images", files=[
            ("files", ("first.png", first, "image/png")),
            ("files", ("second.png", second, "image/png")),
        ])
        assert response.status_code == 201
        records = response.json()
        assert len(records) == 2
        assert records[0]["sha256"] == hashlib.sha256(first).hexdigest()
        assert records[0]["width"] == 12 and records[0]["height"] == 9
        assert (data_dir / "originals" / f'{records[0]["id"]}.png').read_bytes() == first
        assert (data_dir / "thumbnails" / f'{records[0]["id"]}.jpg').is_file()
        sessions = client.get("/api/sessions").json()
        assert sessions[0]["id"] == session_id
        images = client.get(f"/api/sessions/{session_id}/images").json()
        assert len(images) == 2
        audit = client.get(f"/api/sessions/{session_id}/audit").json()
        assert audit["hash_chain_valid"] is True
        assert [event["event_type"] for event in audit["events"]] == [
            "session_created",
            "image_uploaded",
            "image_uploaded",
        ]


def test_rejects_non_image_upload(tmp_path, monkeypatch):
    _configure_test_database(tmp_path, monkeypatch)
    create_account("test-user", "test-password-123")
    with TestClient(app) as client:
        assert client.post(
            "/api/auth/login",
            json={"username": "test-user", "password": "test-password-123"},
        ).status_code == 200
        session_id = client.post("/api/sessions", json={"name": "Invalid"}).json()["id"]
        response = client.post(f"/api/sessions/{session_id}/images",
                               files=[("files", ("fake.png", b"not an image", "image/png"))])
        assert response.status_code == 400


def test_users_cannot_read_or_change_another_users_session(tmp_path, monkeypatch):
    _configure_test_database(tmp_path, monkeypatch)
    create_account("owner-user", "owner-password-123")
    create_account("other-user", "other-password-123")
    create_account("admin-user", "admin-password-123", role="admin")

    with TestClient(app) as client:
        owner_login = client.post(
            "/api/auth/login",
            json={"username": "owner-user", "password": "owner-password-123"},
        )
        assert owner_login.status_code == 200
        session_id = client.post(
            "/api/sessions",
            json={"name": "Private case"},
        ).json()["id"]
        upload = client.post(
            f"/api/sessions/{session_id}/images",
            files=[("files", ("private.png", png_bytes("red"), "image/png"))],
        )
        assert upload.status_code == 201
        image_id = upload.json()[0]["id"]
        comparison_id = "1f3b7d95-5b58-4e16-a4cf-aeaa1646705a"
        main.COMPARISONS_DIR.mkdir()
        (main.COMPARISONS_DIR / f"{comparison_id}.png").write_bytes(png_bytes("blue"))
        database.get_database().comparison_results.insert_one({
            "id": comparison_id,
            "session_id": session_id,
            "owner_id": "owner-user",
        })
        legacy_session_id = "legacy-session"
        database.get_database().analysis_sessions.insert_one({
            "id": legacy_session_id,
            "name": "Legacy case",
            "created_at": "2025-01-01T00:00:00+00:00",
            "module_key": "manipulation",
        })

        client.cookies.clear()
        other_login = client.post(
            "/api/auth/login",
            json={"username": "other-user", "password": "other-password-123"},
        )
        assert other_login.status_code == 200
        assert client.get("/api/sessions").json() == []
        assert client.get(f"/api/sessions/{session_id}/images").status_code == 404
        assert client.get(f"/api/sessions/{session_id}/audit").status_code == 404
        assert client.delete(f"/api/sessions/{session_id}").status_code == 404
        assert client.get(f"/api/images/{image_id}/thumbnail").status_code == 404
        assert client.delete(f"/api/images/{image_id}").status_code == 404
        assert client.get(
            f"/api/comparisons/{comparison_id}/difference"
        ).status_code == 404

        client.cookies.clear()
        admin_login = client.post(
            "/api/auth/login",
            json={"username": "admin-user", "password": "admin-password-123"},
        )
        assert admin_login.status_code == 200
        admin_sessions = client.get("/api/sessions").json()
        assert {item["id"] for item in admin_sessions} == {session_id, legacy_session_id}
        assert client.get(f"/api/sessions/{session_id}/images").status_code == 200
        assert client.get(f"/api/sessions/{legacy_session_id}/images").json() == []
        assert client.get(
            f"/api/comparisons/{comparison_id}/difference"
        ).status_code == 200


def test_health_check_is_public_and_pings_database(tmp_path, monkeypatch):
    _configure_test_database(tmp_path, monkeypatch)

    with TestClient(app) as client:
        response = client.get("/healthz")
        assert response.status_code == 200
        assert response.json() == {"status": "ok"}


def test_login_cookie_can_be_marked_secure(tmp_path, monkeypatch):
    _configure_test_database(tmp_path, monkeypatch)
    monkeypatch.setattr(main, "SESSION_COOKIE_SECURE", True)
    create_account("secure-user", "secure-password-123")

    with TestClient(app) as client:
        response = client.post(
            "/api/auth/login",
            json={"username": "secure-user", "password": "secure-password-123"},
        )
        assert response.status_code == 200
        assert "secure" in response.headers["set-cookie"].lower()
