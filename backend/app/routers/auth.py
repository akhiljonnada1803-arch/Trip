import secrets
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_db
from app.models import User
from app.rate_limit import check_rate_limit, client_ip
from app.schemas import (
    AuthResponse,
    LoginRequest,
    RecoverRequest,
    RegisterRequest,
    ResetPasswordRequest,
    UserOut,
    UserUpdateRequest,
)
from app.security import (
    create_access_token,
    get_current_user,
    hash_password,
    hash_reset_token,
    verify_password,
    verify_reset_token,
)

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/register", response_model=AuthResponse, status_code=status.HTTP_201_CREATED)
def register(payload: RegisterRequest, request: Request, db: Session = Depends(get_db)) -> AuthResponse:
    check_rate_limit(f"register:{client_ip(request)}", limit=5, window_seconds=60)
    email = payload.email.strip().lower()
    if "@" not in email:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Valid email is required.")
    if db.query(User).filter(User.email == email).first():
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email is already registered.")
    user = User(
        full_name=payload.full_name.strip(),
        email=email,
        password_hash=hash_password(payload.password),
        phone=payload.phone.strip() if payload.phone else None,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    token = create_access_token(user.id, user.email)
    return AuthResponse(access_token=token, user=UserOut.model_validate(user))


@router.post("/login", response_model=AuthResponse)
def login(payload: LoginRequest, request: Request, db: Session = Depends(get_db)) -> AuthResponse:
    email = payload.email.strip().lower()
    check_rate_limit(f"login:{client_ip(request)}:{email}", limit=10, window_seconds=60)
    user = db.query(User).filter(User.email == email).first()
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password.")
    token = create_access_token(user.id, user.email)
    return AuthResponse(access_token=token, user=UserOut.model_validate(user))


@router.post("/logout")
def logout(_user: User = Depends(get_current_user)) -> dict:
    # Stateless JWT logout: client discards the stored token.
    return {"ok": True}


@router.post("/recover")
def recover_account(payload: RecoverRequest, request: Request, db: Session = Depends(get_db)) -> dict:
    email = payload.email.strip().lower()
    check_rate_limit(f"recover:{client_ip(request)}:{email}", limit=5, window_seconds=300)
    user = db.query(User).filter(User.email == email).first()
    response: dict = {"message": "If an account exists for that email, a reset token has been generated."}
    if user:
        token = secrets.token_urlsafe(18)
        user.reset_token = hash_reset_token(token)
        user.reset_token_expires_at = datetime.now(timezone.utc) + timedelta(minutes=30)
        db.commit()
        if get_settings().dev_return_reset_token:
            response["reset_token"] = token
    return response


@router.post("/reset-password")
def reset_password(payload: ResetPasswordRequest, request: Request, db: Session = Depends(get_db)) -> dict:
    email = payload.email.strip().lower()
    check_rate_limit(f"reset:{client_ip(request)}:{email}", limit=10, window_seconds=300)
    user = db.query(User).filter(User.email == email).first()
    now = datetime.now(timezone.utc)
    if (
        not user
        or not verify_reset_token(payload.reset_token, user.reset_token)
        or not user.reset_token_expires_at
        or user.reset_token_expires_at.replace(tzinfo=timezone.utc) < now
    ):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid or expired reset token.")
    user.password_hash = hash_password(payload.new_password)
    user.reset_token = None
    user.reset_token_expires_at = None
    db.commit()
    return {"ok": True}


@router.get("/me", response_model=UserOut)
def get_me(user: User = Depends(get_current_user)) -> UserOut:
    return UserOut.model_validate(user)


@router.patch("/me", response_model=UserOut)
def update_me(
    payload: UserUpdateRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> UserOut:
    if payload.full_name is not None:
        user.full_name = payload.full_name.strip()
    if payload.phone is not None:
        user.phone = payload.phone.strip() or None
    if payload.profile_picture_url is not None:
        user.profile_picture_url = payload.profile_picture_url.strip() or None
    db.commit()
    db.refresh(user)
    return UserOut.model_validate(user)
