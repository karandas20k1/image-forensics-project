import hashlib
import io
import uuid
import warnings
from pathlib import Path

from fastapi import HTTPException, UploadFile
from PIL import Image, ImageOps, UnidentifiedImageError


PROJECT_DIR = Path(__file__).resolve().parents[2]
STORAGE_DIR = PROJECT_DIR / "storage"
ORIGINALS_DIR = STORAGE_DIR / "originals"
THUMBNAILS_DIR = STORAGE_DIR / "thumbnails"

MAX_UPLOAD_BYTES = 20 * 1024 * 1024
MAX_IMAGE_PIXELS = 40_000_000

ALLOWED_FORMATS = {
    "JPEG": ".jpg",
    "PNG": ".png",
    "WEBP": ".webp",
    "TIFF": ".tif",
    "BMP": ".bmp",
}


async def validate_and_store(upload: UploadFile) -> dict:
    original_name = Path(upload.filename or "image").name[:255]
    image_bytes = await upload.read(MAX_UPLOAD_BYTES + 1)

    if not image_bytes:
        raise HTTPException(
            status_code=400,
            detail=f"{original_name}: the file is empty.",
        )

    if len(image_bytes) > MAX_UPLOAD_BYTES:
        raise HTTPException(
            status_code=413,
            detail=f"{original_name}: the maximum file size is 20 MB.",
        )

    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)

            with Image.open(io.BytesIO(image_bytes)) as image:
                image_format = (image.format or "").upper()
                width, height = image.size

                if image_format not in ALLOWED_FORMATS:
                    raise HTTPException(
                        status_code=415,
                        detail=f"{original_name}: this image format is not supported.",
                    )

                if width * height > MAX_IMAGE_PIXELS:
                    raise HTTPException(
                        status_code=413,
                        detail=f"{original_name}: the image dimensions are too large.",
                    )

                image.verify()

            # Reopen the image after verify(), apply its orientation for the
            # thumbnail, and leave the original uploaded bytes untouched.
            with Image.open(io.BytesIO(image_bytes)) as image:
                image = ImageOps.exif_transpose(image)
                image.thumbnail((360, 260), Image.Resampling.LANCZOS)

                rgba_image = image.convert("RGBA")
                thumbnail = Image.new("RGB", rgba_image.size, "white")
                thumbnail.paste(
                    rgba_image,
                    mask=rgba_image.getchannel("A"),
                )

                thumbnail_buffer = io.BytesIO()
                thumbnail.save(
                    thumbnail_buffer,
                    format="JPEG",
                    quality=85,
                    optimize=True,
                )

    except HTTPException:
        raise
    except (
        UnidentifiedImageError,
        OSError,
        Image.DecompressionBombError,
        Image.DecompressionBombWarning,
    ) as error:
        raise HTTPException(
            status_code=400,
            detail=f"{original_name}: the file is not a valid, safe image.",
        ) from error

    image_id = str(uuid.uuid4())
    stored_name = f"{image_id}{ALLOWED_FORMATS[image_format]}"
    thumbnail_name = f"{image_id}.jpg"

    ORIGINALS_DIR.mkdir(parents=True, exist_ok=True)
    THUMBNAILS_DIR.mkdir(parents=True, exist_ok=True)

    # Preserve exactly the bytes that were uploaded.
    (ORIGINALS_DIR / stored_name).write_bytes(image_bytes)
    (THUMBNAILS_DIR / thumbnail_name).write_bytes(
        thumbnail_buffer.getvalue()
    )

    return {
        "id": image_id,
        "original_name": original_name,
        "stored_name": stored_name,
        "thumbnail_name": thumbnail_name,
        "sha256": hashlib.sha256(image_bytes).hexdigest(),
        "image_format": image_format,
        "width": width,
        "height": height,
        "size_bytes": len(image_bytes),
    }