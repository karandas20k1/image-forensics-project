"""Private Supabase Storage and metadata access for official image references."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import quote

import httpx


PROJECT_DIR = Path(__file__).resolve().parents[2]


def _load_local_environment() -> None:
    """Load simple KEY=VALUE values without ever overriding deployed settings."""
    env_path = PROJECT_DIR / ".env"
    if not env_path.is_file():
        return
    try:
        lines = env_path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return
    for line in lines:
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue
        key, value = stripped.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key:
            os.environ.setdefault(key, value)


_load_local_environment()


class ReferenceLibraryError(RuntimeError):
    """Raised when the private official-image library cannot be accessed."""


@dataclass(frozen=True)
class SupabaseLibraryConfig:
    url: str
    service_key: str
    bucket: str

    @property
    def api_url(self) -> str:
        return self.url.rstrip("/")


def get_config() -> SupabaseLibraryConfig | None:
    """Load private configuration from the server environment only."""
    url = os.environ.get("SUPABASE_URL", "").strip()
    service_key = os.environ.get("SUPABASE_SERVICE_ROLE_KEY", "").strip()
    bucket = os.environ.get("SUPABASE_REFERENCE_BUCKET", "official-images").strip()
    if not url or not service_key or not bucket:
        return None
    return SupabaseLibraryConfig(url=url, service_key=service_key, bucket=bucket)


def status() -> dict:
    config = get_config()
    if config is None:
        return {
            "ready": False,
            "provider": "Supabase Storage",
            "bucket": "official-images",
            "message": "Cloud library is not connected. Add the server-only Supabase settings first.",
        }
    return {
        "ready": True,
        "provider": "Supabase Storage",
        "bucket": config.bucket,
        "message": "Cloud library is connected. Official images are stored in a private bucket.",
    }


def _headers(config: SupabaseLibraryConfig, content_type: str | None = None) -> dict[str, str]:
    headers = {
        "apikey": config.service_key,
        "Authorization": f"Bearer {config.service_key}",
    }
    if content_type:
        headers["Content-Type"] = content_type
    return headers


def _response_error(response: httpx.Response, action: str) -> ReferenceLibraryError:
    try:
        body = response.json()
        detail = body.get("message") or body.get("error") or body.get("hint")
    except ValueError:
        detail = response.text.strip()
    suffix = f" ({detail})" if detail else ""
    return ReferenceLibraryError(f"Could not {action} in the official image library.{suffix}")


def upload_reference(record: dict, source_path: Path) -> None:
    """Store an official image and its metadata in Supabase using the server key."""
    config = get_config()
    if config is None:
        raise ReferenceLibraryError(
            "Cloud library is not configured. Add Supabase settings before uploading official images."
        )
    if not source_path.is_file():
        raise ReferenceLibraryError("The validated image file is no longer available for upload.")

    object_path = quote(record["storage_path"], safe="/")
    object_url = f"{config.api_url}/storage/v1/object/{quote(config.bucket, safe='')}/{object_path}"
    metadata_url = f"{config.api_url}/rest/v1/reference_images"
    mime_type = record["mime_type"]

    try:
        with httpx.Client(timeout=30.0) as client:
            upload_response = client.post(
                object_url,
                headers={**_headers(config, mime_type), "x-upsert": "false"},
                content=source_path.read_bytes(),
            )
            if upload_response.status_code not in {200, 201}:
                raise _response_error(upload_response, "store the image")

            metadata_response = client.post(
                metadata_url,
                headers={**_headers(config, "application/json"), "Prefer": "return=minimal"},
                json={key: value for key, value in record.items() if key != "mime_type"},
            )
            if metadata_response.status_code not in {200, 201}:
                client.delete(object_url, headers=_headers(config))
                raise _response_error(metadata_response, "save the image record")
    except httpx.HTTPError as error:
        raise ReferenceLibraryError(
            "Could not reach Supabase. Check the project URL, service-role key, and internet connection."
        ) from error


def list_references(*, include_storage_path: bool = False) -> list[dict]:
    """List active reference metadata without exposing private storage details by default."""
    config = get_config()
    if config is None:
        return []
    url = (
        f"{config.api_url}/rest/v1/reference_images"
        "?select=id,original_name,storage_path,sha256,perceptual_hash,image_format,width,height,"
        "size_bytes,uploaded_by,created_at,status,archived_at"
        "&status=eq.active&order=created_at.desc"
    )
    try:
        with httpx.Client(timeout=15.0) as client:
            response = client.get(url, headers=_headers(config))
            if response.status_code != 200:
                raise _response_error(response, "list official images")
            data = response.json()
    except httpx.HTTPError as error:
        raise ReferenceLibraryError("Could not reach Supabase while loading official images.") from error
    if not isinstance(data, list):
        raise ReferenceLibraryError("Supabase returned an invalid official-image library response.")
    if include_storage_path:
        return data
    return [
        {key: value for key, value in record.items() if key != "storage_path"}
        for record in data
    ]


def download_reference(storage_path: str) -> bytes:
    """Fetch one private reference image for server-side comparison only."""
    config = get_config()
    if config is None:
        raise ReferenceLibraryError("Cloud library is not configured.")
    if not storage_path or not storage_path.startswith("references/"):
        raise ReferenceLibraryError("The official image record has an invalid storage location.")

    object_path = quote(storage_path, safe="/")
    object_url = f"{config.api_url}/storage/v1/object/{quote(config.bucket, safe='')}/{object_path}"
    try:
        with httpx.Client(timeout=30.0) as client:
            response = client.get(object_url, headers=_headers(config))
            if response.status_code != 200:
                raise _response_error(response, "retrieve an official image for verification")
            return response.content
    except httpx.HTTPError as error:
        raise ReferenceLibraryError(
            "Could not reach Supabase while verifying the official image library."
        ) from error


def archive_reference(reference_id: str, archived_at: str) -> None:
    """Archive a reference from verification results while retaining its cloud file."""
    config = get_config()
    if config is None:
        raise ReferenceLibraryError("Cloud library is not configured.")
    url = f"{config.api_url}/rest/v1/reference_images?id=eq.{quote(reference_id, safe='')}"
    try:
        with httpx.Client(timeout=15.0) as client:
            response = client.patch(
                url,
                headers={**_headers(config, "application/json"), "Prefer": "return=representation"},
                json={"status": "archived", "archived_at": archived_at},
            )
            if response.status_code != 200 or not response.json():
                raise _response_error(response, "archive the official image")
    except httpx.HTTPError as error:
        raise ReferenceLibraryError("Could not reach Supabase while archiving the official image.") from error
