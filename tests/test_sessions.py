import hashlib
import io

from fastapi.testclient import TestClient
from PIL import Image

from app import database
from app.main import app
from app.services import image_validation


def png_bytes(color):
    stream = io.BytesIO()
    Image.new("RGB", (12, 9), color).save(stream, format="PNG")
    return stream.getvalue()


def test_create_session_upload_multiple_and_record_hashes(tmp_path, monkeypatch):
    data_dir = tmp_path / "data"
    monkeypatch.setattr(database, "DATA_DIR", data_dir)
    monkeypatch.setattr(database, "DB_PATH", data_dir / "test.sqlite3")
    monkeypatch.setattr(image_validation, "ORIGINALS_DIR", data_dir / "originals")
    monkeypatch.setattr(image_validation, "THUMBNAILS_DIR", data_dir / "thumbnails")

    with TestClient(app) as client:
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
        detail = client.get(f"/api/sessions/{session_id}").json()
        assert detail["image_count"] == 2
        assert len(detail["images"]) == 2


def test_rejects_non_image_upload(tmp_path, monkeypatch):
    data_dir = tmp_path / "data"
    monkeypatch.setattr(database, "DATA_DIR", data_dir)
    monkeypatch.setattr(database, "DB_PATH", data_dir / "test.sqlite3")
    monkeypatch.setattr(image_validation, "ORIGINALS_DIR", data_dir / "originals")
    monkeypatch.setattr(image_validation, "THUMBNAILS_DIR", data_dir / "thumbnails")
    with TestClient(app) as client:
        session_id = client.post("/api/sessions", json={"name": "Invalid"}).json()["id"]
        response = client.post(f"/api/sessions/{session_id}/images",
                               files=[("files", ("fake.png", b"not an image", "image/png"))])
        assert response.status_code == 400
