"""Session and image upload endpoints."""

import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, File, HTTPException, UploadFile

from app.database import connect
from app.schemas import ImageRecord, SessionCreate, SessionDetail, SessionRecord
from app.services.image_validation import validate_and_store
from app.settings import MAX_IMAGES_PER_SESSION

router = APIRouter(prefix="/api/sessions", tags=["sessions"])


def _image(row) -> ImageRecord:
    return ImageRecord(
        id=row["id"], original_name=row["original_name"], sha256=row["sha256"],
        media_type=row["media_type"], image_format=row["image_format"],
        width=row["width"], height=row["height"], size_bytes=row["size_bytes"],
        uploaded_at=row["uploaded_at"], thumbnail_url=f"/media/thumbnails/{row['thumbnail_name']}",
    )


@router.post("", response_model=SessionRecord, status_code=201)
def create_session(request: SessionCreate):
    name = request.name.strip()[:120] or "Untitled analysis"
    session_id = str(uuid.uuid4())
    created = datetime.now(timezone.utc).isoformat()
    with connect() as db:
        db.execute("INSERT INTO sessions(id,name,created_at) VALUES(?,?,?)", (session_id, name, created))
    return SessionRecord(id=session_id, name=name, created_at=created, image_count=0)


@router.get("", response_model=list[SessionRecord])
def list_sessions():
    with connect() as db:
        rows = db.execute("""SELECT s.id,s.name,s.created_at,COUNT(i.id) image_count
            FROM sessions s LEFT JOIN images i ON i.session_id=s.id
            GROUP BY s.id ORDER BY s.created_at DESC""").fetchall()
    return [SessionRecord(**dict(row)) for row in rows]


@router.get("/{session_id}", response_model=SessionDetail)
def get_session(session_id: str):
    with connect() as db:
        session = db.execute("SELECT * FROM sessions WHERE id=?", (session_id,)).fetchone()
        if not session:
            raise HTTPException(404, "Analysis session not found")
        images = db.execute("SELECT * FROM images WHERE session_id=? ORDER BY uploaded_at", (session_id,)).fetchall()
    return SessionDetail(
        id=session["id"], name=session["name"], created_at=session["created_at"],
        image_count=len(images), images=[_image(row) for row in images],
    )


@router.post("/{session_id}/images", response_model=list[ImageRecord], status_code=201)
async def upload_images(session_id: str, files: list[UploadFile] = File(...)):
    with connect() as db:
        session = db.execute("SELECT id FROM sessions WHERE id=?", (session_id,)).fetchone()
        if not session:
            raise HTTPException(404, "Analysis session not found")
        current = db.execute("SELECT COUNT(*) FROM images WHERE session_id=?", (session_id,)).fetchone()[0]
    if current + len(files) > MAX_IMAGES_PER_SESSION:
        raise HTTPException(413, f"Session limit is {MAX_IMAGES_PER_SESSION} images")
    saved: list[ImageRecord] = []
    for upload in files:
        item = await validate_and_store(upload)
        uploaded_at = datetime.now(timezone.utc).isoformat()
        with connect() as db:
            db.execute("""INSERT INTO images VALUES(?,?,?,?,?,?,?,?,?,?,?,?)""", (
                item.id, session_id, item.original_name, item.stored_name, item.thumbnail_name,
                item.sha256, item.media_type, item.image_format, item.width, item.height,
                item.size_bytes, uploaded_at,
            ))
        saved.append(ImageRecord(
            id=item.id, original_name=item.original_name, sha256=item.sha256,
            media_type=item.media_type, image_format=item.image_format,
            width=item.width, height=item.height, size_bytes=item.size_bytes,
            uploaded_at=uploaded_at, thumbnail_url=f"/media/thumbnails/{item.thumbnail_name}",
        ))
    return saved
