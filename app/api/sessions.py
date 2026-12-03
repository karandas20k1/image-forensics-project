"""Session and image upload endpoints."""

import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, File, HTTPException, UploadFile

from app.database import get_database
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
    get_database().analysis_sessions.insert_one({
        "id": session_id,
        "name": name,
        "created_at": created,
        "module_key": "manipulation",
    })
    return SessionRecord(id=session_id, name=name, created_at=created, image_count=0)


@router.get("", response_model=list[SessionRecord])
def list_sessions():
    database = get_database()
    rows = database.analysis_sessions.find({}, {"_id": 0}).sort("created_at", -1)
    return [
        SessionRecord(
            id=row["id"],
            name=row["name"],
            created_at=row["created_at"],
            image_count=database.images.count_documents({"session_id": row["id"]}),
        )
        for row in rows
    ]


@router.get("/{session_id}", response_model=SessionDetail)
def get_session(session_id: str):
    database = get_database()
    session = database.analysis_sessions.find_one({"id": session_id}, {"_id": 0})
    if not session:
        raise HTTPException(404, "Analysis session not found")
    images = database.images.find({"session_id": session_id}).sort("uploaded_at", 1)
    return SessionDetail(
        id=session["id"], name=session["name"], created_at=session["created_at"],
        image_count=database.images.count_documents({"session_id": session_id}),
        images=[_image(row) for row in images],
    )


@router.post("/{session_id}/images", response_model=list[ImageRecord], status_code=201)
async def upload_images(session_id: str, files: list[UploadFile] = File(...)):
    database = get_database()
    session = database.analysis_sessions.find_one({"id": session_id}, {"id": 1})
    if not session:
        raise HTTPException(404, "Analysis session not found")
    current = database.images.count_documents({"session_id": session_id})
    if current + len(files) > MAX_IMAGES_PER_SESSION:
        raise HTTPException(413, f"Session limit is {MAX_IMAGES_PER_SESSION} images")
    saved: list[ImageRecord] = []
    for upload in files:
        item = await validate_and_store(upload)
        uploaded_at = datetime.now(timezone.utc).isoformat()
        database.images.insert_one({
            "id": item["id"],
            "session_id": session_id,
            "original_name": item["original_name"],
            "stored_name": item["stored_name"],
            "thumbnail_name": item["thumbnail_name"],
            "sha256": item["sha256"],
            "media_type": f"image/{'jpeg' if item['image_format'] == 'JPEG' else item['image_format'].lower()}",
            "image_format": item["image_format"],
            "width": item["width"],
            "height": item["height"],
            "size_bytes": item["size_bytes"],
            "uploaded_at": uploaded_at,
            "ocr_task": "",
        })
        saved.append(ImageRecord(
            id=item["id"], original_name=item["original_name"], sha256=item["sha256"],
            media_type=f"image/{'jpeg' if item['image_format'] == 'JPEG' else item['image_format'].lower()}",
            image_format=item["image_format"], width=item["width"], height=item["height"],
            size_bytes=item["size_bytes"], uploaded_at=uploaded_at,
            thumbnail_url=f"/media/thumbnails/{item['thumbnail_name']}",
        ))
    return saved
