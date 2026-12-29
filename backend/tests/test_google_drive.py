from __future__ import annotations

from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qs, urlsplit

import pytest
from cryptography.fernet import Fernet
from fastapi import HTTPException, status

from app.config import Settings, get_settings, validate_production_settings
from app.routers.drive import _sign_state
from app.storage import (
    RANGE_CHUNK_MAX_BYTES,
    DriveFileMetadata,
    DriveFolderHierarchy,
    DriveTokenResponse,
    SignedUploadResult,
    decrypt_refresh_token,
    encrypt_refresh_token,
    get_drive_client,
    parse_http_range,
)


class FakeDriveClient:
    def __init__(self):
        self.files: dict[str, tuple[DriveFileMetadata, bytes]] = {}
        self.deleted_ids: list[str] = []
        self.revoked_tokens: list[str] = []
        self.last_upload_kwargs: dict | None = None
        self.fail_refresh_401: bool = False
        self.fail_delete: bool = False
        self.folders = DriveFolderHierarchy(
            root_folder_id="root_folder_1",
            trip_folder_id="trip_folder_1",
            memories_folder_id="mem_folder_1",
            tickets_folder_id="tkt_folder_1",
        )

    def exchange_auth_code(self, code: str) -> DriveTokenResponse:
        assert code == "valid-auth-code"
        return DriveTokenResponse(
            access_token="fake-access-token",
            refresh_token="super-secret-refresh-token",
            expires_in=3600,
        )

    def refresh_access_token(self, refresh_token: str) -> DriveTokenResponse:
        if self.fail_refresh_401:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Revoked")
        assert refresh_token == "super-secret-refresh-token"
        return DriveTokenResponse(access_token="fresh-access-token", refresh_token=None, expires_in=3600)

    def revoke_token(self, token: str) -> None:
        self.revoked_tokens.append(token)

    def get_user_email(self, _access_token: str) -> str:
        return "organizer@gmail.com"

    def ensure_trip_folders(self, _access_token: str, _trip_id: str) -> DriveFolderHierarchy:
        return self.folders

    def create_resumable_upload_session(self, _access_token: str, **kwargs) -> SignedUploadResult:
        self.last_upload_kwargs = kwargs
        return SignedUploadResult(
            upload_url="https://www.googleapis.com/upload/drive/v3/files?uploadType=resumable&upload_id=mock123",
            expires_at=datetime.now(timezone.utc) + timedelta(minutes=5),
        )

    def get_file_metadata(self, _access_token: str, file_id: str) -> DriveFileMetadata | None:
        entry = self.files.get(file_id)
        return entry[0] if entry else None

    def download_file_range(
        self, _access_token: str, file_id: str, *, start: int, end: int, expected_total_size: int | None = None
    ) -> bytes:
        entry = self.files.get(file_id)
        if not entry:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not found")
        if expected_total_size is not None:
            assert len(entry[1]) == expected_total_size
        return entry[1][start : end + 1]

    def delete_file(self, _access_token: str, file_id: str) -> None:
        if self.fail_delete:
            raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="Drive unavailable")
        self.deleted_ids.append(file_id)
        self.files.pop(file_id, None)


def _configure_drive_env(monkeypatch):
    key = Fernet.generate_key().decode("utf-8")
    monkeypatch.setenv("GOOGLE_OAUTH_CLIENT_ID", "test-client-id.apps.googleusercontent.com")
    monkeypatch.setenv("GOOGLE_OAUTH_CLIENT_SECRET", "test-client-secret")
    monkeypatch.setenv("GOOGLE_OAUTH_REDIRECT_URI", "https://api.example.com/drive/oauth/callback")
    monkeypatch.setenv("DRIVE_TOKEN_ENCRYPTION_KEY", key)
    get_settings.cache_clear()
    return key


def _register_and_auth(client, name: str, email: str) -> tuple[dict, dict]:
    r = client.post("/auth/register", json={"full_name": name, "email": email, "password": "password123"})
    assert r.status_code == 201, r.text
    data = r.json()
    return {"Authorization": f"Bearer {data['access_token']}"}, data["user"]


def _create_trip(client, headers: dict, name: str = "Goa Trip") -> str:
    r = client.post(
        "/trips",
        headers=headers,
        json={
            "name": name,
            "destination": "Goa",
            "start_date": "2026-12-27",
            "end_date": "2026-12-30",
            "currency": "INR",
        },
    )
    assert r.status_code == 201, r.text
    return r.json()["id"]


def _connect_drive(client, trip_id: str, org_headers: dict) -> str:
    r = client.post(f"/trips/{trip_id}/drive/connect-url", headers=org_headers)
    assert r.status_code == 200, r.text
    auth_url = r.json()["auth_url"]
    state = parse_qs(urlsplit(auth_url).query)["state"][0]
    cb = client.get(f"/drive/oauth/callback?code=valid-auth-code&state={state}")
    assert cb.status_code == 200, cb.text
    assert "Google Drive Connected" in cb.text
    return state


def test_drive_oauth_connect_replay_tamper_expiry_and_encryption(client, monkeypatch):
    _configure_drive_env(monkeypatch)
    fake = FakeDriveClient()
    client.app.dependency_overrides[get_drive_client] = lambda: fake

    org_headers, _ = _register_and_auth(client, "Alice", "alice@example.com")
    mem_headers, _ = _register_and_auth(client, "Bob", "bob@example.com")
    trip_id = _create_trip(client, org_headers)

    # Invite Bob as non-organizer member
    inv = client.post(f"/trips/{trip_id}/invitations", headers=org_headers, json={}).json()
    assert client.post("/invitations/accept", headers=mem_headers, json={"token": inv["token"]}).status_code == 200

    # Non-organizer cannot connect or disconnect Drive
    assert client.post(f"/trips/{trip_id}/drive/connect-url", headers=mem_headers).status_code == 403
    assert client.delete(f"/trips/{trip_id}/drive", headers=mem_headers).status_code == 403

    # Fernet round-trip
    encrypted = encrypt_refresh_token("super-secret-refresh-token")
    assert encrypted != "super-secret-refresh-token"
    assert decrypt_refresh_token(encrypted) == "super-secret-refresh-token"

    # Connect succeeds and returns safe status without tokens
    state = _connect_drive(client, trip_id, org_headers)
    status_resp = client.get(f"/trips/{trip_id}/drive/status", headers=mem_headers)
    assert status_resp.status_code == 200
    body = status_resp.json()
    assert body["connected"] is True
    assert body["google_email"] == "organizer@gmail.com"
    assert "refresh_token" not in str(body).lower()

    # Nonce replay rejected
    replay = client.get(f"/drive/oauth/callback?code=valid-auth-code&state={state}")
    assert replay.status_code == 400

    # Tampered state rejected
    tampered = state[:-1] + ("0" if state[-1] != "0" else "1")
    assert client.get(f"/drive/oauth/callback?code=valid-auth-code&state={tampered}").status_code == 400

    # Expired state rejected
    expired_state = _sign_state(
        {"trip_id": trip_id, "organizer_id": "u1", "nonce": "n-exp", "exp": int(datetime.now(timezone.utc).timestamp()) - 10}
    )
    assert client.get(f"/drive/oauth/callback?code=valid-auth-code&state={expired_state}").status_code == 400

    # Disconnect revokes token
    disc = client.delete(f"/trips/{trip_id}/drive", headers=org_headers)
    assert disc.status_code == 200
    assert "super-secret-refresh-token" in fake.revoked_tokens
    assert client.get(f"/trips/{trip_id}/drive/status", headers=org_headers).json()["connected"] is False


def test_drive_upload_validation_cross_trip_magic_bytes_and_delete_retry(client, monkeypatch):
    _configure_drive_env(monkeypatch)
    fake = FakeDriveClient()
    client.app.dependency_overrides[get_drive_client] = lambda: fake

    org_headers, _ = _register_and_auth(client, "Alice", "alice@example.com")
    other_headers, _ = _register_and_auth(client, "Eve", "eve@example.com")
    trip_id = _create_trip(client, org_headers, "Trip A")
    trip_b = _create_trip(client, other_headers, "Trip B")
    _connect_drive(client, trip_id, org_headers)

    # Invalid MIME and oversized memory rejected
    assert (
        client.post(
            f"/trips/{trip_id}/memories/upload-url",
            headers=org_headers,
            json={"filename": "bad.exe", "mime_type": "application/x-msdownload", "file_size_bytes": 100},
        ).status_code
        == 400
    )
    assert (
        client.post(
            f"/trips/{trip_id}/memories/upload-url",
            headers=org_headers,
            json={"filename": "huge.jpg", "mime_type": "image/jpeg", "file_size_bytes": 3 * 1024 * 1024},
        ).status_code
        == 400
    )

    # Valid resumable upload session targets Memories folder
    sess = client.post(
        f"/trips/{trip_id}/memories/upload-url",
        headers=org_headers,
        json={"filename": "beach.jpg", "mime_type": "image/jpeg", "file_size_bytes": 100},
    )
    assert sess.status_code == 200, sess.text
    assert fake.last_upload_kwargs["parent_folder_id"] == "mem_folder_1"

    # Wrong parent folder rejected
    fake.files["drive_wrong_parent"] = (
        DriveFileMetadata("drive_wrong_parent", "x.jpg", "image/jpeg", 20, ["other_folder"], False),
        b"\xff\xd8\xff" + b"0" * 17,
    )
    assert (
        client.post(
            f"/trips/{trip_id}/memories",
            headers=org_headers,
            json={
                "caption": "Wrong parent",
                "memory_date": "2026-12-27",
                "drive_file_id": "drive_wrong_parent",
                "mime_type": "image/jpeg",
                "file_size_bytes": 20,
            },
        ).status_code
        == 403
    )

    # Invalid magic bytes rejected and Drive file deleted
    fake.files["drive_bad_magic"] = (
        DriveFileMetadata("drive_bad_magic", "fake.jpg", "image/jpeg", 20, ["mem_folder_1"], False),
        b"NOT_A_JPEG_BYTES____",
    )
    assert (
        client.post(
            f"/trips/{trip_id}/memories",
            headers=org_headers,
            json={
                "caption": "Fake jpg",
                "memory_date": "2026-12-27",
                "drive_file_id": "drive_bad_magic",
                "mime_type": "image/jpeg",
                "file_size_bytes": 20,
            },
        ).status_code
        == 400
    )
    assert "drive_bad_magic" in fake.deleted_ids

    # Valid JPEG upload confirm succeeds
    jpeg_bytes = b"\xff\xd8\xff\xe0" + b"A" * 96
    fake.files["drive_valid_jpg"] = (
        DriveFileMetadata("drive_valid_jpg", "beach.jpg", "image/jpeg", len(jpeg_bytes), ["mem_folder_1"], False),
        jpeg_bytes,
    )
    created = client.post(
        f"/trips/{trip_id}/memories",
        headers=org_headers,
        json={
            "caption": "Sunset",
            "memory_date": "2026-12-27",
            "drive_file_id": "drive_valid_jpg",
            "mime_type": "image/jpeg",
            "file_size_bytes": len(jpeg_bytes),
        },
    )
    assert created.status_code == 201, created.text
    mem_id = created.json()["id"]
    assert created.json()["storage_provider"] == "google_drive"
    assert created.json()["download_url"] == f"/trips/{trip_id}/memories/{mem_id}/content"

    # Cross-trip link using same Drive file ID rejected
    assert (
        client.post(
            f"/trips/{trip_b}/memories",
            headers=other_headers,
            json={
                "caption": "Stolen",
                "memory_date": "2026-12-27",
                "drive_file_id": "drive_valid_jpg",
                "mime_type": "image/jpeg",
                "file_size_bytes": len(jpeg_bytes),
            },
        ).status_code
        == 409
    )

    # Unauthorized non-member download rejected
    assert client.get(f"/trips/{trip_id}/memories/{mem_id}/content", headers=other_headers).status_code == 403

    # Delete failure preserves DB row; retry succeeds
    fake.fail_delete = True
    assert client.delete(f"/trips/{trip_id}/memories/{mem_id}", headers=org_headers).status_code == 502
    assert len(client.get(f"/trips/{trip_id}/memories", headers=org_headers).json()) == 1

    fake.fail_delete = False
    assert client.delete(f"/trips/{trip_id}/memories/{mem_id}", headers=org_headers).status_code == 200
    assert len(client.get(f"/trips/{trip_id}/memories", headers=org_headers).json()) == 0


def test_drive_ticket_range_download_2mb_cap_and_416(client, monkeypatch):
    _configure_drive_env(monkeypatch)
    fake = FakeDriveClient()
    client.app.dependency_overrides[get_drive_client] = lambda: fake

    org_headers, _ = _register_and_auth(client, "Alice", "alice@example.com")
    trip_id = _create_trip(client, org_headers)
    _connect_drive(client, trip_id, org_headers)

    # 3.5 MB PDF exceeds single 2 MB response cap
    pdf_bytes = b"%PDF-1.4\n" + b"X" * (int(3.5 * 1024 * 1024) - 9)
    fake.files["drive_big_pdf"] = (
        DriveFileMetadata("drive_big_pdf", "ticket.pdf", "application/pdf", len(pdf_bytes), ["tkt_folder_1"], False),
        pdf_bytes,
    )
    t = client.post(
        f"/trips/{trip_id}/tickets",
        headers=org_headers,
        json={
            "title": "Flight PDF",
            "ticket_type": "flight",
            "travel_date": "2026-12-27",
            "drive_file_id": "drive_big_pdf",
            "mime_type": "application/pdf",
            "file_size_bytes": len(pdf_bytes),
        },
    )
    assert t.status_code == 201, t.text
    tid = t.json()["id"]

    # Unranged GET caps chunk at 2 MB with 206 Partial Content
    r1 = client.get(f"/trips/{trip_id}/tickets/{tid}/content", headers=org_headers)
    assert r1.status_code == 206
    assert len(r1.content) == RANGE_CHUNK_MAX_BYTES
    assert r1.headers["accept-ranges"] == "bytes"
    assert r1.headers["content-range"] == f"bytes 0-{RANGE_CHUNK_MAX_BYTES - 1}/{len(pdf_bytes)}"
    assert "private" in r1.headers["cache-control"]

    # Second range fetches remainder cleanly
    r2 = client.get(
        f"/trips/{trip_id}/tickets/{tid}/content",
        headers={**org_headers, "Range": f"bytes={RANGE_CHUNK_MAX_BYTES}-{len(pdf_bytes) - 1}"},
    )
    assert r2.status_code == 206
    assert r1.content + r2.content == pdf_bytes

    # Out-of-bounds range returns 416
    r416 = client.get(
        f"/trips/{trip_id}/tickets/{tid}/content",
        headers={**org_headers, "Range": f"bytes={len(pdf_bytes) + 100}-"},
    )
    assert r416.status_code == 416

    # Token refresh 401 marks Drive connection as error (simulate cache expiry first)
    from app.routers.drive import _invalidate_drive_token_cache
    _invalidate_drive_token_cache(trip_id)
    fake.fail_refresh_401 = True
    assert client.get(f"/trips/{trip_id}/tickets/{tid}/content", headers=org_headers).status_code == 401
    st = client.get(f"/trips/{trip_id}/drive/status", headers=org_headers).json()
    assert st["connected"] is False
    assert st["status"] == "error"


def test_parse_http_range_boundaries():
    start, end, partial = parse_http_range(None, 1000)
    assert (start, end, partial) == (0, 999, False)
    # Suffix range
    assert parse_http_range("bytes=-100", 1000) == (900, 999, True)
    # Open-ended range
    assert parse_http_range("bytes=500-", 1000) == (500, 999, True)
    # Out-of-bounds, empty file, multi-range, reversed, zero suffix, empty dash
    for bad_hdr, size in [
        ("bytes=1000-1200", 1000),
        ("bytes=0-10", 0),
        ("bytes=0-1, 2-3", 1000),
        ("bytes=200-100", 1000),
        ("bytes=-0", 1000),
        ("bytes=-", 1000),
    ]:
        with pytest.raises(HTTPException) as exc:
            parse_http_range(bad_hdr, size)
        assert exc.value.status_code == 416, f"Expected 416 for {bad_hdr!r} (size={size})"


def test_resumable_upload_rejects_non_google_location(monkeypatch):
    from unittest.mock import MagicMock, patch
    from app.storage import GoogleDriveStorageClient

    fake_resp = MagicMock(status_code=200, headers={"Location": "http://evil.example.com/upload"})
    fake_client = MagicMock()
    fake_client.__enter__.return_value.post.return_value = fake_resp

    with patch("app.storage.httpx.Client", return_value=fake_client):
        with pytest.raises(HTTPException) as exc:
            GoogleDriveStorageClient().create_resumable_upload_session(
                "tok", parent_folder_id="p1", filename="a.jpg", mime_type="image/jpeg", file_size_bytes=100
            )
        assert exc.value.status_code == 502


def test_download_file_range_strict_200_and_206_validation():
    from unittest.mock import MagicMock, patch
    from app.storage import GoogleDriveStorageClient

    full_body = bytes(range(256)) * 20  # 5120 bytes
    total = len(full_body)

    def _mock_get(status_code: int, content: bytes, headers: dict | None = None):
        fake_resp = MagicMock(status_code=status_code, content=content, headers=headers or {})
        fake_client = MagicMock()
        fake_client.__enter__.return_value.get.return_value = fake_resp
        return fake_client

    drive = GoogleDriveStorageClient()

    # 1. Non-zero range with upstream 200 full-file response extracts exact offset (no first-chunk substitution).
    with patch("app.storage.httpx.Client", return_value=_mock_get(200, full_body)):
        out = drive.download_file_range("tok", "file_1234", start=10, end=59, expected_total_size=total)
    assert out == full_body[10:60]

    # 2. First range with upstream 200 full-file response extracts exact first chunk.
    with patch("app.storage.httpx.Client", return_value=_mock_get(200, full_body)):
        out = drive.download_file_range("tok", "file_1234", start=0, end=49, expected_total_size=total)
    assert out == full_body[0:50]

    # 3. Non-zero range with valid upstream 206 Partial Content succeeds.
    with patch(
        "app.storage.httpx.Client",
        return_value=_mock_get(206, full_body[100:150], {"Content-Range": f"bytes 100-149/{total}"}),
    ):
        out = drive.download_file_range("tok", "file_1234", start=100, end=149, expected_total_size=total)
    assert out == full_body[100:150]

    # 4. Incorrect upstream Content-Range rejected (prevents returning first bytes for non-zero offset).
    for bad_cr in [f"bytes 0-49/{total}", f"bytes 100-149/{total + 1}", "invalid-header"]:
        with patch(
            "app.storage.httpx.Client",
            return_value=_mock_get(206, full_body[100:150], {"Content-Range": bad_cr}),
        ):
            with pytest.raises(HTTPException) as exc:
                drive.download_file_range("tok", "file_1234", start=100, end=149, expected_total_size=total)
            assert exc.value.status_code == 502

    # 5. Truncated upstream 206 and incomplete 200 bodies rejected.
    with patch(
        "app.storage.httpx.Client",
        return_value=_mock_get(206, full_body[100:120], {"Content-Range": f"bytes 100-149/{total}"}),
    ):
        with pytest.raises(HTTPException) as exc:
            drive.download_file_range("tok", "file_1234", start=100, end=149, expected_total_size=total)
        assert exc.value.status_code == 502

    with patch("app.storage.httpx.Client", return_value=_mock_get(200, full_body[:120])):
        with pytest.raises(HTTPException) as exc:
            drive.download_file_range("tok", "file_1234", start=100, end=149, expected_total_size=total)
        assert exc.value.status_code == 502

    # 6. Empty file body rejected cleanly.
    with patch("app.storage.httpx.Client", return_value=_mock_get(200, b"")):
        with pytest.raises(HTTPException) as exc:
            drive.download_file_range("tok", "file_1234", start=0, end=10, expected_total_size=0)
        assert exc.value.status_code == 502


def test_drive_5mb_pdf_three_chunk_download(client, monkeypatch):
    _configure_drive_env(monkeypatch)
    fake = FakeDriveClient()
    client.app.dependency_overrides[get_drive_client] = lambda: fake

    org_headers, _ = _register_and_auth(client, "Alice", "alice5mb@example.com")
    trip_id = _create_trip(client, org_headers)
    _connect_drive(client, trip_id, org_headers)

    size_5mb = 5 * 1024 * 1024
    pdf_bytes = b"%PDF-1.7\n" + (b"Z" * (size_5mb - 9))
    fake.files["drive_5mb_pdf"] = (
        DriveFileMetadata("drive_5mb_pdf", "big.pdf", "application/pdf", size_5mb, ["tkt_folder_1"], False),
        pdf_bytes,
    )
    t = client.post(
        f"/trips/{trip_id}/tickets",
        headers=org_headers,
        json={
            "title": "5MB PDF",
            "ticket_type": "flight",
            "travel_date": "2026-12-27",
            "drive_file_id": "drive_5mb_pdf",
            "mime_type": "application/pdf",
            "file_size_bytes": size_5mb,
        },
    )
    assert t.status_code == 201, t.text
    tid = t.json()["id"]

    collected = bytearray()
    offset = 0
    chunks = 0
    while offset < size_5mb:
        r = client.get(
            f"/trips/{trip_id}/tickets/{tid}/content",
            headers={**org_headers, "Range": f"bytes={offset}-{size_5mb - 1}"},
        )
        assert r.status_code == 206
        assert len(r.content) <= RANGE_CHUNK_MAX_BYTES
        collected.extend(r.content)
        offset += len(r.content)
        chunks += 1
    assert chunks == 3
    assert bytes(collected) == pdf_bytes


def test_production_drive_config_validation():
    base = dict(
        _env_file=None,
        environment="production",
        database_url="postgresql://u:p@host:6543/postgres?sslmode=require",
        jwt_secret="s" * 40,
        cors_origins="https://app.example.com",
        dev_return_reset_token=False,
    )
    # Partial config fails fast
    with pytest.raises(RuntimeError, match="must all be set together"):
        validate_production_settings(Settings(**base, google_oauth_client_id="cid"))

    # HTTP redirect fails fast
    with pytest.raises(RuntimeError, match="HTTPS"):
        validate_production_settings(
            Settings(
                **base,
                google_oauth_client_id="cid",
                google_oauth_client_secret="sec",
                google_oauth_redirect_uri="http://example.com/cb",
                drive_token_encryption_key=Fernet.generate_key().decode(),
            )
        )

    # Invalid Fernet key fails fast
    with pytest.raises(RuntimeError, match="Fernet"):
        validate_production_settings(
            Settings(
                **base,
                google_oauth_client_id="cid",
                google_oauth_client_secret="sec",
                google_oauth_redirect_uri="https://example.com/cb",
                drive_token_encryption_key="not-a-valid-fernet-key",
            )
        )
