from datetime import timedelta
import secrets

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..config import settings
from ..deps import extract_token_from_request, get_current_session, get_current_user, get_db
from ..models import User, UserPreference, UserSession, as_utc, utcnow
from ..schemas import (
    AuthResponse,
    ChangePasswordRequest,
    DeleteAccountRequest,
    LoginRequest,
    RegisterRequest,
    SessionOut,
    UpdateProfileRequest,
    UserOut,
)
from ..security import (
    extract_client_ip,
    generate_session_token,
    hash_password,
    hash_session_token,
    rate_limiter,
    verify_csrf_origin,
    verify_password,
)

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])
_DUMMY_PASSWORD_HASH = hash_password(secrets.token_urlsafe(32))


def _user_out(user: User) -> UserOut:
    return UserOut(
        id=user.id,
        email=user.email,
        display_name=user.display_name,
        role=user.role,
        created_at=as_utc(user.created_at) or utcnow(),
    )


def _create_session(db: Session, user: User, request: Request, response: Response) -> tuple[str, UserSession]:
    token = generate_session_token()
    now = utcnow()
    expires_at = now + timedelta(hours=settings.session_ttl_hours)
    session = UserSession(
        user_id=user.id,
        token_hash=hash_session_token(token),
        user_agent=(request.headers.get("user-agent") or "")[:255],
        created_at=now,
        last_seen_at=now,
        expires_at=expires_at,
    )
    db.add(session)
    db.commit()
    db.refresh(session)

    response.set_cookie(
        key=settings.session_cookie_name,
        value=token,
        httponly=True,
        secure=settings.cookie_secure,
        samesite=settings.cookie_samesite,
        max_age=settings.session_ttl_hours * 3600,
        path="/",
    )
    return token, session


@router.post("/register", response_model=AuthResponse, status_code=201)
def register(payload: RegisterRequest, request: Request, response: Response, db: Session = Depends(get_db)):
    if not settings.allow_registration:
        raise HTTPException(status_code=403, detail="New account registration is currently disabled.")
    verify_csrf_origin(request, settings.cors_origins)
    client_ip = extract_client_ip(request, settings.trust_proxy_headers)
    rate_limiter.check(f"auth:register:{client_ip}", settings.rate_limit_auth_per_min)

    existing = db.scalar(select(User.id).where(User.email == payload.email))
    if existing is not None:
        raise HTTPException(status_code=409, detail="An account with this email already exists.")

    user = User(
        email=payload.email,
        display_name=payload.display_name,
        password_hash=hash_password(payload.password),
        role="user",
        is_active=True,
    )
    db.add(user)
    try:
        db.flush()
        db.add(UserPreference(user_id=user.id))
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="An account with this email already exists.")
    db.refresh(user)

    token, session = _create_session(db, user, request, response)
    return AuthResponse(
        user=_user_out(user),
        access_token=token,
        expires_at=as_utc(session.expires_at) or utcnow(),
    )


@router.post("/login", response_model=AuthResponse)
def login(payload: LoginRequest, request: Request, response: Response, db: Session = Depends(get_db)):
    verify_csrf_origin(request, settings.cors_origins)
    client_ip = extract_client_ip(request, settings.trust_proxy_headers)
    rate_limiter.check(f"auth:login:{client_ip}", settings.rate_limit_auth_per_min)

    user = db.scalar(select(User).where(User.email == payload.email))
    candidate_hash = user.password_hash if user is not None else _DUMMY_PASSWORD_HASH
    password_ok = verify_password(payload.password, candidate_hash)
    if user is None or not user.is_active or not password_ok:
        raise HTTPException(status_code=401, detail="Invalid email or password.")

    token, session = _create_session(db, user, request, response)
    return AuthResponse(
        user=_user_out(user),
        access_token=token,
        expires_at=as_utc(session.expires_at) or utcnow(),
    )


@router.post("/logout")
def logout(request: Request, response: Response, db: Session = Depends(get_db)):
    token, source = extract_token_from_request(request)
    if source == "cookie":
        verify_csrf_origin(request, settings.cors_origins)
    if token:
        session = db.scalar(select(UserSession).where(UserSession.token_hash == hash_session_token(token)))
        if session is not None and session.revoked_at is None:
            session.revoked_at = utcnow()
            db.commit()
    response.delete_cookie(
        key=settings.session_cookie_name,
        path="/",
        httponly=True,
        secure=settings.cookie_secure,
        samesite=settings.cookie_samesite,
    )
    return {"status": "signed_out"}


@router.get("/me", response_model=UserOut)
def get_me(user: User = Depends(get_current_user)):
    return _user_out(user)


@router.patch("/me", response_model=UserOut)
def update_me(payload: UpdateProfileRequest, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    user.display_name = payload.display_name
    user.updated_at = utcnow()
    db.commit()
    db.refresh(user)
    return _user_out(user)


@router.post("/change-password")
def change_password(
    payload: ChangePasswordRequest,
    user: User = Depends(get_current_user),
    current_session: UserSession = Depends(get_current_session),
    db: Session = Depends(get_db),
):
    rate_limiter.check(f"auth:password:{user.id}", settings.rate_limit_auth_per_min)
    if not verify_password(payload.current_password, user.password_hash):
        raise HTTPException(status_code=400, detail="Current password is incorrect.")
    if payload.current_password == payload.new_password:
        raise HTTPException(status_code=400, detail="New password must be different from the current password.")

    now = utcnow()
    user.password_hash = hash_password(payload.new_password)
    user.updated_at = now

    other_sessions = db.scalars(
        select(UserSession).where(
            UserSession.user_id == user.id,
            UserSession.id != current_session.id,
            UserSession.revoked_at.is_(None),
        )
    ).all()
    for sess in other_sessions:
        sess.revoked_at = now
    db.commit()
    return {"status": "password_updated", "revoked_other_sessions": len(other_sessions)}


@router.delete("/me", status_code=204)
def delete_account(
    payload: DeleteAccountRequest,
    response: Response,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rate_limiter.check(f"auth:delete:{user.id}", settings.rate_limit_auth_per_min)
    if not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=400, detail="Password is incorrect.")
    db.delete(user)
    db.commit()
    response.delete_cookie(
        key=settings.session_cookie_name,
        path="/",
        httponly=True,
        secure=settings.cookie_secure,
        samesite=settings.cookie_samesite,
    )
    response.status_code = 204
    return None


@router.get("/sessions", response_model=list[SessionOut])
def list_sessions(
    user: User = Depends(get_current_user),
    current_session: UserSession = Depends(get_current_session),
    db: Session = Depends(get_db),
):
    now = utcnow()
    sessions = db.scalars(
        select(UserSession)
        .where(UserSession.user_id == user.id, UserSession.revoked_at.is_(None))
        .order_by(UserSession.last_seen_at.desc())
    ).all()
    return [
        SessionOut(
            id=sess.id,
            user_agent=sess.user_agent,
            created_at=as_utc(sess.created_at) or now,
            last_seen_at=as_utc(sess.last_seen_at) or now,
            expires_at=as_utc(sess.expires_at) or now,
            is_current=sess.id == current_session.id,
        )
        for sess in sessions
        if (as_utc(sess.expires_at) or now) > now
    ]


@router.delete("/sessions/{session_id}")
def revoke_session(
    session_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    sess = db.scalar(
        select(UserSession).where(
            UserSession.id == session_id,
            UserSession.user_id == user.id,
            UserSession.revoked_at.is_(None),
        )
    )
    if sess is None:
        raise HTTPException(status_code=404, detail="Session not found.")
    sess.revoked_at = utcnow()
    db.commit()
    return {"status": "revoked"}
