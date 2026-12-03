"""Response models exposed by the API."""

from datetime import datetime
from pydantic import BaseModel


class SessionCreate(BaseModel):
    name: str = "Untitled analysis"


class ImageRecord(BaseModel):
    id: str
    original_name: str
    sha256: str
    media_type: str
    image_format: str
    width: int
    height: int
    size_bytes: int
    uploaded_at: datetime
    thumbnail_url: str


class SessionRecord(BaseModel):
    id: str
    name: str
    created_at: datetime
    image_count: int


class SessionDetail(SessionRecord):
    images: list[ImageRecord]
