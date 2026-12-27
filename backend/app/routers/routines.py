from datetime import timedelta
from typing import Annotated, Literal
from urllib.parse import urlsplit

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field, StringConstraints, field_validator
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..deps import get_current_user, get_db
from ..models import Routine, ScheduledTask, User, new_id, utcnow
from ..schemas import CommandRequest, WebsiteRequest
from ..security import rate_limiter
from .automation import get_zone, store_task
from .tools import DIAGNOSTIC_ACTIONS, _require_local_system, execute_system_command, open_local_website

router = APIRouter(prefix="/api/v1/routines", tags=["routines"])


class AppStep(BaseModel):
    kind: Literal["app"]
    value: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]

    @field_validator("value")
    @classmethod
    def app_only(cls, name: str) -> str:
        if name.casefold().removeprefix("open ").strip() in DIAGNOSTIC_ACTIONS:
            raise ValueError("Enter an installed app name.")
        return name


class WebsiteStep(BaseModel):
    kind: Literal["website"]
    value: str = Field(min_length=1, max_length=700)

    @field_validator("value")
    @classmethod
    def web_url(cls, value: str) -> str:
        value = value.strip()
        url = urlsplit(value)
        if url.scheme not in {"http", "https"} or not url.hostname or url.username or url.password:
            raise ValueError("Enter an HTTP or HTTPS website URL.")
        return value


class TimerStep(BaseModel):
    kind: Literal["timer"]
    minutes: int = Field(ge=1, le=180)
    value: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=160)]


class RoutineInput(BaseModel):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
    steps: list[Annotated[AppStep | WebsiteStep | TimerStep, Field(discriminator="kind")]] = Field(min_length=1, max_length=8)


class RunInput(BaseModel):
    version: str = Field(max_length=36)
    timezone: str = Field(max_length=80)


def owned_routine(db: Session, user_id: str, routine_id: str) -> Routine:
    row = db.scalar(select(Routine).where(Routine.id == routine_id, Routine.user_id == user_id))
    if not row:
        raise HTTPException(status_code=404, detail="Routine not found.")
    return row


def routine_out(row: Routine) -> dict:
    return {"id": row.id, "name": row.name, "steps": row.steps, "version": row.version}


@router.get("")
def list_routines(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return [routine_out(row) for row in db.scalars(select(Routine).where(Routine.user_id == user.id).order_by(Routine.name))]


def save_routine(db: Session, row: Routine, payload: RoutineInput) -> dict:
    row.name = payload.name
    row.name_key = payload.name.casefold()
    row.steps = [step.model_dump() for step in payload.steps]
    row.version = new_id()
    try:
        db.commit()
    except IntegrityError as exc:
        raise HTTPException(status_code=409, detail="A routine already uses that name.") from exc
    return routine_out(row)


@router.post("", status_code=201)
def create_routine(payload: RoutineInput, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    count = db.scalar(select(func.count()).select_from(Routine).where(Routine.user_id == user.id))
    if count >= 30:
        raise HTTPException(status_code=409, detail="You have reached the limit of 30 routines.")
    row = Routine(user_id=user.id)
    db.add(row)
    return save_routine(db, row, payload)


@router.put("/{routine_id}")
def update_routine(routine_id: str, payload: RoutineInput, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return save_routine(db, owned_routine(db, user.id, routine_id), payload)


@router.delete("/{routine_id}", status_code=204)
def remove_routine(routine_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    db.delete(owned_routine(db, user.id, routine_id))
    db.commit()


@router.post("/{routine_id}/run")
async def run_routine(routine_id: str, payload: RunInput, request: Request, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    row = owned_routine(db, user.id, routine_id)
    if row.version != payload.version:
        raise HTTPException(status_code=409, detail="This routine changed. Review the latest steps before running it.")
    if any(step["kind"] != "timer" for step in row.steps):
        _require_local_system(request)
    zone = get_zone(payload.timezone)
    rate_limiter.check(f"routine:{user.id}", 5)
    results = []
    for step in row.steps:
        label = step["value"]
        try:
            if step["kind"] == "app":
                await execute_system_command(CommandRequest(action=label), request, user)
            elif step["kind"] == "website":
                await open_local_website(WebsiteRequest(url=label), request, user)
            else:
                due = utcnow() + timedelta(minutes=step["minutes"])
                store_task(db, ScheduledTask(user_id=user.id, kind="focus", title=row.name, content=label, timezone=zone.key,
                                             repeat="once", local_time=due.astimezone(zone).strftime("%H:%M:%S"), next_run_at=due))
            results.append({"label": label, "status": "success"})
        except (HTTPException, ValueError) as exc:
            results.append({"label": label, "status": "error", "detail": getattr(exc, "detail", str(exc))})
    return {"name": row.name, "steps": results}
