import base64
from pathlib import Path

from fastapi import APIRouter, Depends, Header, HTTPException, Response, status
from sqlalchemy.orm import Session

from app.audit import record_audit
from app.config import get_settings
from app.db import get_db
from app.models import TripMemory, TripStop, User, new_uuid
from app.routers.drive import get_trip_drive_access_token
from app.schemas import (
    MediaDownloadUrlOut,
    MediaUploadUrlOut,
    MediaUploadUrlRequest,
    TripMemoryCreateRequest,
    TripMemoryOut,
)
from app.security import get_current_user, require_trip_member
from app.services import user_name_map
from app.storage import (
    MEMORY_ALLOWED_MIME,
    MEMORY_MAX_BYTES,
    RANGE_CHUNK_MAX_BYTES,
    GoogleDriveStorageClient,
    StorageClient,
    build_object_path,
    get_drive_client,
    get_storage_client,
    parse_http_range,
    sanitize_filename,
    validate_drive_file_id,
    validate_object_path,
    validate_upload_request,
    verify_and_inspect_drive_file,
    verify_and_inspect_uploaded_object,
    verify_magic_bytes,
)

router = APIRouter(prefix="/trips/{trip_id}/memories", tags=["memories"])

# Legacy dev-only folder (retained safely; new cloud uploads use Google Drive).
UPLOAD_DIR = Path("uploads/memories")


def _try_sign_legacy_download(object_path: str | None) -> tuple[str | None, object | None]:
    settings = get_settings()
    if not object_path or not settings.storage_configured:
        return None, None
    try:
        signed = get_storage_client().create_signed_download_url(
            settings.supabase_memories_bucket,
            object_path,
            settings.media_download_url_ttl_seconds,
        )
        return signed.download_url, signed.expires_at
    except HTTPException:
        return None, None


def _memory_to_out(
    m: TripMemory,
    names: dict[str, str],
    stop_titles: dict[str, str],
    *,
    sign_url: bool = True,
    legacy_b64_echo: str | None = None,
    storage: StorageClient | None = None,
) -> TripMemoryOut:
    dl_url = None
    dl_exp = None
    if m.storage_provider == "google_drive" and m.drive_file_id:
        dl_url = f"/trips/{m.trip_id}/memories/{m.id}/content"
    elif sign_url and m.object_path:
        if storage is not None:
            settings = get_settings()
            signed = storage.create_signed_download_url(
                settings.supabase_memories_bucket,
                m.object_path,
                settings.media_download_url_ttl_seconds,
            )
            dl_url, dl_exp = signed.download_url, signed.expires_at
        else:
            dl_url, dl_exp = _try_sign_legacy_download(m.object_path)

    return TripMemoryOut(
        id=m.id,
        trip_id=m.trip_id,
        author_id=m.author_id,
        author_name=names.get(m.author_id, "Member"),
        stop_id=m.stop_id,
        stop_title=stop_titles.get(m.stop_id) if m.stop_id else None,
        caption=m.caption,
        place=m.place,
        memory_date=m.memory_date,
        storage_provider=m.storage_provider,
        drive_file_id=m.drive_file_id,
        object_path=m.object_path,
        file_size_bytes=m.file_size_bytes,
        original_filename=m.original_filename,
        storage_status=m.storage_status,
        download_url=dl_url,
        download_url_expires_at=dl_exp,
        photo_base64=legacy_b64_echo,
        mime_type=m.mime_type,
        created_at=m.created_at,
    )


@router.post("/upload-url", response_model=MediaUploadUrlOut)
def create_memory_upload_url(
    trip_id: str,
    payload: MediaUploadUrlRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    drive: GoogleDriveStorageClient = Depends(get_drive_client),
) -> MediaUploadUrlOut:
    require_trip_member(db, trip_id, user.id)
    mime, ext = validate_upload_request(
        mime_type=payload.mime_type,
        file_size_bytes=payload.file_size_bytes,
        allowed_mime=MEMORY_ALLOWED_MIME,
        max_bytes=MEMORY_MAX_BYTES,
    )
    conn, access_token = get_trip_drive_access_token(db, trip_id, drive)
    if not conn.memories_folder_id:
        folders = drive.ensure_trip_folders(access_token, trip_id)
        conn.root_folder_id = folders.root_folder_id
        conn.trip_folder_id = folders.trip_folder_id
        conn.memories_folder_id = folders.memories_folder_id
        conn.tickets_folder_id = folders.tickets_folder_id
        db.commit()

    entity_id = payload.entity_id or new_uuid()
    object_path = build_object_path(trip_id, entity_id, ext)
    safe_name = sanitize_filename(payload.filename) or f"{entity_id}.{ext}"
    session = drive.create_resumable_upload_session(
        access_token,
        parent_folder_id=conn.memories_folder_id,
        filename=safe_name,
        mime_type=mime,
        file_size_bytes=payload.file_size_bytes,
    )
    return MediaUploadUrlOut(
        entity_id=entity_id,
        object_path=object_path,
        upload_url=session.upload_url,
        storage_provider="google_drive",
        mime_type=mime,
        file_size_bytes=payload.file_size_bytes,
        expires_at=session.expires_at,
    )


@router.get("", response_model=list[TripMemoryOut])
def list_memories(
    trip_id: str,
    stop_id: str | None = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[TripMemoryOut]:
    require_trip_member(db, trip_id, user.id)
    q = db.query(TripMemory).filter(TripMemory.trip_id == trip_id)
    if stop_id:
        q = q.filter(TripMemory.stop_id == stop_id)
    rows = q.order_by(TripMemory.memory_date.desc(), TripMemory.created_at.desc()).all()
    names = user_name_map(db, {r.author_id for r in rows})
    stop_ids = {r.stop_id for r in rows if r.stop_id}
    stop_titles = (
        {s.id: s.title for s in db.query(TripStop).filter(TripStop.id.in_(stop_ids)).all()}
        if stop_ids
        else {}
    )
    settings = get_settings()
    has_legacy_supabase = any(r.storage_provider == "supabase" and r.object_path for r in rows)
    storage = get_storage_client() if (settings.storage_configured and has_legacy_supabase) else None
    return [_memory_to_out(r, names, stop_titles, storage=storage) for r in rows]


@router.get("/{memory_id}/content")
def download_memory_content(
    trip_id: str,
    memory_id: str,
    range_header: str | None = Header(default=None, alias="Range"),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    drive: GoogleDriveStorageClient = Depends(get_drive_client),
) -> Response:
    require_trip_member(db, trip_id, user.id)
    mem = db.query(TripMemory).filter(TripMemory.id == memory_id, TripMemory.trip_id == trip_id).first()
    if not mem or not mem.drive_file_id or mem.storage_provider != "google_drive":
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Google Drive photo not found.")

    _conn, access_token = get_trip_drive_access_token(db, trip_id, drive)
    total_size = mem.file_size_bytes or 0
    if total_size <= 0:
        meta = drive.get_file_metadata(access_token, mem.drive_file_id)
        if meta is None or meta.trashed:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Photo not found in Google Drive.")
        total_size = meta.size_bytes

    start, end, is_partial = parse_http_range(
        range_header, total_size, max_chunk_bytes=RANGE_CHUNK_MAX_BYTES
    )
    chunk = drive.download_file_range(
        access_token,
        mem.drive_file_id,
        start=start,
        end=end,
        expected_total_size=total_size,
    )
    if not chunk:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Stored photo returned empty content.")
    actual_end = start + len(chunk) - 1
    headers = {
        "Accept-Ranges": "bytes",
        "Content-Length": str(len(chunk)),
        "Cache-Control": "private, max-age=86400",
    }
    if is_partial or range_header:
        headers["Content-Range"] = f"bytes {start}-{actual_end}/{total_size}"
        return Response(
            content=chunk,
            status_code=status.HTTP_206_PARTIAL_CONTENT,
            media_type=mem.mime_type or "application/octet-stream",
            headers=headers,
        )
    return Response(
        content=chunk,
        status_code=status.HTTP_200_OK,
        media_type=mem.mime_type or "application/octet-stream",
        headers=headers,
    )


@router.get("/{memory_id}/download-url", response_model=MediaDownloadUrlOut)
def get_memory_download_url(
    trip_id: str,
    memory_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MediaDownloadUrlOut:
    require_trip_member(db, trip_id, user.id)
    mem = db.query(TripMemory).filter(TripMemory.id == memory_id, TripMemory.trip_id == trip_id).first()
    if not mem:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Memory not found.")
    if mem.storage_provider == "google_drive" and mem.drive_file_id:
        from datetime import datetime, timedelta, timezone

        ttl = get_settings().media_download_url_ttl_seconds
        return MediaDownloadUrlOut(
            id=mem.id,
            download_url=f"/trips/{trip_id}/memories/{mem.id}/content",
            mime_type=mem.mime_type,
            expires_at=datetime.now(timezone.utc) + timedelta(seconds=ttl),
        )
    if not mem.object_path:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Cloud photo not found.")
    settings = get_settings()
    signed = get_storage_client().create_signed_download_url(
        settings.supabase_memories_bucket,
        mem.object_path,
        settings.media_download_url_ttl_seconds,
    )
    return MediaDownloadUrlOut(
        id=mem.id,
        download_url=signed.download_url,
        mime_type=mem.mime_type,
        expires_at=signed.expires_at,
    )


@router.post("", response_model=TripMemoryOut, status_code=status.HTTP_201_CREATED)
def create_memory(
    trip_id: str,
    payload: TripMemoryCreateRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    drive: GoogleDriveStorageClient = Depends(get_drive_client),
) -> TripMemoryOut:
    require_trip_member(db, trip_id, user.id)
    stop_title: str | None = None
    if payload.stop_id:
        stop = db.query(TripStop).filter(TripStop.id == payload.stop_id, TripStop.trip_id == trip_id).first()
        if not stop:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST, detail="Selected stop does not belong to this trip."
            )
        stop_title = stop.title

    mem_id = payload.id or new_uuid()

    if payload.id:
        existing_id = db.get(TripMemory, payload.id)
        if existing_id:
            if existing_id.trip_id != trip_id:
                raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Memory ID conflict.")
            stop_titles = {existing_id.stop_id: stop_title} if existing_id.stop_id and stop_title else {}
            return _memory_to_out(existing_id, {user.id: user.full_name}, stop_titles, sign_url=False)

    if payload.drive_file_id:
        safe_id = validate_drive_file_id(payload.drive_file_id)
        existing_drv = db.query(TripMemory).filter(TripMemory.drive_file_id == safe_id).first()
        if existing_drv:
            if existing_drv.trip_id != trip_id:
                raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Drive file ID already linked to another trip.")
            stop_titles = {existing_drv.stop_id: stop_title} if existing_drv.stop_id and stop_title else {}
            return _memory_to_out(existing_drv, {user.id: user.full_name}, stop_titles, sign_url=False)

    if payload.object_path:
        existing_obj = db.query(TripMemory).filter(TripMemory.object_path == payload.object_path.strip()).first()
        if existing_obj:
            if existing_obj.trip_id != trip_id:
                raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Media object conflict.")
            stop_titles = {existing_obj.stop_id: stop_title} if existing_obj.stop_id and stop_title else {}
            return _memory_to_out(existing_obj, {user.id: user.full_name}, stop_titles, sign_url=False)

    settings = get_settings()
    filename = None
    object_path = None
    drive_file_id = None
    storage_provider = "none"
    file_size = None
    orig_name = sanitize_filename(payload.original_filename)
    storage_status = "none"
    mime = None
    legacy_b64_echo = None
    storage: StorageClient | None = None

    if payload.drive_file_id:
        declared_size = payload.file_size_bytes or 1
        mime, _ = validate_upload_request(
            mime_type=payload.mime_type or "image/jpeg",
            file_size_bytes=declared_size,
            allowed_mime=MEMORY_ALLOWED_MIME,
            max_bytes=MEMORY_MAX_BYTES,
        )
        conn, access_token = get_trip_drive_access_token(db, trip_id, drive)
        if not conn.memories_folder_id:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Trip Google Drive folders are not initialized.",
            )
        meta = verify_and_inspect_drive_file(
            drive,
            access_token,
            drive_file_id=payload.drive_file_id,
            expected_parent_folder_id=conn.memories_folder_id,
            expected_mime_type=mime,
            max_bytes=MEMORY_MAX_BYTES,
        )
        drive_file_id = meta.id
        storage_provider = "google_drive"
        file_size = meta.size_bytes
        storage_status = "ready"
        orig_name = orig_name or sanitize_filename(meta.name)
    elif payload.object_path:
        storage = get_storage_client()
        declared_size = payload.file_size_bytes or 1
        mime, _ = validate_upload_request(
            mime_type=payload.mime_type or "image/jpeg",
            file_size_bytes=declared_size,
            allowed_mime=MEMORY_ALLOWED_MIME,
            max_bytes=MEMORY_MAX_BYTES,
        )
        object_path = validate_object_path(trip_id, mem_id, payload.object_path)
        info = verify_and_inspect_uploaded_object(
            storage,
            bucket=settings.supabase_memories_bucket,
            object_path=object_path,
            mime_type=mime,
            max_bytes=MEMORY_MAX_BYTES,
        )
        file_size = info.size_bytes
        storage_provider = "supabase"
        storage_status = "ready"
    elif payload.photo_base64:
        if settings.is_production:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Inline base64 uploads are disabled in production; use /upload-url.",
            )
        try:
            raw = base64.b64decode(payload.photo_base64, validate=True)
        except Exception as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid photo data.") from exc
        mime, ext = validate_upload_request(
            mime_type=payload.mime_type or "image/jpeg",
            file_size_bytes=len(raw),
            allowed_mime=MEMORY_ALLOWED_MIME,
            max_bytes=MEMORY_MAX_BYTES,
        )
        if not verify_magic_bytes(raw[:16], mime):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Photo content does not match the declared file type.",
            )
        UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
        filename = f"{mem_id}.{ext}"
        (UPLOAD_DIR / filename).write_bytes(raw)
        file_size = len(raw)
        storage_provider = "legacy_local"
        storage_status = "legacy_local"
        legacy_b64_echo = payload.photo_base64

    mem = TripMemory(
        id=mem_id,
        trip_id=trip_id,
        author_id=user.id,
        stop_id=payload.stop_id,
        caption=payload.caption.strip(),
        place=payload.place.strip() if payload.place else None,
        memory_date=payload.memory_date,
        photo_filename=filename,
        object_path=object_path,
        storage_provider=storage_provider,
        drive_file_id=drive_file_id,
        file_size_bytes=file_size,
        original_filename=orig_name,
        storage_status=storage_status,
        mime_type=mime,
    )
    db.add(mem)
    db.flush()
    record_audit(
        db,
        trip_id=trip_id,
        entity_type="memory",
        entity_id=mem.id,
        action="created",
        actor_id=user.id,
        new_value={"place": mem.place, "stop_id": mem.stop_id, "storage_provider": storage_provider},
    )
    db.commit()
    db.refresh(mem)
    stop_titles = {payload.stop_id: stop_title} if payload.stop_id and stop_title else {}
    return _memory_to_out(
        mem,
        {user.id: user.full_name},
        stop_titles,
        sign_url=bool(object_path),
        legacy_b64_echo=legacy_b64_echo,
        storage=storage,
    )


@router.delete("/{memory_id}")
def delete_memory(
    trip_id: str,
    memory_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    drive: GoogleDriveStorageClient = Depends(get_drive_client),
) -> dict:
    membership = require_trip_member(db, trip_id, user.id)
    mem = db.query(TripMemory).filter(TripMemory.id == memory_id, TripMemory.trip_id == trip_id).first()
    if not mem:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Memory not found.")
    if mem.author_id != user.id and membership.role != "organizer":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="Only the author or organizer can delete this memory."
        )
    if mem.storage_provider == "google_drive" and mem.drive_file_id:
        _conn, access_token = get_trip_drive_access_token(db, trip_id, drive)
        # Delete Drive file first so DB row remains intact for safe retry on failure.
        drive.delete_file(access_token, mem.drive_file_id)
    elif mem.storage_provider == "supabase" and mem.object_path:
        settings = get_settings()
        get_storage_client().delete_object(settings.supabase_memories_bucket, mem.object_path)
    db.delete(mem)
    db.commit()
    return {"ok": True}
