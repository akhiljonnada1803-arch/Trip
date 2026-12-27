from datetime import datetime, timedelta, timezone

import pytest
from fastapi import HTTPException, status

from app.config import get_settings
from app.storage import (
    SignedDownloadResult,
    SignedUploadResult,
    StorageClient,
    StoredObjectInfo,
    get_storage_client,
    sanitize_filename,
)


class FakeStorageClient(StorageClient):
    """In-memory Supabase Storage mock for offline unit testing."""

    def __init__(self):
        self.objects: dict[tuple[str, str], tuple[bytes, str]] = {}
        self.deleted: list[tuple[str, str]] = []
        self.sign_count = 0
        self.fail_next_delete = False

    def create_signed_upload_url(self, bucket: str, object_path: str, expires_in: int) -> SignedUploadResult:
        exp = datetime.now(timezone.utc) + timedelta(seconds=expires_in)
        return SignedUploadResult(
            upload_url=f"https://fake-supabase.local/storage/v1/object/upload/sign/{bucket}/{object_path}?token=up-tok",
            expires_at=exp,
        )

    def create_signed_download_url(self, bucket: str, object_path: str, expires_in: int) -> SignedDownloadResult:
        if (bucket, object_path) not in self.objects:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Stored file not found.")
        self.sign_count += 1
        exp = datetime.now(timezone.utc) + timedelta(seconds=expires_in)
        return SignedDownloadResult(
            download_url=f"https://fake-supabase.local/signed/{bucket}/{object_path}?n={self.sign_count}",
            expires_at=exp,
        )

    def head_object(self, bucket: str, object_path: str) -> StoredObjectInfo | None:
        item = self.objects.get((bucket, object_path))
        if item is None:
            return None
        data, ctype = item
        return StoredObjectInfo(size_bytes=len(data), content_type=ctype)

    def read_object_prefix(self, bucket: str, object_path: str, num_bytes: int = 16) -> bytes:
        item = self.objects.get((bucket, object_path))
        if item is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Uploaded object not found.")
        return item[0][:num_bytes]

    def delete_object(self, bucket: str, object_path: str) -> None:
        if self.fail_next_delete:
            self.fail_next_delete = False
            raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="Storage delete failed.")
        self.deleted.append((bucket, object_path))
        self.objects.pop((bucket, object_path), None)


def _setup(client, monkeypatch):
    fake = FakeStorageClient()
    monkeypatch.setenv("SUPABASE_URL", "https://fake-supabase.local")
    monkeypatch.setenv("SUPABASE_SERVICE_ROLE_KEY", "test-service-role-key-never-exposed")
    get_settings.cache_clear()
    client.app.dependency_overrides[get_storage_client] = lambda: fake
    monkeypatch.setattr("app.routers.memories.get_storage_client", lambda: fake)
    monkeypatch.setattr("app.routers.tickets.get_storage_client", lambda: fake)
    monkeypatch.setattr("app.routers.trips.get_storage_client", lambda: fake)

    a = client.post("/auth/register", json={"full_name": "Alice", "email": "s-alice@ex.com", "password": "password123"}).json()
    b = client.post("/auth/register", json={"full_name": "Bob", "email": "s-bob@ex.com", "password": "password123"}).json()
    c = client.post("/auth/register", json={"full_name": "Eve", "email": "s-eve@ex.com", "password": "password123"}).json()
    ah = {"Authorization": f"Bearer {a['access_token']}"}
    bh = {"Authorization": f"Bearer {b['access_token']}"}
    ch = {"Authorization": f"Bearer {c['access_token']}"}
    trip = client.post(
        "/trips",
        headers=ah,
        json={"name": "Araku", "destination": "Araku", "start_date": "2026-12-27", "end_date": "2026-12-29"},
    ).json()
    inv = client.post(f"/trips/{trip['id']}/invitations", headers=ah, json={}).json()
    client.post("/invitations/accept", headers=bh, json={"token": inv["token"]})
    return trip["id"], ah, bh, ch, fake


def test_filename_sanitization():
    assert sanitize_filename("../../etc/passwd") == "passwd"
    assert sanitize_filename("C:\\Users\\a\\my ticket (1).pdf") == "my_ticket_1_.pdf"
    assert sanitize_filename("...") is None


def test_memory_signed_upload_metadata_list_refresh_and_delete(client, monkeypatch):
    tid, ah, bh, ch, fake = _setup(client, monkeypatch)

    # Unauthorized & non-member rejected.
    req = {"filename": "../sunset.jpg", "mime_type": "image/jpeg", "file_size_bytes": 1200}
    assert client.post(f"/trips/{tid}/memories/upload-url", json=req).status_code == 401
    assert client.post(f"/trips/{tid}/memories/upload-url", headers=ch, json=req).status_code == 403

    # Invalid MIME & oversized rejected.
    assert client.post(
        f"/trips/{tid}/memories/upload-url", headers=ah, json={**req, "mime_type": "application/pdf"}
    ).status_code == 400
    assert client.post(
        f"/trips/{tid}/memories/upload-url", headers=ah, json={**req, "file_size_bytes": 3 * 1024 * 1024}
    ).status_code == 400

    # New /upload-url requests now require Google Drive (replaces Supabase Storage).
    up = client.post(f"/trips/{tid}/memories/upload-url", headers=ah, json=req)
    assert up.status_code == 503
    assert "Google Drive" in up.json()["detail"]

    # Legacy Supabase object_path confirmation/read/refresh/delete stays backward-compatible.
    entity_id = "11111111-1111-1111-1111-111111111111"
    object_path = f"{tid}/{entity_id}.jpg"
    confirm_payload = {
        "id": entity_id,
        "caption": "Valley fog",
        "memory_date": "2026-12-28",
        "object_path": object_path,
        "mime_type": "image/jpeg",
        "file_size_bytes": 1200,
        "original_filename": req["filename"],
    }
    assert client.post(f"/trips/{tid}/memories", headers=ah, json=confirm_payload).status_code == 400

    # Simulate direct binary upload with valid JPEG magic bytes.
    fake.objects[("trip-memories", object_path)] = (b"\xff\xd8\xff\xe0" + b"x" * 100, "image/jpeg")
    created = client.post(f"/trips/{tid}/memories", headers=ah, json=confirm_payload)
    assert created.status_code == 201, created.text
    mem = created.json()
    assert mem["storage_status"] == "ready"
    assert mem["storage_provider"] == "supabase"
    assert mem["original_filename"] == "sunset.jpg"
    assert mem["photo_base64"] is None
    assert mem["download_url"].startswith("https://fake-supabase.local/signed/")

    # Duplicate upload confirmation is idempotent (no duplicate record).
    dup = client.post(f"/trips/{tid}/memories", headers=ah, json=confirm_payload)
    assert dup.status_code in (200, 201)
    assert dup.json()["id"] == mem["id"]

    # List endpoint returns metadata + signed URL ONLY (zero base64).
    listed = client.get(f"/trips/{tid}/memories", headers=bh)
    assert listed.status_code == 200
    assert len(listed.json()) == 1
    assert listed.json()[0]["photo_base64"] is None
    assert listed.json()[0]["download_url"] is not None

    # Signed download URL refresh works for members and blocks outsiders.
    assert client.get(f"/trips/{tid}/memories/{mem['id']}/download-url", headers=ch).status_code == 403
    refreshed = client.get(f"/trips/{tid}/memories/{mem['id']}/download-url", headers=bh)
    assert refreshed.status_code == 200
    assert refreshed.json()["download_url"] != mem["download_url"]

    # Partial delete failure leaves metadata row intact so storage object isn't orphaned.
    fake.fail_next_delete = True
    assert client.delete(f"/trips/{tid}/memories/{mem['id']}", headers=ah).status_code == 502
    assert len(client.get(f"/trips/{tid}/memories", headers=ah).json()) == 1

    # Successful delete removes storage object AND metadata row.
    assert client.delete(f"/trips/{tid}/memories/{mem['id']}", headers=ah).status_code == 200
    assert ("trip-memories", object_path) in fake.deleted
    assert client.get(f"/trips/{tid}/memories", headers=ah).json() == []


def test_ticket_pdf_magic_bytes_oversized_and_cross_trip_blocked(client, monkeypatch):
    tid, ah, bh, ch, fake = _setup(client, monkeypatch)

    # Create a second trip to verify cross-trip object path rejection.
    t2 = client.post(
        "/trips",
        headers=ch,
        json={"name": "Goa", "destination": "Goa", "start_date": "2026-12-27", "end_date": "2026-12-29"},
    ).json()["id"]

    # Ticket /upload-url also requires Google Drive now.
    assert (
        client.post(
            f"/trips/{tid}/tickets/upload-url",
            headers=ah,
            json={"filename": "train.pdf", "mime_type": "application/pdf", "file_size_bytes": 500},
        ).status_code
        == 503
    )

    entity_id = "22222222-2222-2222-2222-222222222222"
    up = {"entity_id": entity_id, "object_path": f"{tid}/{entity_id}.pdf"}

    # Fake executable disguised as PDF -> rejected and deleted from storage immediately.
    fake.objects[("trip-tickets", up["object_path"])] = (b"MZ\x90\x00not-a-pdf", "application/pdf")
    bad_sig = client.post(
        f"/trips/{tid}/tickets",
        headers=ah,
        json={
            "id": up["entity_id"],
            "title": "Fake PDF",
            "ticket_type": "train",
            "travel_date": "2026-12-28",
            "object_path": up["object_path"],
            "mime_type": "application/pdf",
            "file_size_bytes": 500,
        },
    )
    assert bad_sig.status_code == 400
    assert ("trip-tickets", up["object_path"]) not in fake.objects

    # Valid PDF uploaded, but Trip 2 cannot steal Trip 1's object_path.
    fake.objects[("trip-tickets", up["object_path"])] = (b"%PDF-1.7\ncontent", "application/pdf")
    cross = client.post(
        f"/trips/{t2}/tickets",
        headers=ch,
        json={
            "title": "Stolen",
            "ticket_type": "train",
            "travel_date": "2026-12-28",
            "object_path": up["object_path"],
            "mime_type": "application/pdf",
            "file_size_bytes": 16,
        },
    )
    assert cross.status_code == 400

    # Valid confirmation on Trip 1 succeeds; metadata-only list returns signed URL.
    ok = client.post(
        f"/trips/{tid}/tickets",
        headers=ah,
        json={
            "id": up["entity_id"],
            "title": "Train Ticket",
            "ticket_type": "train",
            "travel_date": "2026-12-28",
            "object_path": up["object_path"],
            "mime_type": "application/pdf",
            "file_size_bytes": 16,
            "original_filename": "train.pdf",
        },
    )
    assert ok.status_code == 201, ok.text
    assert ok.json()["attachment_base64"] is None
    assert ok.json()["download_url"] is not None

    # Oversized upload rejected at storage verification stage & cleaned up.
    entity_id_2 = "33333333-3333-3333-3333-333333333333"
    up2 = {"entity_id": entity_id_2, "object_path": f"{tid}/{entity_id_2}.pdf"}
    fake.objects[("trip-tickets", up2["object_path"])] = (b"%PDF-1.7" + b"0" * (6 * 1024 * 1024), "application/pdf")
    too_big = client.post(
        f"/trips/{tid}/tickets",
        headers=ah,
        json={
            "id": up2["entity_id"],
            "title": "Too big",
            "ticket_type": "train",
            "travel_date": "2026-12-28",
            "object_path": up2["object_path"],
            "mime_type": "application/pdf",
            "file_size_bytes": 100,
        },
    )
    assert too_big.status_code == 400
    assert ("trip-tickets", up2["object_path"]) not in fake.objects

    # Deleting the trip cleans up remaining ticket storage object.
    assert client.delete(f"/trips/{tid}", headers=ah).status_code == 200
    assert ("trip-tickets", up["object_path"]) in fake.deleted
