from collections.abc import Generator
from datetime import timedelta

from fastapi import Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from .config import settings
from . import database
from .models import User, UserSession, as_utc, utcnow
from .security import hash_session_token, verify_csrf_origin


def get_db() -> Generator[Session, None, None]:
    db = database.SessionLocal()
    try:
        yield db
    finally:
        db.close()


def extract_token_from_request(request: Request) -> tuple[str | None, str]:
    auth_header = request.headers.get("authorization", "")
    if auth_header.lower().startswith("bearer "):
        token = auth_header[7:].strip()
        if token:
            return token, "bearer"
    cookie_token = request.cookies.get(settings.session_cookie_name)
    if cookie_token:
        return cookie_token, "cookie"
    return None, "none"


def get_current_session(request: Request, db: Session = Depends(get_db)) -> UserSession:
    token, source = extract_token_from_request(request)
    if not token:
        raise HTTPException(status_code=401, detail="Authentication required. Please sign in.")
    if source == "cookie":
        verify_csrf_origin(request, settings.cors_origins)

    token_hash = hash_session_token(token)
    session = db.scalar(
        select(UserSession).where(UserSession.token_hash == token_hash)
    )
    now = utcnow()
    if session is None or session.revoked_at is not None:
        raise HTTPException(status_code=401, detail="Session expired or signed out. Please sign in again.")
    expires_at = as_utc(session.expires_at)
    if expires_at is None or expires_at <= now:
        raise HTTPException(status_code=401, detail="Session expired. Please sign in again.")

    user = db.get(User, session.user_id)
    if user is None or not user.is_active:
        raise HTTPException(status_code=401, detail="Account is unavailable.")

    last_seen = as_utc(session.last_seen_at)
    if last_seen is None or (now - last_seen) > timedelta(minutes=5):
        session.last_seen_at = now
        db.commit()

    return session


def get_current_user(
    session: UserSession = Depends(get_current_session),
    db: Session = Depends(get_db),
) -> User:
    user = db.get(User, session.user_id)
    if user is None or not user.is_active:
        raise HTTPException(status_code=401, detail="Account is unavailable.")
    return user
