import base64
from pathlib import Path

from fastapi import APIRouter, Depends, Header, HTTPException, Response, status
from sqlalchemy.orm import Session

from app.audit import record_audit
from app.config import get_settings
from app.db import get_db
from app.models import TripTicket, User, new_uuid
from app.routers.drive import get_trip_drive_access_token
from app.schemas import (
    MediaDownloadUrlOut,
    MediaUploadUrlOut,
    MediaUploadUrlRequest,
    TripTicketCreateRequest,
    TripTicketOut,
)
from app.security import get_current_user, require_trip_member
from app.services import user_name_map
from app.storage import (
    RANGE_CHUNK_MAX_BYTES,
    TICKET_ALLOWED_MIME,
    TICKET_MAX_BYTES,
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

router = APIRouter(prefix="/trips/{trip_id}/tickets", tags=["tickets"])

# Legacy dev-only folder (retained safely; new cloud uploads use Google Drive).
UPLOAD_DIR = Path("uploads/tickets")


def _try_sign_legacy_download(object_path: str | None) -> tuple[str | None, object | None]:
    settings = get_settings()
    if not object_path or not settings.storage_configured:
        return None, None
    try:
        signed = get_storage_client().create_signed_download_url(
            settings.supabase_tickets_bucket,
            object_path,
            settings.media_download_url_ttl_seconds,
        )
        return signed.download_url, signed.expires_at
    except HTTPException:
        return None, None


def _ticket_to_out(
    t: TripTicket,
    names: dict[str, str],
    *,
    sign_url: bool = True,
    legacy_b64_echo: str | None = None,
    storage: StorageClient | None = None,
) -> TripTicketOut:
    dl_url = None
    dl_exp = None
    if t.storage_provider == "google_drive" and t.drive_file_id:
        dl_url = f"/trips/{t.trip_id}/tickets/{t.id}/content"
    elif sign_url and t.object_path:
        if storage is not None:
            settings = get_settings()
            signed = storage.create_signed_download_url(
                settings.supabase_tickets_bucket,
                t.object_path,
                settings.media_download_url_ttl_seconds,
            )
            dl_url, dl_exp = signed.download_url, signed.expires_at
        else:
            dl_url, dl_exp = _try_sign_legacy_download(t.object_path)

    return TripTicketOut(
        id=t.id,
        trip_id=t.trip_id,
        added_by=t.added_by,
        added_by_name=names.get(t.added_by, "Member"),
        title=t.title,
        ticket_type=t.ticket_type,
        provider=t.provider,
        pnr_or_ref=t.pnr_or_ref,
        travel_date=t.travel_date,
        travel_time=t.travel_time,
        notes=t.notes,
        storage_provider=t.storage_provider,
        drive_file_id=t.drive_file_id,
        object_path=t.object_path,
        file_size_bytes=t.file_size_bytes,
        original_filename=t.original_filename,
        storage_status=t.storage_status,
        download_url=dl_url,
        download_url_expires_at=dl_exp,
        attachment_base64=legacy_b64_echo,
        mime_type=t.mime_type,
        created_at=t.created_at,
    )


@router.post("/upload-url", response_model=MediaUploadUrlOut)
def create_ticket_upload_url(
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
        allowed_mime=TICKET_ALLOWED_MIME,
        max_bytes=TICKET_MAX_BYTES,
    )
    conn, access_token = get_trip_drive_access_token(db, trip_id, drive)
    if not conn.tickets_folder_id:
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
        parent_folder_id=conn.tickets_folder_id,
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


@router.get("", response_model=list[TripTicketOut])
def list_tickets(
    trip_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[TripTicketOut]:
    require_trip_member(db, trip_id, user.id)
    rows = (
        db.query(TripTicket)
        .filter(TripTicket.trip_id == trip_id)
        .order_by(TripTicket.travel_date.asc(), TripTicket.created_at.asc())
        .all()
    )
    names = user_name_map(db, {r.added_by for r in rows})
    settings = get_settings()
    has_legacy_supabase = any(r.storage_provider == "supabase" and r.object_path for r in rows)
    storage = get_storage_client() if (settings.storage_configured and has_legacy_supabase) else None
    return [_ticket_to_out(r, names, storage=storage) for r in rows]


@router.get("/{ticket_id}/content")
def download_ticket_content(
    trip_id: str,
    ticket_id: str,
    range_header: str | None = Header(default=None, alias="Range"),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    drive: GoogleDriveStorageClient = Depends(get_drive_client),
) -> Response:
    require_trip_member(db, trip_id, user.id)
    ticket = db.query(TripTicket).filter(TripTicket.id == ticket_id, TripTicket.trip_id == trip_id).first()
    if not ticket or not ticket.drive_file_id or ticket.storage_provider != "google_drive":
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Google Drive ticket attachment not found.")

    _conn, access_token = get_trip_drive_access_token(db, trip_id, drive)
    total_size = ticket.file_size_bytes or 0
    if total_size <= 0:
        meta = drive.get_file_metadata(access_token, ticket.drive_file_id)
        if meta is None or meta.trashed:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Ticket file not found in Google Drive.")
        total_size = meta.size_bytes

    start, end, is_partial = parse_http_range(
        range_header, total_size, max_chunk_bytes=RANGE_CHUNK_MAX_BYTES
    )
    chunk = drive.download_file_range(
        access_token,
        ticket.drive_file_id,
        start=start,
        end=end,
        expected_total_size=total_size,
    )
    if not chunk:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Stored ticket returned empty content.")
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
            media_type=ticket.mime_type or "application/octet-stream",
            headers=headers,
        )
    return Response(
        content=chunk,
        status_code=status.HTTP_200_OK,
        media_type=ticket.mime_type or "application/octet-stream",
        headers=headers,
    )


@router.get("/{ticket_id}/download-url", response_model=MediaDownloadUrlOut)
def get_ticket_download_url(
    trip_id: str,
    ticket_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MediaDownloadUrlOut:
    require_trip_member(db, trip_id, user.id)
    ticket = db.query(TripTicket).filter(TripTicket.id == ticket_id, TripTicket.trip_id == trip_id).first()
    if not ticket:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Ticket not found.")
    if ticket.storage_provider == "google_drive" and ticket.drive_file_id:
        from datetime import datetime, timedelta, timezone

        ttl = get_settings().media_download_url_ttl_seconds
        return MediaDownloadUrlOut(
            id=ticket.id,
            download_url=f"/trips/{trip_id}/tickets/{ticket.id}/content",
            mime_type=ticket.mime_type,
            expires_at=datetime.now(timezone.utc) + timedelta(seconds=ttl),
        )
    if not ticket.object_path:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Cloud ticket attachment not found.")
    settings = get_settings()
    signed = get_storage_client().create_signed_download_url(
        settings.supabase_tickets_bucket,
        ticket.object_path,
        settings.media_download_url_ttl_seconds,
    )
    return MediaDownloadUrlOut(
        id=ticket.id,
        download_url=signed.download_url,
        mime_type=ticket.mime_type,
        expires_at=signed.expires_at,
    )


@router.post("", response_model=TripTicketOut, status_code=status.HTTP_201_CREATED)
def create_ticket(
    trip_id: str,
    payload: TripTicketCreateRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    drive: GoogleDriveStorageClient = Depends(get_drive_client),
) -> TripTicketOut:
    require_trip_member(db, trip_id, user.id)
    tid = payload.id or new_uuid()

    if payload.id:
        existing_id = db.get(TripTicket, payload.id)
        if existing_id:
            if existing_id.trip_id != trip_id:
                raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Ticket ID conflict.")
            return _ticket_to_out(existing_id, {user.id: user.full_name}, sign_url=False)

    if payload.drive_file_id:
        safe_id = validate_drive_file_id(payload.drive_file_id)
        existing_drv = db.query(TripTicket).filter(TripTicket.drive_file_id == safe_id).first()
        if existing_drv:
            if existing_drv.trip_id != trip_id:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Drive file ID already linked to another trip.",
                )
            return _ticket_to_out(existing_drv, {user.id: user.full_name}, sign_url=False)

    if payload.object_path:
        existing_obj = db.query(TripTicket).filter(TripTicket.object_path == payload.object_path.strip()).first()
        if existing_obj:
            if existing_obj.trip_id != trip_id:
                raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Media object conflict.")
            return _ticket_to_out(existing_obj, {user.id: user.full_name}, sign_url=False)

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
            mime_type=payload.mime_type or "application/pdf",
            file_size_bytes=declared_size,
            allowed_mime=TICKET_ALLOWED_MIME,
            max_bytes=TICKET_MAX_BYTES,
        )
        conn, access_token = get_trip_drive_access_token(db, trip_id, drive)
        if not conn.tickets_folder_id:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Trip Google Drive folders are not initialized.",
            )
        meta = verify_and_inspect_drive_file(
            drive,
            access_token,
            drive_file_id=payload.drive_file_id,
            expected_parent_folder_id=conn.tickets_folder_id,
            expected_mime_type=mime,
            max_bytes=TICKET_MAX_BYTES,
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
            mime_type=payload.mime_type or "application/pdf",
            file_size_bytes=declared_size,
            allowed_mime=TICKET_ALLOWED_MIME,
            max_bytes=TICKET_MAX_BYTES,
        )
        object_path = validate_object_path(trip_id, tid, payload.object_path)
        info = verify_and_inspect_uploaded_object(
            storage,
            bucket=settings.supabase_tickets_bucket,
            object_path=object_path,
            mime_type=mime,
            max_bytes=TICKET_MAX_BYTES,
        )
        file_size = info.size_bytes
        storage_provider = "supabase"
        storage_status = "ready"
    elif payload.attachment_base64:
        if settings.is_production:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Inline base64 uploads are disabled in production; use /upload-url.",
            )
        try:
            raw = base64.b64decode(payload.attachment_base64, validate=True)
        except Exception as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid ticket attachment.") from exc
        mime, ext = validate_upload_request(
            mime_type=payload.mime_type or "image/jpeg",
            file_size_bytes=len(raw),
            allowed_mime=TICKET_ALLOWED_MIME,
            max_bytes=TICKET_MAX_BYTES,
        )
        if not verify_magic_bytes(raw[:16], mime):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Attachment content does not match the declared file type.",
            )
        UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
        filename = f"{tid}.{ext}"
        (UPLOAD_DIR / filename).write_bytes(raw)
        file_size = len(raw)
        storage_provider = "legacy_local"
        storage_status = "legacy_local"
        legacy_b64_echo = payload.attachment_base64

    ticket = TripTicket(
        id=tid,
        trip_id=trip_id,
        added_by=user.id,
        title=payload.title.strip(),
        ticket_type=payload.ticket_type,
        provider=payload.provider.strip() if payload.provider else None,
        pnr_or_ref=payload.pnr_or_ref.strip() if payload.pnr_or_ref else None,
        travel_date=payload.travel_date,
        travel_time=payload.travel_time.strip() if payload.travel_time else None,
        notes=payload.notes.strip() if payload.notes else None,
        file_filename=filename,
        object_path=object_path,
        storage_provider=storage_provider,
        drive_file_id=drive_file_id,
        file_size_bytes=file_size,
        original_filename=orig_name,
        storage_status=storage_status,
        mime_type=mime,
    )
    db.add(ticket)
    db.flush()
    record_audit(
        db,
        trip_id=trip_id,
        entity_type="ticket",
        entity_id=ticket.id,
        action="created",
        actor_id=user.id,
        new_value={"title": ticket.title, "ticket_type": ticket.ticket_type, "storage_provider": storage_provider},
    )
    db.commit()
    db.refresh(ticket)
    return _ticket_to_out(
        ticket,
        {user.id: user.full_name},
        sign_url=bool(object_path),
        legacy_b64_echo=legacy_b64_echo,
        storage=storage,
    )


@router.delete("/{ticket_id}")
def delete_ticket(
    trip_id: str,
    ticket_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    drive: GoogleDriveStorageClient = Depends(get_drive_client),
) -> dict:
    membership = require_trip_member(db, trip_id, user.id)
    ticket = db.query(TripTicket).filter(TripTicket.id == ticket_id, TripTicket.trip_id == trip_id).first()
    if not ticket:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Ticket not found.")
    if ticket.added_by != user.id and membership.role != "organizer":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="Only the uploader or organizer can delete this ticket."
        )
    if ticket.storage_provider == "google_drive" and ticket.drive_file_id:
        _conn, access_token = get_trip_drive_access_token(db, trip_id, drive)
        drive.delete_file(access_token, ticket.drive_file_id)
    elif ticket.storage_provider == "supabase" and ticket.object_path:
        settings = get_settings()
        get_storage_client().delete_object(settings.supabase_tickets_bucket, ticket.object_path)
    db.delete(ticket)
    db.commit()
    return {"ok": True}
