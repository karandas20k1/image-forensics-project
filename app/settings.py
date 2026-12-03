"""Application settings and storage paths."""

import os
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]
DATA_DIR = Path(os.getenv("FORENSICS_DATA_DIR", ROOT_DIR / "storage"))
ORIGINALS_DIR = DATA_DIR / "originals"
THUMBNAILS_DIR = DATA_DIR / "thumbnails"
MONGODB_URI = os.getenv("MONGODB_URI", "mongodb://127.0.0.1:27017")
MONGODB_DATABASE = os.getenv("MONGODB_DATABASE", "image_forensics")
MAX_UPLOAD_MB = int(os.getenv("FORENSICS_MAX_UPLOAD_MB", "20"))
MAX_IMAGES_PER_SESSION = int(os.getenv("FORENSICS_MAX_IMAGES", "50"))
MAX_IMAGE_PIXELS = int(os.getenv("FORENSICS_MAX_IMAGE_PIXELS", "40000000"))
ALLOWED_FORMATS = {"JPEG", "PNG", "WEBP", "TIFF", "BMP"}
