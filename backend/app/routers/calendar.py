import base64
from datetime import datetime, timedelta
import hashlib
import secrets
from urllib.parse import urlencode
from uuid import UUID

from cryptography.fernet import Fernet, InvalidToken
from fastapi import APIRouter, Depends, HTTPException
import httpx
from pydantic import AwareDatetime, BaseModel, Field, StringConstraints
from sqlalchemy import update
from sqlalchemy.orm import Session
from typing import Annotated

from .. import database
from ..config import settings
from ..deps import get_current_session, get_current_user, get_db
from ..http_client import get_http_client
from ..models import CalendarConnection, User, UserSession, as_utc, utcnow
from ..security import rate_limiter

router = APIRouter(prefix="/api/v1/calendar", tags=["calendar"])
SCOPE = "https://www.googleapis.com/auth/calendar.events.readonly"
EVENT_SCOPE = "https://www.googleapis.com/auth/calendar.events.owned"
BUSY_SCOPE = "https://www.googleapis.com/auth/calendar.freebusy"
CALENDAR_API = "https://www.googleapis.com/calendar/v3"
TOKEN_URL = "https://oauth2.googleapis.com/token"


class CalendarCallback(BaseModel):
    state: str = Field(min_length=20, max_length=128)
    code: str = Field(min_length=1, max_length=2000)


class CalendarWindow(BaseModel):
    start: AwareDatetime
    end: AwareDatetime


class FreeTime(CalendarWindow):
    minutes: int = Field(default=30, ge=5, le=480)


class CalendarEvent(CalendarWindow):
    request_id: UUID
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=180)]
    guests: list[Annotated[str, StringConstraints(strip_whitespace=True, max_length=254, pattern=r"^[^\s@,]+@[^\s@,]+\.[^\s@,]+$")]] = Field(default_factory=list, max_length=20)


def check_window(start: datetime, end: datetime, limit: timedelta) -> None:
    if not timedelta(0) < end - start <= limit:
        raise HTTPException(status_code=422, detail=f"Choose an end after the start within {limit.days} days.")


def calendar_cipher() -> Fernet:
    if settings.calendar_configured:
        try:
            return Fernet(settings.calendar_encryption_key.encode())
        except ValueError:
            pass
    raise HTTPException(status_code=503, detail="Google Calendar is not configured on this server.")


@router.get("")
def calendar_status(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    connection = db.get(CalendarConnection, user.id)
    scopes = (connection.scopes or []) if connection else []
    return {"available": settings.calendar_configured, "connected": bool(connection and connection.refresh_token),
            "actions": EVENT_SCOPE in scopes and BUSY_SCOPE in scopes}


@router.post("/authorize")
def authorize_calendar(actions: bool = False, session: UserSession = Depends(get_current_session), db: Session = Depends(get_db)):
    calendar_cipher()
    rate_limiter.check(f"calendar:{session.user_id}", 10)
    state, verifier = secrets.token_urlsafe(32), secrets.token_urlsafe(48)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    connection = db.get(CalendarConnection, session.user_id)
    if connection is None:
        connection = CalendarConnection(user_id=session.user_id)
        db.add(connection)
    connection.state_digest = hashlib.sha256(state.encode()).hexdigest()
    connection.state_expires_at = utcnow() + timedelta(minutes=10)
    connection.state_session_id = session.id
    connection.verifier = verifier
    connection.pending_actions = actions
    db.commit()
    query = urlencode({
        "client_id": settings.calendar_client_id, "redirect_uri": settings.calendar_redirect_uri,
        "response_type": "code", "scope": " ".join((SCOPE, EVENT_SCOPE, BUSY_SCOPE)) if actions else SCOPE,
        "access_type": "offline", "prompt": "consent",
        "state": state, "code_challenge": challenge, "code_challenge_method": "S256",
    })
    return {"url": f"https://accounts.google.com/o/oauth2/v2/auth?{query}"}


async def request_token(grant: dict) -> dict:
    try:
        response = await get_http_client().post(TOKEN_URL, data={
            **grant, "client_id": settings.calendar_client_id, "client_secret": settings.calendar_client_secret,
        }, timeout=10)
        response.raise_for_status()
        return response.json()
    except (httpx.HTTPError, ValueError) as exc:
        raise HTTPException(status_code=502, detail="Google Calendar authorization failed. Reconnect your calendar and try again.") from exc


@router.post("/complete")
async def complete_calendar(payload: CalendarCallback, session: UserSession = Depends(get_current_session), db: Session = Depends(get_db)):
    cipher = calendar_cipher()
    rate_limiter.check(f"calendar:{session.user_id}", 10)
    digest = hashlib.sha256(payload.state.encode()).hexdigest()
    connection = db.get(CalendarConnection, session.user_id)
    if not connection or not connection.verifier:
        raise HTTPException(status_code=400, detail="Calendar authorization expired. Start the connection again.")
    verifier = connection.verifier
    required = {SCOPE, EVENT_SCOPE, BUSY_SCOPE} if connection.pending_actions else {SCOPE}
    claimed = db.execute(update(CalendarConnection).where(
        CalendarConnection.user_id == session.user_id, CalendarConnection.state_session_id == session.id,
        CalendarConnection.state_digest == digest, CalendarConnection.state_expires_at > utcnow(),
        CalendarConnection.verifier == verifier,
    ).values(state_digest=None, state_expires_at=None, state_session_id=None).execution_options(synchronize_session=False)).rowcount
    db.commit()
    if not claimed:
        raise HTTPException(status_code=400, detail="Calendar authorization expired. Start the connection again.")
    token = await request_token({
        "grant_type": "authorization_code", "code": payload.code, "code_verifier": verifier,
        "redirect_uri": settings.calendar_redirect_uri,
    })
    scopes = token.get("scope", "").split()
    if not token.get("refresh_token") or not required.issubset(scopes):
        raise HTTPException(status_code=422, detail="Grant the requested calendar permissions to finish connecting.")
    changed = db.execute(update(CalendarConnection).where(
        CalendarConnection.user_id == session.user_id, CalendarConnection.verifier == verifier,
    ).values(refresh_token=cipher.encrypt(token["refresh_token"].encode()).decode(), verifier=None, scopes=scopes)).rowcount
    db.commit()
    if not changed:
        raise HTTPException(status_code=409, detail="Calendar connection changed. Start the connection again.")
    return {"connected": True}


@router.delete("", status_code=204)
def disconnect_calendar(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    connection = db.get(CalendarConnection, user.id)
    if connection:
        db.delete(connection)
        db.commit()


async def calendar_headers(user_id: str, required_scope: str = "") -> dict | None:
    with database.SessionLocal() as db:
        connection = db.get(CalendarConnection, user_id)
        if not connection or not connection.refresh_token:
            if required_scope:
                raise HTTPException(status_code=409, detail="Connect Google Calendar actions first.")
            return None
        if required_scope and required_scope not in (connection.scopes or []):
            raise HTTPException(status_code=409, detail="Enable Calendar actions and grant the requested permissions first.")
        try:
            refresh_token = calendar_cipher().decrypt(connection.refresh_token.encode()).decode()
        except InvalidToken as exc:
            raise HTTPException(status_code=503, detail="Reconnect Google Calendar to update its authorization.") from exc
    token = await request_token({"grant_type": "refresh_token", "refresh_token": refresh_token})
    if not token.get("access_token"):
        raise HTTPException(status_code=502, detail="Google Calendar did not return an access token.")
    return {"Authorization": f"Bearer {token['access_token']}"}


async def calendar_events(user_id: str, start: datetime, end: datetime) -> list[dict]:
    headers = await calendar_headers(user_id)
    if headers is None:
        return []
    try:
        response = await get_http_client().get(f"{CALENDAR_API}/calendars/primary/events", params={
            "timeMin": as_utc(start).isoformat(), "timeMax": as_utc(end).isoformat(), "singleEvents": "true",
            "orderBy": "startTime", "maxResults": 10, "fields": "items(summary,start,htmlLink)",
        }, headers=headers, timeout=10)
        response.raise_for_status()
        return response.json().get("items", [])
    except (httpx.HTTPError, ValueError) as exc:
        raise HTTPException(status_code=502, detail="Google Calendar is temporarily unavailable.") from exc


def find_slots(start: datetime, end: datetime, duration: timedelta, busy: list[dict]) -> list[dict]:
    ranges = sorted((datetime.fromisoformat(item["start"].replace("Z", "+00:00")),
                     datetime.fromisoformat(item["end"].replace("Z", "+00:00"))) for item in busy)
    slots = []
    cursor = start
    for blocked_start, blocked_end in [*ranges, (end, end)]:
        stop = min(blocked_start, end)
        while cursor + duration <= stop:
            slots.append({"start": cursor, "end": cursor + duration})
            if len(slots) == 5:
                return slots
            cursor += duration
        cursor = max(cursor, blocked_end.astimezone(start.tzinfo))
    return slots


@router.post("/availability")
async def availability(payload: FreeTime, user: User = Depends(get_current_user)):
    check_window(payload.start, payload.end, timedelta(days=14))
    rate_limiter.check(f"calendar-actions:{user.id}", 20)
    headers = await calendar_headers(user.id, BUSY_SCOPE)
    try:
        response = await get_http_client().post(f"{CALENDAR_API}/freeBusy", headers=headers, json={
            "timeMin": payload.start.isoformat(), "timeMax": payload.end.isoformat(), "items": [{"id": "primary"}],
        }, timeout=10)
        response.raise_for_status()
        calendars = response.json()["calendars"]
        data = calendars.get("primary") or (next(iter(calendars.values())) if len(calendars) == 1 else {})
        if not data or data.get("errors"):
            raise ValueError("Calendar query failed")
        return find_slots(payload.start, payload.end, timedelta(minutes=payload.minutes), data["busy"])
    except (httpx.HTTPError, KeyError, ValueError) as exc:
        raise HTTPException(status_code=502, detail="Could not check Google Calendar availability.") from exc


@router.post("/events", status_code=201)
async def create_event(payload: CalendarEvent, user: User = Depends(get_current_user)):
    check_window(payload.start, payload.end, timedelta(days=7))
    rate_limiter.check(f"calendar-actions:{user.id}", 20)
    headers = await calendar_headers(user.id, EVENT_SCOPE)
    guests = sorted(set(payload.guests), key=str.casefold)
    events = f"{CALENDAR_API}/calendars/primary/events"
    try:
        response = await get_http_client().post(events, headers=headers, params={"sendUpdates": "all" if guests else "none"}, json={
            "id": payload.request_id.hex, "summary": payload.title, "start": {"dateTime": payload.start.isoformat()},
            "end": {"dateTime": payload.end.isoformat()}, "attendees": [{"email": guest} for guest in guests],
        }, timeout=10)
        if response.status_code == 409:
            response = await get_http_client().get(f"{events}/{payload.request_id.hex}", headers=headers, timeout=10)
        response.raise_for_status()
        data = response.json()
        return {"id": data["id"], "title": data.get("summary", payload.title), "url": data.get("htmlLink", "")}
    except (httpx.HTTPError, KeyError, ValueError) as exc:
        raise HTTPException(status_code=502, detail="Could not confirm the Calendar event. Check Calendar before starting a new draft.") from exc
