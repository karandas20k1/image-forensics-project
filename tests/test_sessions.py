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
