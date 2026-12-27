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
RANGE_CHUNK_MAX_BYTES = 2 * 1024 * 1024

GOOGLE_DRIVE_SCOPE = "https://www.googleapis.com/auth/drive.file"
GOOGLE_OAUTH_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_OAUTH_TOKEN_URL = "https://oauth2.googleapis.com/token"
GOOGLE_OAUTH_REVOKE_URL = "https://oauth2.googleapis.com/revoke"
GOOGLE_DRIVE_API_BASE = "https://www.googleapis.com/drive/v3"
GOOGLE_DRIVE_UPLOAD_BASE = "https://www.googleapis.com/upload/drive/v3"
GOOGLE_FOLDER_MIME = "application/vnd.google-apps.folder"
_SAFE_DRIVE_ID_RE = re.compile(r"^[A-Za-z0-9_-]{4,128}$")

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


# --- Fernet encryption for Google OAuth refresh tokens ---

def encrypt_refresh_token(plaintext: str) -> str:
    from cryptography.fernet import Fernet

    key = get_settings().drive_token_encryption_key
    if not key:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Google Drive token encryption is not configured.",
        )
    return Fernet(key.encode("utf-8")).encrypt(plaintext.encode("utf-8")).decode("utf-8")


def decrypt_refresh_token(ciphertext: str) -> str:
    from cryptography.fernet import Fernet, InvalidToken

    key = get_settings().drive_token_encryption_key
    if not key:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Google Drive token encryption is not configured.",
        )
    try:
        return Fernet(key.encode("utf-8")).decrypt(ciphertext.encode("utf-8")).decode("utf-8")
    except InvalidToken as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Stored Google Drive credentials could not be decrypted.",
        ) from exc


def validate_drive_file_id(drive_file_id: str) -> str:
    cleaned = (drive_file_id or "").strip()
    if not _SAFE_DRIVE_ID_RE.match(cleaned):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid Google Drive file ID.")
    return cleaned


def parse_http_range(
    range_header: str | None,
    total_size: int,
    *,
    max_chunk_bytes: int = RANGE_CHUNK_MAX_BYTES,
) -> tuple[int, int, bool]:
    """Parse an HTTP Range header and enforce Vercel-safe chunk ceiling.

    Returns (start, end_inclusive, is_partial). Raises HTTP 416 on unsatisfiable ranges.
    """
    if total_size <= 0:
        raise HTTPException(
            status_code=status.HTTP_416_RANGE_NOT_SATISFIABLE,
            detail="Requested file is empty.",
            headers={"Content-Range": "bytes */0"},
        )
    if not range_header:
        end = min(total_size - 1, max_chunk_bytes - 1)
        return 0, end, end < total_size - 1

    spec = range_header.strip()
    if not spec.lower().startswith("bytes="):
        raise HTTPException(
            status_code=status.HTTP_416_RANGE_NOT_SATISFIABLE,
            detail="Only byte ranges are supported.",
            headers={"Content-Range": f"bytes */{total_size}"},
        )
    range_part = spec[6:].strip()
    # Reject multi-range requests cleanly.
    if "," in range_part or "-" not in range_part:
        raise HTTPException(
            status_code=status.HTTP_416_RANGE_NOT_SATISFIABLE,
            detail="Invalid byte range.",
            headers={"Content-Range": f"bytes */{total_size}"},
        )
    start_str, end_str = range_part.split("-", 1)
    start_str = start_str.strip()
    end_str = end_str.strip()
    try:
        if start_str == "" and end_str != "":
            suffix_len = int(end_str)
            if suffix_len <= 0:
                raise ValueError("non-positive suffix")
            start = max(0, total_size - suffix_len)
            end = total_size - 1
        else:
            start = int(start_str)
            end = int(end_str) if end_str != "" else total_size - 1
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_416_RANGE_NOT_SATISFIABLE,
            detail="Invalid byte range values.",
            headers={"Content-Range": f"bytes */{total_size}"},
        ) from exc

    if start < 0 or start >= total_size or end < start:
        raise HTTPException(
            status_code=status.HTTP_416_RANGE_NOT_SATISFIABLE,
            detail="Requested range not satisfiable.",
            headers={"Content-Range": f"bytes */{total_size}"},
        )

    end = min(end, total_size - 1, start + max_chunk_bytes - 1)
    return start, end, True


@dataclass(frozen=True)
class DriveFileMetadata:
    id: str
    name: str
    mime_type: str
    size_bytes: int
    parents: list[str]
    trashed: bool


@dataclass(frozen=True)
class DriveTokenResponse:
    access_token: str
    refresh_token: str | None
    expires_in: int


@dataclass(frozen=True)
class DriveFolderHierarchy:
    root_folder_id: str
    trip_folder_id: str
    memories_folder_id: str
    tickets_folder_id: str


_CONTENT_RANGE_RE = re.compile(r"^bytes\s+(\d+)-(\d+)/(\d+|\*)$", re.IGNORECASE)


def _validate_upstream_range_response(
    resp: httpx.Response,
    *,
    start: int,
    end: int,
    expected_total_size: int | None = None,
) -> bytes:
    """Strictly validate upstream 206/200 byte-range responses to prevent byte substitution."""
    if start < 0 or end < start:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid requested byte range.")
    expected_len = end - start + 1
    if expected_len > RANGE_CHUNK_MAX_BYTES:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Requested chunk exceeds 2 MB cap.")

    data = resp.content
    if not data:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="Cloud storage returned empty content.")

    if resp.status_code == 206:
        cr = (resp.headers.get("Content-Range") or resp.headers.get("content-range") or "").strip()
        m = _CONTENT_RANGE_RE.match(cr)
        if not m:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Cloud storage returned an invalid Content-Range header.",
            )
        r_start = int(m.group(1))
        r_end = int(m.group(2))
        r_total_raw = m.group(3)
        if r_start != start or r_end != end:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Cloud storage returned a mismatched byte range.",
            )
        if expected_total_size is not None and r_total_raw != "*":
            if int(r_total_raw) != expected_total_size:
                raise HTTPException(
                    status_code=status.HTTP_502_BAD_GATEWAY,
                    detail="Cloud storage reported an inconsistent file size.",
                )
        if len(data) != expected_len:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Cloud storage returned a truncated or oversized range body.",
            )
        return data

    if resp.status_code == 200:
        if expected_total_size is not None and len(data) != expected_total_size:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Cloud storage returned an incomplete file body.",
            )
        if len(data) < end + 1:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Cloud storage returned fewer bytes than required for the requested range.",
            )
        sliced = data[start : end + 1]
        if len(sliced) != expected_len:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Failed to extract the requested byte range.",
            )
        return sliced

    raise HTTPException(
        status_code=status.HTTP_502_BAD_GATEWAY,
        detail=f"Unexpected response status ({resp.status_code}) from Google Drive.",
    )


class GoogleDriveStorageClient:
    """Google Drive REST API v3 client using httpx (no heavy google-api-python-client)."""

    def __init__(self, timeout: float = 15.0):
        self.timeout = timeout

    def exchange_auth_code(self, code: str) -> DriveTokenResponse:
        settings = get_settings()
        if not settings.drive_oauth_configured:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Google Drive OAuth is not configured.",
            )
        with httpx.Client(timeout=self.timeout) as client:
            resp = client.post(
                GOOGLE_OAUTH_TOKEN_URL,
                data={
                    "code": code,
                    "client_id": settings.google_oauth_client_id,
                    "client_secret": settings.google_oauth_client_secret,
                    "redirect_uri": settings.google_oauth_redirect_uri,
                    "grant_type": "authorization_code",
                },
            )
        if resp.status_code >= 400:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Failed to exchange Google OAuth authorization code.",
            )
        data = resp.json()
        access_token = data.get("access_token")
        if not access_token:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Google OAuth did not return an access token.",
            )
        return DriveTokenResponse(
            access_token=access_token,
            refresh_token=data.get("refresh_token"),
            expires_in=int(data.get("expires_in") or 3600),
        )

    def refresh_access_token(self, refresh_token: str) -> DriveTokenResponse:
        settings = get_settings()
        if not settings.drive_oauth_configured:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Google Drive OAuth is not configured.",
            )
        with httpx.Client(timeout=self.timeout) as client:
            resp = client.post(
                GOOGLE_OAUTH_TOKEN_URL,
                data={
                    "refresh_token": refresh_token,
                    "client_id": settings.google_oauth_client_id,
                    "client_secret": settings.google_oauth_client_secret,
                    "grant_type": "refresh_token",
                },
            )
        if resp.status_code in (400, 401):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Google Drive connection expired or was revoked. Please reconnect.",
            )
        if resp.status_code >= 400:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Failed to refresh Google Drive access token.",
            )
        data = resp.json()
        access_token = data.get("access_token")
        if not access_token:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Google OAuth did not return a refreshed access token.",
            )
        return DriveTokenResponse(
            access_token=access_token,
            refresh_token=data.get("refresh_token"),
            expires_in=int(data.get("expires_in") or 3600),
        )

    def revoke_token(self, token: str) -> None:
        try:
            with httpx.Client(timeout=self.timeout) as client:
                client.post(GOOGLE_OAUTH_REVOKE_URL, data={"token": token})
        except httpx.HTTPError:
            # Best-effort revocation; local ciphertext is always cleared on disconnect.
            return

    def get_user_email(self, access_token: str) -> str | None:
        try:
            with httpx.Client(timeout=self.timeout) as client:
                resp = client.get(
                    f"{GOOGLE_DRIVE_API_BASE}/about",
                    params={"fields": "user(emailAddress)"},
                    headers={"Authorization": f"Bearer {access_token}"},
                )
            if resp.status_code < 400:
                return (resp.json().get("user") or {}).get("emailAddress")
        except httpx.HTTPError:
            return None
        return None

    def _find_or_create_folder(self, access_token: str, name: str, parent_id: str | None = None) -> str:
        safe_name = name.replace("\\", "").replace("'", "\\'")
        q_parts = [
            f"mimeType = '{GOOGLE_FOLDER_MIME}'",
            f"name = '{safe_name}'",
            "trashed = false",
        ]
        if parent_id:
            q_parts.append(f"'{parent_id}' in parents")
        headers = {"Authorization": f"Bearer {access_token}"}
        with httpx.Client(timeout=self.timeout) as client:
            search = client.get(
                f"{GOOGLE_DRIVE_API_BASE}/files",
                params={"q": " and ".join(q_parts), "fields": "files(id,name)", "pageSize": 1},
                headers=headers,
            )
            if search.status_code < 400:
                files = search.json().get("files") or []
                if files and files[0].get("id"):
                    return str(files[0]["id"])
            body: dict = {"name": name, "mimeType": GOOGLE_FOLDER_MIME}
            if parent_id:
                body["parents"] = [parent_id]
            created = client.post(
                f"{GOOGLE_DRIVE_API_BASE}/files",
                params={"fields": "id"},
                headers=headers,
                json=body,
            )
        if created.status_code >= 400 or not created.json().get("id"):
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Failed to create Google Drive folder.",
            )
        return str(created.json()["id"])

    def ensure_trip_folders(self, access_token: str, trip_id: str) -> DriveFolderHierarchy:
        root_name = get_settings().google_drive_root_folder_name.strip() or "TripLedger"
        root_id = self._find_or_create_folder(access_token, root_name)
        trip_folder_id = self._find_or_create_folder(access_token, f"Trip_{trip_id}", parent_id=root_id)
        memories_id = self._find_or_create_folder(access_token, "Memories", parent_id=trip_folder_id)
        tickets_id = self._find_or_create_folder(access_token, "Tickets", parent_id=trip_folder_id)
        return DriveFolderHierarchy(
            root_folder_id=root_id,
            trip_folder_id=trip_folder_id,
            memories_folder_id=memories_id,
            tickets_folder_id=tickets_id,
        )

    def create_resumable_upload_session(
        self,
        access_token: str,
        *,
        parent_folder_id: str,
        filename: str,
        mime_type: str,
        file_size_bytes: int,
    ) -> SignedUploadResult:
        headers = {
            "Authorization": f"Bearer {access_token}",
            "Content-Type": "application/json; charset=UTF-8",
            "X-Upload-Content-Type": mime_type,
            "X-Upload-Content-Length": str(file_size_bytes),
        }
        body = {"name": filename, "parents": [parent_folder_id], "mimeType": mime_type}
        with httpx.Client(timeout=self.timeout) as client:
            resp = client.post(
                f"{GOOGLE_DRIVE_UPLOAD_BASE}/files",
                params={"uploadType": "resumable", "fields": "id,name,mimeType,size,parents"},
                headers=headers,
                json=body,
            )
        if resp.status_code >= 400:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Failed to create Google Drive upload session.",
            )
        session_uri = resp.headers.get("Location") or resp.headers.get("location")
        if not session_uri:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Google Drive did not return a resumable upload URL.",
            )
        from urllib.parse import urlsplit

        parsed = urlsplit(session_uri)
        host = (parsed.hostname or "").lower()
        if parsed.scheme != "https" or not (host == "googleapis.com" or host.endswith(".googleapis.com")):
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Google Drive returned an unexpected upload session URL.",
            )
        ttl = get_settings().media_upload_url_ttl_seconds
        return SignedUploadResult(
            upload_url=session_uri,
            expires_at=datetime.now(timezone.utc) + timedelta(seconds=ttl),
        )

    def get_file_metadata(self, access_token: str, file_id: str) -> DriveFileMetadata | None:
        safe_id = validate_drive_file_id(file_id)
        with httpx.Client(timeout=self.timeout) as client:
            resp = client.get(
                f"{GOOGLE_DRIVE_API_BASE}/files/{safe_id}",
                params={"fields": "id,name,mimeType,size,parents,trashed"},
                headers={"Authorization": f"Bearer {access_token}"},
            )
        if resp.status_code == 404:
            return None
        if resp.status_code >= 400:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Failed to retrieve Google Drive file metadata.",
            )
        data = resp.json()
        return DriveFileMetadata(
            id=str(data.get("id") or safe_id),
            name=str(data.get("name") or ""),
            mime_type=normalize_mime(data.get("mimeType")),
            size_bytes=int(data.get("size") or 0),
            parents=[str(p) for p in (data.get("parents") or [])],
            trashed=bool(data.get("trashed")),
        )

    def download_file_range(
        self,
        access_token: str,
        file_id: str,
        *,
        start: int,
        end: int,
        expected_total_size: int | None = None,
    ) -> bytes:
        safe_id = validate_drive_file_id(file_id)
        headers = {
            "Authorization": f"Bearer {access_token}",
            "Range": f"bytes={start}-{end}",
        }
        with httpx.Client(timeout=self.timeout) as client:
            resp = client.get(
                f"{GOOGLE_DRIVE_API_BASE}/files/{safe_id}",
                params={"alt": "media"},
                headers=headers,
            )
        if resp.status_code == 404:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Stored file not found in Google Drive.")
        if resp.status_code >= 400:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Failed to download file content from Google Drive.",
            )
        return _validate_upstream_range_response(
            resp, start=start, end=end, expected_total_size=expected_total_size
        )

    def delete_file(self, access_token: str, file_id: str) -> None:
        safe_id = validate_drive_file_id(file_id)
        with httpx.Client(timeout=self.timeout) as client:
            resp = client.delete(
                f"{GOOGLE_DRIVE_API_BASE}/files/{safe_id}",
                headers={"Authorization": f"Bearer {access_token}"},
            )
        if resp.status_code == 404:
            return
        if resp.status_code >= 400:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Failed to delete file from Google Drive.",
            )


def get_drive_client() -> GoogleDriveStorageClient:
    return GoogleDriveStorageClient()


def verify_and_inspect_drive_file(
    drive: GoogleDriveStorageClient,
    access_token: str,
    *,
    drive_file_id: str,
    expected_parent_folder_id: str,
    expected_mime_type: str,
    max_bytes: int,
) -> DriveFileMetadata:
    """Verify uploaded Drive file belongs to expected trip folder, matches MIME/size, and passes magic bytes."""
    meta = drive.get_file_metadata(access_token, drive_file_id)
    if meta is None or meta.trashed:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded file was not found in Google Drive.",
        )
    if expected_parent_folder_id not in meta.parents:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Uploaded file does not belong to this trip's Google Drive folder.",
        )
    if meta.size_bytes <= 0 or meta.size_bytes > max_bytes:
        drive.delete_file(access_token, meta.id)
        mb = max_bytes // (1024 * 1024)
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Uploaded file size is invalid (must be between 1 byte and {mb} MB).",
        )
    if meta.mime_type != normalize_mime(expected_mime_type):
        drive.delete_file(access_token, meta.id)
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded file MIME type does not match the declared file type.",
        )
    header = drive.download_file_range(
        access_token,
        meta.id,
        start=0,
        end=min(15, meta.size_bytes - 1),
        expected_total_size=meta.size_bytes,
    )
    if not verify_magic_bytes(header, expected_mime_type):
        drive.delete_file(access_token, meta.id)
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="File content does not match the declared file type.",
        )
    return meta
