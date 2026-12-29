"""Organizer-owned Google Drive OAuth 2.0 connection endpoints.

All permanent tokens and client secrets remain strictly server-side.
OAuth state is HMAC-SHA256 signed AND backed by a persisted single-use nonce
to prevent callback replay across serverless instances.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import html
import json
import secrets
import threading
import time
from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import HTMLResponse
from sqlalchemy.orm import Session

from app.audit import record_audit
from app.config import get_settings
from app.db import get_db
from app.models import DriveOAuthNonce, TripDriveConnection, User
from app.schemas import DriveConnectionStatusOut, DriveConnectUrlOut
from app.security import get_current_user, require_trip_member, require_trip_organizer as require_organizer
from app.storage import (
    GOOGLE_DRIVE_SCOPE,
    GOOGLE_OAUTH_AUTH_URL,
    GoogleDriveStorageClient,
    decrypt_refresh_token,
    encrypt_refresh_token,
    get_drive_client,
)

router = APIRouter(tags=["google-drive"])

# Short-lived in-memory access token cache per warm serverless instance.
# Keyed by trip_id -> (sha256(encrypted_refresh_token), access_token, expires_at_monotonic).
_token_cache_lock = threading.Lock()
_access_token_cache: dict[str, tuple[str, str, float]] = {}


def _invalidate_drive_token_cache(trip_id: str) -> None:
    with _token_cache_lock:
        _access_token_cache.pop(trip_id, None)


def _oauth_state_key() -> bytes:
    # Domain-separated HMAC subkey so OAuth state signatures are decoupled from JWT signing.
    master = get_settings().jwt_secret.encode("utf-8")
    return hmac.new(master, b"tripledger:drive-oauth-state:v1", hashlib.sha256).digest()


def _sign_state(payload: dict) -> str:
    raw = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
    body = base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")
    sig = hmac.new(_oauth_state_key(), body.encode("ascii"), hashlib.sha256).hexdigest()
    return f"{body}.{sig}"


def _verify_state(state: str) -> dict:
    if not state or "." not in state:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid OAuth state.")
    body, provided_sig = state.rsplit(".", 1)
    expected_sig = hmac.new(_oauth_state_key(), body.encode("ascii"), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(provided_sig, expected_sig):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid OAuth state signature.")
    padded = body + "=" * (-len(body) % 4)
    try:
        payload = json.loads(base64.urlsafe_b64decode(padded.encode("ascii")).decode("utf-8"))
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Malformed OAuth state.") from exc
    for key in ("trip_id", "organizer_id", "nonce", "exp"):
        if not payload.get(key):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Incomplete OAuth state.")
    if int(payload["exp"]) < int(datetime.now(timezone.utc).timestamp()):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="OAuth state has expired.")
    return payload


def _validate_redirect_uri(uri: str | None, is_production: bool) -> str:
    if not uri:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Google Drive OAuth redirect URI is not configured.",
        )
    if is_production and not uri.startswith("https://"):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Google Drive OAuth redirect URI must use HTTPS in production.",
        )
    if not (uri.startswith("https://") or uri.startswith("http://localhost") or uri.startswith("http://127.0.0.1")):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Invalid Google Drive OAuth redirect URI.",
        )
    return uri


def get_trip_drive_access_token(
    db: Session,
    trip_id: str,
    drive: GoogleDriveStorageClient,
) -> tuple[TripDriveConnection, str]:
    """Load the trip's Drive connection, decrypt the refresh token, and return a fresh access token."""
    conn = db.query(TripDriveConnection).filter(TripDriveConnection.trip_id == trip_id).first()
    if not conn or conn.status != "connected" or not conn.encrypted_refresh_token:
        _invalidate_drive_token_cache(trip_id)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Google Drive is not connected for this trip. The organizer must connect Google Drive first.",
        )

    token_fp = hashlib.sha256(conn.encrypted_refresh_token.encode("utf-8")).hexdigest()
    now_mono = time.monotonic()
    with _token_cache_lock:
        cached = _access_token_cache.get(trip_id)
        if cached and cached[0] == token_fp and cached[2] > now_mono:
            return conn, cached[1]

    refresh_token = decrypt_refresh_token(conn.encrypted_refresh_token)
    try:
        tokens = drive.refresh_access_token(refresh_token)
    except HTTPException as exc:
        if exc.status_code == status.HTTP_401_UNAUTHORIZED:
            _invalidate_drive_token_cache(trip_id)
            conn.status = "error"
            conn.last_error = "OAuth token expired or revoked."
            db.commit()
        raise
    if tokens.refresh_token:
        conn.encrypted_refresh_token = encrypt_refresh_token(tokens.refresh_token)
        token_fp = hashlib.sha256(conn.encrypted_refresh_token.encode("utf-8")).hexdigest()
        db.commit()

    # Expire 60s early so cached tokens are never used on the edge of expiry.
    ttl = max(30, tokens.expires_in - 60)
    with _token_cache_lock:
        _access_token_cache[trip_id] = (token_fp, tokens.access_token, time.monotonic() + ttl)
    return conn, tokens.access_token


@router.post("/trips/{trip_id}/drive/connect-url", response_model=DriveConnectUrlOut)
def create_drive_connect_url(
    trip_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DriveConnectUrlOut:
    require_organizer(db, trip_id, user.id)
    settings = get_settings()
    if not settings.drive_oauth_configured:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Google Drive OAuth is not configured.",
        )
    redirect_uri = _validate_redirect_uri(settings.google_oauth_redirect_uri, settings.is_production)
    now = datetime.now(timezone.utc)
    expires_at = now + timedelta(seconds=settings.drive_oauth_state_ttl_seconds)
    nonce = secrets.token_urlsafe(32)

    db.add(
        DriveOAuthNonce(
            nonce=nonce,
            trip_id=trip_id,
            organizer_id=user.id,
            expires_at=expires_at,
        )
    )
    db.commit()

    state = _sign_state(
        {
            "trip_id": trip_id,
            "organizer_id": user.id,
            "nonce": nonce,
            "exp": int(expires_at.timestamp()),
        }
    )
    params = {
        "client_id": settings.google_oauth_client_id,
        "redirect_uri": redirect_uri,
        "response_type": "code",
        "scope": GOOGLE_DRIVE_SCOPE,
        "access_type": "offline",
        "prompt": "consent",
        "include_granted_scopes": "true",
        "state": state,
    }
    return DriveConnectUrlOut(auth_url=f"{GOOGLE_OAUTH_AUTH_URL}?{urlencode(params)}", expires_at=expires_at)


@router.get("/drive/oauth/callback", response_class=HTMLResponse)
def drive_oauth_callback(
    code: str | None = Query(default=None),
    state: str = Query(...),
    error: str | None = Query(default=None),
    db: Session = Depends(get_db),
    drive: GoogleDriveStorageClient = Depends(get_drive_client),
) -> HTMLResponse:
    if error:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Google Drive authorization was declined.")
    if not code:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Missing OAuth authorization code.")

    payload = _verify_state(state)
    now = datetime.now(timezone.utc)

    # Atomically consume the persisted nonce to prevent replay across serverless instances.
    consumed = (
        db.query(DriveOAuthNonce)
        .filter(
            DriveOAuthNonce.nonce == payload["nonce"],
            DriveOAuthNonce.trip_id == payload["trip_id"],
            DriveOAuthNonce.organizer_id == payload["organizer_id"],
            DriveOAuthNonce.consumed_at.is_(None),
            DriveOAuthNonce.expires_at >= now,
        )
        .update({"consumed_at": now}, synchronize_session=False)
    )
    db.commit()
    if consumed != 1:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="OAuth state nonce already used or expired.")

    trip_id = payload["trip_id"]
    organizer_id = payload["organizer_id"]
    # Re-verify organizer authority at callback time.
    require_organizer(db, trip_id, organizer_id)

    tokens = drive.exchange_auth_code(code)
    if not tokens.refresh_token:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Google did not issue a refresh token. Please reconnect and grant offline access.",
        )

    folders = drive.ensure_trip_folders(tokens.access_token, trip_id)
    email = drive.get_user_email(tokens.access_token)
    encrypted = encrypt_refresh_token(tokens.refresh_token)

    conn = db.query(TripDriveConnection).filter(TripDriveConnection.trip_id == trip_id).first()
    if conn is None:
        conn = TripDriveConnection(
            trip_id=trip_id,
            organizer_id=organizer_id,
            google_email=email,
            encrypted_refresh_token=encrypted,
            root_folder_id=folders.root_folder_id,
            trip_folder_id=folders.trip_folder_id,
            memories_folder_id=folders.memories_folder_id,
            tickets_folder_id=folders.tickets_folder_id,
            status="connected",
            last_error=None,
            connected_at=now,
        )
        db.add(conn)
    else:
        conn.organizer_id = organizer_id
        conn.google_email = email
        conn.encrypted_refresh_token = encrypted
        conn.root_folder_id = folders.root_folder_id
        conn.trip_folder_id = folders.trip_folder_id
        conn.memories_folder_id = folders.memories_folder_id
        conn.tickets_folder_id = folders.tickets_folder_id
        conn.status = "connected"
        conn.last_error = None
        conn.connected_at = now

    record_audit(
        db,
        trip_id=trip_id,
        entity_type="drive_connection",
        entity_id=trip_id,
        action="connected",
        actor_id=organizer_id,
        new_value={"google_email": email},
    )
    db.commit()

    # Safe static deep link (never reflect untrusted query params).
    base_scheme = get_settings().drive_deep_link_scheme
    safe_link = html.escape(f"{base_scheme}?{urlencode({'trip_id': trip_id, 'status': 'connected'})}", quote=True)
    page = (
        "<!doctype html><html><body style='font-family:sans-serif;text-align:center;padding:48px'>"
        "<h2>Google Drive Connected</h2>"
        "<p>You can return to TripLedger now.</p>"
        f"<p><a href='{safe_link}'>Open TripLedger</a></p>"
        "</body></html>"
    )
    return HTMLResponse(content=page, status_code=200)


@router.get("/trips/{trip_id}/drive/status", response_model=DriveConnectionStatusOut)
def get_drive_status(
    trip_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DriveConnectionStatusOut:
    require_trip_member(db, trip_id, user.id)
    conn = db.query(TripDriveConnection).filter(TripDriveConnection.trip_id == trip_id).first()
    if not conn:
        return DriveConnectionStatusOut(trip_id=trip_id, connected=False, status="disconnected")
    return DriveConnectionStatusOut(
        trip_id=trip_id,
        connected=conn.status == "connected" and bool(conn.encrypted_refresh_token),
        status=conn.status,
        google_email=conn.google_email,
        organizer_id=conn.organizer_id,
        connected_at=conn.connected_at,
        updated_at=conn.updated_at,
    )


@router.delete("/trips/{trip_id}/drive")
def disconnect_drive(
    trip_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    drive: GoogleDriveStorageClient = Depends(get_drive_client),
) -> dict:
    require_organizer(db, trip_id, user.id)
    conn = db.query(TripDriveConnection).filter(TripDriveConnection.trip_id == trip_id).first()
    if not conn:
        return {"ok": True, "status": "disconnected"}
    if conn.encrypted_refresh_token:
        try:
            plain = decrypt_refresh_token(conn.encrypted_refresh_token)
            drive.revoke_token(plain)
        except HTTPException:
            pass
    conn.encrypted_refresh_token = None
    conn.status = "disconnected"
    conn.last_error = None
    _invalidate_drive_token_cache(trip_id)
    record_audit(
        db,
        trip_id=trip_id,
        entity_type="drive_connection",
        entity_id=trip_id,
        action="disconnected",
        actor_id=user.id,
    )
    db.commit()
    return {"ok": True, "status": "disconnected"}
