import base64
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.audit import record_audit
from app.config import get_settings
from app.db import get_db
from app.models import TripMemory, TripStop, User, new_uuid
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
    StorageClient,
    build_object_path,
    get_storage_client,
    sanitize_filename,
    validate_object_path,
    validate_upload_request,
    verify_and_inspect_uploaded_object,
    verify_magic_bytes,
)

router = APIRouter(prefix="/trips/{trip_id}/memories", tags=["memories"])

# Legacy dev-only folder (read/retained safely; new cloud uploads use Supabase Storage).
UPLOAD_DIR = Path("uploads/memories")


def _try_sign_download(object_path: str | None) -> tuple[str | None, object | None]:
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
    if sign_url and m.object_path:
        if storage is not None:
            settings = get_settings()
            signed = storage.create_signed_download_url(
                settings.supabase_memories_bucket,
                m.object_path,
                settings.media_download_url_ttl_seconds,
            )
            dl_url, dl_exp = signed.download_url, signed.expires_at
        else:
            dl_url, dl_exp = _try_sign_download(m.object_path)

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
        object_path=m.object_path,
        file_size_bytes=m.file_size_bytes,
        original_filename=m.original_filename,
        storage_status=m.storage_status,
        download_url=dl_url,
        download_url_expires_at=dl_exp,
        # Never return base64 in list responses; only echo on legacy non-prod POST if caller sent it.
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
    storage: StorageClient = Depends(get_storage_client),
) -> MediaUploadUrlOut:
    require_trip_member(db, trip_id, user.id)
    mime, ext = validate_upload_request(
        mime_type=payload.mime_type,
        file_size_bytes=payload.file_size_bytes,
        allowed_mime=MEMORY_ALLOWED_MIME,
        max_bytes=MEMORY_MAX_BYTES,
    )
    entity_id = payload.entity_id or new_uuid()
    object_path = build_object_path(trip_id, entity_id, ext)
    settings = get_settings()
    signed = storage.create_signed_upload_url(
        settings.supabase_memories_bucket,
        object_path,
        settings.media_upload_url_ttl_seconds,
    )
    return MediaUploadUrlOut(
        entity_id=entity_id,
        object_path=object_path,
        upload_url=signed.upload_url,
        mime_type=mime,
        file_size_bytes=payload.file_size_bytes,
        expires_at=signed.expires_at,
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
    storage = get_storage_client() if (settings.storage_configured and any(r.object_path for r in rows)) else None
    return [_memory_to_out(r, names, stop_titles, storage=storage) for r in rows]


@router.get("/{memory_id}/download-url", response_model=MediaDownloadUrlOut)
def get_memory_download_url(
    trip_id: str,
    memory_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    storage: StorageClient = Depends(get_storage_client),
) -> MediaDownloadUrlOut:
    require_trip_member(db, trip_id, user.id)
    mem = db.query(TripMemory).filter(TripMemory.id == memory_id, TripMemory.trip_id == trip_id).first()
    if not mem or not mem.object_path:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Cloud photo not found.")
    settings = get_settings()
    signed = storage.create_signed_download_url(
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

    # Idempotent retry guard for both ID and object_path.
    if payload.id:
        existing_id = db.get(TripMemory, payload.id)
        if existing_id:
            if existing_id.trip_id != trip_id:
                raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Memory ID conflict.")
            stop_titles = {existing_id.stop_id: stop_title} if existing_id.stop_id and stop_title else {}
            return _memory_to_out(existing_id, {user.id: user.full_name}, stop_titles, sign_url=False)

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
    file_size = None
    orig_name = sanitize_filename(payload.original_filename)
    storage_status = "none"
    mime = None
    legacy_b64_echo = None
    storage: StorageClient | None = None

    if payload.object_path:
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
        new_value={"place": mem.place, "stop_id": mem.stop_id, "storage_status": storage_status},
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
) -> dict:
    membership = require_trip_member(db, trip_id, user.id)
    mem = db.query(TripMemory).filter(TripMemory.id == memory_id, TripMemory.trip_id == trip_id).first()
    if not mem:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Memory not found.")
    if mem.author_id != user.id and membership.role != "organizer":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="Only the author or organizer can delete this memory."
        )
    if mem.object_path:
        settings = get_settings()
        # Delete cloud object first so DB row remains if storage fails (prevents orphaned objects).
        get_storage_client().delete_object(settings.supabase_memories_bucket, mem.object_path)
    # Legacy local files are intentionally preserved on disk per migration safety rules.
    db.delete(mem)
    db.commit()
    return {"ok": True}
