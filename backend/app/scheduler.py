import asyncio
from datetime import date, datetime, time, timedelta
import json
import logging
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

from pywebpush import WebPushException, webpush
from requests import RequestException, Session as HTTPSession
from sqlalchemy import and_, or_, select, update

from . import database
from .config import settings
from .models import CalendarConnection, PushDelivery, PushSubscription, ScheduledTask, TaskNotice, User, as_utc, utcnow
from .routers.calendar import calendar_events
from .routers.tools import get_news, get_weather

logger = logging.getLogger("jarvis.scheduler")
LEASE = timedelta(minutes=2)


def next_run(day: date, clock: time, tz: ZoneInfo, repeat: str, after: datetime) -> datetime:
    """Keep the user's wall-clock time across daylight-saving changes."""
    today = after.astimezone(tz).date()
    if repeat == "weekly" and today > day:
        day += timedelta(weeks=(today - day).days // 7)
    elif repeat != "weekly":
        day = max(day, today)
    while True:
        candidate = as_utc(datetime.combine(day, clock, tzinfo=tz))
        if candidate > after and (repeat != "weekdays" or day.weekday() < 5):
            return candidate
        day += timedelta(days=7 if repeat == "weekly" else 1)


def valid_push_endpoint(value: str) -> bool:
    try:
        parsed = urlsplit(value)
        host = parsed.hostname or ""
        return bool(
            parsed.scheme == "https" and parsed.port in {None, 443} and parsed.netloc.lower() in {host, f"{host}:443"}
            and parsed.path.startswith("/") and not parsed.fragment
            and (host in {"fcm.googleapis.com", "android.googleapis.com", "web.push.apple.com", "updates.push.services.mozilla.com"}
                 or host.endswith((".push.services.mozilla.com", ".notify.windows.com", ".push.apple.com")))
        )
    except ValueError:
        return False


def claim_tasks() -> list[ScheduledTask]:
    now = utcnow()
    with database.SessionLocal() as db:
        due = and_(ScheduledTask.enabled.is_(True), ScheduledTask.next_run_at <= now,
                   or_(ScheduledTask.lease_until.is_(None), ScheduledTask.lease_until <= now))
        tasks = db.scalars(select(ScheduledTask).where(due).order_by(ScheduledTask.next_run_at).limit(8)).all()
        claimed = []
        for task in tasks:
            result = db.execute(update(ScheduledTask).where(ScheduledTask.id == task.id, due)
                                .values(lease_until=now + LEASE).execution_options(synchronize_session=False))
            if result.rowcount:
                db.refresh(task)
                claimed.append(task)
        db.commit()
        return claimed


def text_line(text: str, url: str = "") -> dict:
    return {"text": text, "url": url if url.startswith(("https://", "http://")) else ""}


async def briefing(task: ScheduledTask) -> list[dict]:
    tz = ZoneInfo(task.timezone)
    today = utcnow().astimezone(tz).date()
    start = datetime.combine(today, time.min, tzinfo=tz)
    end = datetime.combine(today + timedelta(days=1), time.min, tzinfo=tz)
    with database.SessionLocal() as db:
        user = db.get(User, task.user_id)
        connection = db.get(CalendarConnection, task.user_id)
        reminders = db.scalars(select(ScheduledTask).where(
            ScheduledTask.user_id == task.user_id, ScheduledTask.kind == "reminder", ScheduledTask.enabled.is_(True),
            ScheduledTask.next_run_at >= utcnow(), ScheduledTask.next_run_at < as_utc(end),
        ).order_by(ScheduledTask.next_run_at).limit(8)).all()
    if user is None:
        return []

    async def weather_lines():
        location = task.options.get("location")
        if not location:
            return [text_line("Weather is off. Set a city in your briefing schedule.")]
        result = await get_weather(location, user)
        temperature = result["current"].get("temperature_2m")
        unit = result["current_units"].get("temperature_2m", "")
        temp_text = f" · {temperature}{unit}" if temperature is not None else ""
        return [text_line(f"Weather · {result['location']} · {result['condition']}{temp_text}", "https://open-meteo.com/")]

    async def news_lines():
        result = await get_news(task.options.get("topic", ""), task.options.get("country", ""), user)
        return [text_line(f"{item['title']} · {item['source']}", item.get("link", ""))
                for item in result.get("news", [])[:3]] or [text_line("Headlines unavailable right now.")]

    async def calendar_lines():
        if not connection or not connection.refresh_token:
            return []
        events = await calendar_events(task.user_id, start, end)
        lines = []
        for event in events:
            starts = event.get("start", {}).get("dateTime")
            label = datetime.fromisoformat(starts.replace("Z", "+00:00")).astimezone(tz).strftime("%H:%M") if starts else "All day"
            lines.append(text_line(f"{label} · {event.get('summary', 'Untitled event')}", event.get("htmlLink", "")))
        return lines or [text_line("No calendar events today.")]

    results = await asyncio.gather(weather_lines(), news_lines(), calendar_lines(), return_exceptions=True)
    weather, news, events = [
        [text_line(f"{label} unavailable right now.")] if isinstance(result, Exception) else result
        for label, result in zip(("Weather", "Headlines", "Calendar"), results)
    ]
    reminder_lines = [text_line(f"{as_utc(item.next_run_at).astimezone(tz):%H:%M} · {item.content}") for item in reminders]
    return [*weather, *reminder_lines, *events, *news]


def finish_task(task: ScheduledTask, lines: list[dict]) -> None:
    values = {"enabled": False, "lease_until": None}
    if task.repeat != "once":
        tz = ZoneInfo(task.timezone)
        last_date = as_utc(task.next_run_at).astimezone(tz).date()
        earliest = last_date + timedelta(days=7 if task.repeat == "weekly" else 1)
        values.update(enabled=True, next_run_at=next_run(earliest, time.fromisoformat(task.local_time), tz, task.repeat, utcnow()))
    with database.SessionLocal() as db:
        changed = db.execute(update(ScheduledTask).where(
            ScheduledTask.id == task.id, ScheduledTask.enabled.is_(True), ScheduledTask.lease_until == task.lease_until,
        ).values(**values).execution_options(synchronize_session=False)).rowcount
        if not changed:
            return
        notice = TaskNotice(user_id=task.user_id, title=task.title, lines=lines)
        db.add(notice)
        db.flush()
        if settings.push_configured:
            subscriptions = db.scalars(select(PushSubscription.id).where(PushSubscription.user_id == task.user_id)).all()
            db.add_all(PushDelivery(notice_id=notice.id, subscription_id=item) for item in subscriptions)
        db.commit()


async def run_task(task: ScheduledTask) -> None:
    try:
        lines = await briefing(task) if task.kind == "briefing" else [text_line(task.content)]
        await asyncio.to_thread(finish_task, task, lines)
    except Exception:
        logger.exception("Scheduled task failed and will retry after its lease expires")


class PushHTTPSession(HTTPSession):
    def post(self, url, **kwargs):
        return super().post(url, allow_redirects=False, **kwargs)


def send_due_push() -> None:
    if not settings.push_configured:
        return
    now = utcnow()
    with database.SessionLocal() as db:
        deliveries = db.scalars(select(PushDelivery).where(PushDelivery.available_at <= now)
                               .order_by(PushDelivery.available_at).limit(8)).all()
        for delivery in deliveries:
            lease = utcnow() + LEASE
            claimed = db.execute(update(PushDelivery).where(PushDelivery.id == delivery.id, PushDelivery.available_at <= now)
                                 .values(available_at=lease).execution_options(synchronize_session=False)).rowcount
            db.commit()
            if not claimed:
                continue
            notice = db.get(TaskNotice, delivery.notice_id)
            subscription = db.get(PushSubscription, delivery.subscription_id)
            if not notice or not subscription or subscription.user_id != notice.user_id:
                continue
            status = 400
            if valid_push_endpoint(subscription.endpoint):
                try:
                    with PushHTTPSession() as http:
                        status = webpush(
                            {"endpoint": subscription.endpoint, "keys": subscription.keys},
                            data=json.dumps({"id": notice.id, "title": "JARVIS", "body": "You have a new update in Upcoming."}),
                            vapid_private_key=settings.push_private_key, vapid_claims={"sub": settings.push_subject},
                            ttl=3600, timeout=6, requests_session=http,
                        ).status_code
                except WebPushException as exc:
                    status = exc.response.status_code if exc.response is not None else 503
                except RequestException:
                    status = 503
                except (ValueError, TypeError):
                    logger.warning("Web Push could not encode a subscription")
            if status in {404, 410}:
                db.delete(subscription)
            elif (status in {408, 429} or status >= 500) and delivery.attempts < 4:
                delivery.attempts += 1
                delivery.available_at = utcnow() + timedelta(seconds=30 * 2 ** (delivery.attempts - 1))
            else:
                db.delete(delivery)
            db.commit()


async def poll_again(stop: asyncio.Event) -> None:
    try:
        await asyncio.wait_for(stop.wait(), timeout=4)
    except asyncio.TimeoutError:
        pass


async def scheduler_loop(stop: asyncio.Event) -> None:
    while not stop.is_set():
        try:
            await run_due_tasks()
        except Exception:
            logger.exception("Scheduler poll failed and will retry")
        await poll_again(stop)


async def run_due_tasks() -> None:
    tasks = await asyncio.to_thread(claim_tasks)
    await asyncio.gather(*(run_task(task) for task in tasks))


async def push_loop(stop: asyncio.Event) -> None:
    while not stop.is_set():
        try:
            await asyncio.to_thread(send_due_push)
        except Exception:
            logger.exception("Web Push poll failed and will retry")
        await poll_again(stop)
