"""Private Supabase Storage adapter and media validation helpers.

FastAPI remains the authorization and metadata authority. Binaries are uploaded
and downloaded directly between Android and Supabase Storage via short-lived
signed URLs so the service-role key never leaves the server.
"""

from __future__ import annotations

import re
from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from urllib.parse import quote

import httpx
from fastapi import HTTPException, status

from app.config import get_settings

MEMORY_MAX_BYTES = 2 * 1024 * 1024
TICKET_MAX_BYTES = 5 * 1024 * 1024

MEMORY_ALLOWED_MIME: dict[str, str] = {
    "image/jpeg": "jpg",
    "image/png": "png",
    "image/webp": "webp",
}

TICKET_ALLOWED_MIME: dict[str, str] = {
    "application/pdf": "pdf",
    "image/jpeg": "jpg",
    "image/png": "png",
    "image/webp": "webp",
}

_SAFE_FILENAME_RE = re.compile(r"[^A-Za-z0-9._-]+")
_SAFE_ID_RE = re.compile(r"^[A-Za-z0-9-]+$")


def normalize_mime(raw: str | None) -> str:
    return (raw or "").lower().split(";")[0].strip()


def sanitize_filename(raw: str | None) -> str | None:
    if not raw:
        return None
    # Strip any directory components (both POSIX and Windows separators).
    base = raw.replace("\\", "/").split("/")[-1].strip()
    base = base.replace("..", "")
    cleaned = _SAFE_FILENAME_RE.sub("_", base).strip("._")
    if not cleaned:
        return None
    return cleaned[:160]


def validate_upload_request(
    *,
    mime_type: str,
    file_size_bytes: int,
    allowed_mime: dict[str, str],
    max_bytes: int,
) -> tuple[str, str]:
    mime = normalize_mime(mime_type)
    # Normalize common non-standard alias sent by some Android pickers.
    if mime == "image/jpg":
        mime = "image/jpeg"
    ext = allowed_mime.get(mime)
    if not ext:
        allowed_list = ", ".join(sorted(allowed_mime.keys()))
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported file type '{mime or 'unknown'}'. Allowed: {allowed_list}.",
        )
    if file_size_bytes <= 0:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="File size must be greater than zero.")
    if file_size_bytes > max_bytes:
        mb = max_bytes // (1024 * 1024)
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"File exceeds maximum allowed size of {mb} MB.",
        )
    return mime, ext


def build_object_path(trip_id: str, entity_id: str, ext: str) -> str:
    if not _SAFE_ID_RE.match(trip_id) or not _SAFE_ID_RE.match(entity_id):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid media identifier.")
    if not re.match(r"^[a-z0-9]{2,5}$", ext):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid file extension.")
    return f"{trip_id}/{entity_id}.{ext}"


def validate_object_path(trip_id: str, entity_id: str, object_path: str) -> str:
    trimmed = object_path.strip()
    if not trimmed or trimmed.startswith("/") or "\\" in trimmed or ".." in trimmed:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid object path.")
    prefix = f"{trip_id}/{entity_id}."
    if not trimmed.startswith(prefix) or "/" in trimmed[len(trip_id) + 1 :]:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Object path does not match this trip and media record.",
        )
    return trimmed


def verify_magic_bytes(header: bytes, mime_type: str) -> bool:
    mime = normalize_mime(mime_type)
    if mime == "application/pdf":
        return header.startswith(b"%PDF-")
    if mime == "image/jpeg":
        return header.startswith(b"\xff\xd8\xff")
    if mime == "image/png":
        return header.startswith(b"\x89PNG\r\n\x1a\n")
    if mime == "image/webp":
        return len(header) >= 12 and header[:4] == b"RIFF" and header[8:12] == b"WEBP"
    return False


@dataclass(frozen=True)
class SignedUploadResult:
    upload_url: str
    expires_at: datetime


@dataclass(frozen=True)
class SignedDownloadResult:
    download_url: str
    expires_at: datetime


@dataclass(frozen=True)
class StoredObjectInfo:
    size_bytes: int
    content_type: str | None


class StorageClient(ABC):
    @abstractmethod
    def create_signed_upload_url(self, bucket: str, object_path: str, expires_in: int) -> SignedUploadResult:
        ...

    @abstractmethod
    def create_signed_download_url(self, bucket: str, object_path: str, expires_in: int) -> SignedDownloadResult:
        ...

    @abstractmethod
    def head_object(self, bucket: str, object_path: str) -> StoredObjectInfo | None:
        ...

    @abstractmethod
    def read_object_prefix(self, bucket: str, object_path: str, num_bytes: int = 16) -> bytes:
        ...

    @abstractmethod
    def delete_object(self, bucket: str, object_path: str) -> None:
        ...


class SupabaseStorageClient(StorageClient):
    def __init__(self, base_url: str, service_role_key: str, timeout: float = 10.0):
        self.base_url = base_url.rstrip("/")
        self.service_role_key = service_role_key
        self.timeout = timeout

    def _headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self.service_role_key}",
            "apikey": self.service_role_key,
        }

    def _encode_path(self, object_path: str) -> str:
        return quote(object_path, safe="/")

    def _absolutize(self, maybe_relative: str) -> str:
        if maybe_relative.startswith("http://") or maybe_relative.startswith("https://"):
            return maybe_relative
        if maybe_relative.startswith("/storage/v1"):
            return f"{self.base_url}{maybe_relative}"
        if maybe_relative.startswith("/"):
            return f"{self.base_url}/storage/v1{maybe_relative}"
        return f"{self.base_url}/storage/v1/{maybe_relative}"

    def create_signed_upload_url(self, bucket: str, object_path: str, expires_in: int) -> SignedUploadResult:
        url = f"{self.base_url}/storage/v1/object/upload/sign/{bucket}/{self._encode_path(object_path)}"
        with httpx.Client(timeout=self.timeout) as client:
            resp = client.post(url, headers=self._headers(), json={"expiresIn": expires_in})
        if resp.status_code >= 400:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Failed to authorize upload with cloud storage.",
            )
        data = resp.json()
        raw_url = data.get("url") or data.get("signedURL")
        if not raw_url:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Cloud storage did not return an upload URL.",
            )
        expires_at = datetime.now(timezone.utc) + timedelta(seconds=expires_in)
        return SignedUploadResult(upload_url=self._absolutize(raw_url), expires_at=expires_at)

    def create_signed_download_url(self, bucket: str, object_path: str, expires_in: int) -> SignedDownloadResult:
        url = f"{self.base_url}/storage/v1/object/sign/{bucket}/{self._encode_path(object_path)}"
        with httpx.Client(timeout=self.timeout) as client:
            resp = client.post(url, headers=self._headers(), json={"expiresIn": expires_in})
        if resp.status_code == 404:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Stored file not found.")
        if resp.status_code >= 400:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Failed to sign download URL with cloud storage.",
            )
        data = resp.json()
        raw_url = data.get("signedURL") or data.get("signedUrl")
        if not raw_url:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Cloud storage did not return a download URL.",
            )
        expires_at = datetime.now(timezone.utc) + timedelta(seconds=expires_in)
        return SignedDownloadResult(download_url=self._absolutize(raw_url), expires_at=expires_at)

    def head_object(self, bucket: str, object_path: str) -> StoredObjectInfo | None:
        url = f"{self.base_url}/storage/v1/object/info/authenticated/{bucket}/{self._encode_path(object_path)}"
        with httpx.Client(timeout=self.timeout) as client:
            resp = client.get(url, headers=self._headers())
        if resp.status_code == 404:
            return None
        if resp.status_code >= 400:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Failed to verify uploaded object in cloud storage.",
            )
        data = resp.json()
        meta = data.get("metadata") or {}
        size = int(data.get("size") or meta.get("size") or 0)
        ctype = data.get("contentType") or meta.get("mimetype")
        return StoredObjectInfo(size_bytes=size, content_type=ctype)

    def read_object_prefix(self, bucket: str, object_path: str, num_bytes: int = 16) -> bytes:
        url = f"{self.base_url}/storage/v1/object/authenticated/{bucket}/{self._encode_path(object_path)}"
        headers = {**self._headers(), "Range": f"bytes=0-{max(0, num_bytes - 1)}"}
        with httpx.Client(timeout=self.timeout) as client:
            resp = client.get(url, headers=headers)
        if resp.status_code == 404:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Uploaded object not found.")
        if resp.status_code >= 400:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Failed to inspect uploaded object signature.",
            )
        return resp.content[:num_bytes]

    def delete_object(self, bucket: str, object_path: str) -> None:
        url = f"{self.base_url}/storage/v1/object/{bucket}/{self._encode_path(object_path)}"
        with httpx.Client(timeout=self.timeout) as client:
            resp = client.delete(url, headers=self._headers())
        if resp.status_code == 404:
            return
        if resp.status_code >= 400:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Failed to delete file from cloud storage.",
            )


def get_storage_client() -> StorageClient:
    """FastAPI dependency returning the configured Supabase Storage client."""
    settings = get_settings()
    if not settings.supabase_url or not settings.supabase_service_role_key:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Cloud media storage is not configured.",
        )
    return SupabaseStorageClient(settings.supabase_url, settings.supabase_service_role_key)


def verify_and_inspect_uploaded_object(
    storage: StorageClient,
    *,
    bucket: str,
    object_path: str,
    mime_type: str,
    max_bytes: int,
) -> StoredObjectInfo:
    """Confirm object exists, enforce size limit, and verify magic bytes. Deletes invalid objects."""
    info = storage.head_object(bucket, object_path)
    if info is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded file was not found in storage. Please upload again.",
        )
    if info.size_bytes <= 0 or info.size_bytes > max_bytes:
        storage.delete_object(bucket, object_path)
        mb = max_bytes // (1024 * 1024)
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Uploaded file size is invalid (must be between 1 byte and {mb} MB).",
        )
    header = storage.read_object_prefix(bucket, object_path, 16)
    if not verify_magic_bytes(header, mime_type):
        storage.delete_object(bucket, object_path)
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="File content does not match the declared file type.",
        )
    return info
