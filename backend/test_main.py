import base64
import asyncio
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import date, datetime, time, timedelta, timezone
from io import BytesIO
import json
import os
from pathlib import Path
import runpy
import tempfile
from threading import Thread
import unittest
from unittest.mock import AsyncMock, Mock, call, patch
from urllib.parse import parse_qs, urlsplit
from zoneinfo import ZoneInfo

from cryptography.fernet import Fernet
import httpx
from fastapi.testclient import TestClient
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject
from sqlalchemy import select

from app import database, http_client, scheduler
from app.config import _local_app_allowlist, settings
from app.models import CalendarConnection, PushDelivery, ScheduledTask, utcnow
from app.security import rate_limiter
import main


class DesktopCompanionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        source = Path(__file__).resolve().parents[1] / "frontend" / "public" / "jarvis-desktop.py"
        cls.desktop = runpy.run_path(str(source))

    def test_hover_fires_once_per_target_and_supports_hotkey(self):
        tracker = self.desktop["HoverTracker"]()
        self.assertIsNone(tracker.update((100, 100), False, 0))
        self.assertIsNone(tracker.update((100, 100), False, 0.25))
        self.assertEqual(tracker.update((100, 100), False, 0.32), "hover")
        self.assertIsNone(tracker.update((100, 100), False, 2))
        self.assertIsNone(tracker.update((180, 140), False, 3))
        self.assertIsNone(tracker.update((182, 141), False, 3.2))
        self.assertEqual(tracker.update((182, 141), False, 3.35), "hover")
        self.assertIsNone(tracker.update((182, 141), False, 8))
        self.assertEqual(tracker.update((182, 141), True, 9), "hotkey")
        self.assertIsNone(tracker.update((182, 141), True, 10))
        self.assertEqual(self.desktop["screen_region"]((-1910, -20), (-1920, -200, 0, 880)), (-1920, -200, -1020, 370))

    def test_hover_holds_the_same_control_and_detects_an_adjacent_one(self):
        tracker = self.desktop["HoverTracker"]()
        self.assertIsNone(tracker.update((204, 104), False, 0))
        self.assertEqual(tracker.update((204, 104), False, 0.53), "hover")
        tracker.bounds = (192, 95, 208, 117)
        self.assertIsNone(tracker.update((194, 116), False, 0.8))
        self.assertIsNone(tracker.update((207, 104), False, 1.2))
        self.assertIsNone(tracker.update((210, 104), False, 1.5))
        self.assertEqual(tracker.update((210, 104), False, 1.82), "hover")
        self.assertEqual(self.desktop["detail_region"]((0, 100), (-900, 0, 15, 500), (-4, 92, 12, 108)), (-445, 0, 15, 300))

    def test_hover_word_checks_letters_and_hit_coordinates(self):
        span = self.desktop["word_span"]
        self.assertEqual(span("A well-known example", 8), (2, 12))
        self.assertIsNone(span("A well-known example", 12))
        self.assertEqual(span("cafe\N{COMBINING ACUTE ACCENT} or tea", 4), (0, 5))
        bounds = self.desktop["text_range_bounds"]
        self.assertEqual(bounds((100.5, 40, 51, 15), (120, 44)), (101, 40, 152, 55))
        self.assertIsNone(bounds((100.5, 40, 51, 15), (100, 44)))
        self.assertIsNone(bounds((100, 40, 51, 15), (120, 55)))
        self.assertIsNone(bounds((100, 40, 51, 15), (170, 44)))
        self.assertEqual(self.desktop["visible_region"]((-10, 50, 600, 250), (0, 0, 500, 500)), (0, 50, 500, 250))
        tracker = self.desktop["HoverTracker"]()
        self.assertIsNone(tracker.update((100, 44), False, 0))
        self.assertEqual(tracker.update((100, 44), False, 0.52), "hover")
        self.assertIsNone(tracker.update((102, 46), False, 1.1))
        self.assertIsNone(tracker.update((100, 50), False, 1.2))
        self.assertEqual(tracker.update((100, 50), False, 1.52), "hover")

    def test_word_hit_excludes_whitespace_and_the_row_below(self):
        class WordRange:
            def __init__(self, text, width):
                self.text = text
                self.width = width

            def GetText(self, _):
                return self.text

            def FindText(self, word, backwards, ignore_case):
                return WordRange(word, 35)

            def GetBoundingRectangles(self):
                return (-120.5, -60, self.width, 12)

        word = WordRange("index \r\n", 60)
        hit = self.desktop["hit_test_word"]
        self.assertEqual(hit(word, (-112, -49)), {"word": "index", "bounds": (-120, -60, -85, -48)})
        self.assertIsNone(hit(word, (-112, -48)))
        self.assertIsNone(hit(word, (-80, -56)))

    def test_leaving_hover_invalidates_the_previous_row_before_the_next_result(self):
        class TwoRows:
            point = (200, 100)

            def sample(self):
                return self.point, False, False

            def selection_input(self):
                return False, False

            def at_text_cursor(self):
                return True

        class Lookup:
            def read(self, point, prefer_word=False):
                if point[1] == 100:
                    return {"word": "first", "bounds": (190, 92, 220, 104)}
                return {"word": "second", "bounds": (190, 104, 220, 116)}

        desktop = TwoRows()
        origin = "http://localhost:8000"
        server = self.desktop["CompanionServer"](desktop, {origin}, {origin}, "", port=0, lookup=Lookup())
        worker = Thread(target=server.serve_forever, daemon=True)
        worker.start()
        try:
            with httpx.Client(base_url=f"http://127.0.0.1:{server.server_port}", timeout=5) as client:
                start = client.post("/session", headers={"Origin": origin}).raise_for_status()
                headers = {"Origin": origin, "X-Jarvis-Session": start.json()["session"]}
                with client.stream("GET", "/events", headers=headers) as response:
                    events = (json.loads(line) for line in response.raise_for_status().iter_lines() if line)
                    first = next(item for item in events if item["kind"] == "hover")
                    self.assertEqual(first["control"]["word"], "first")
                    desktop.point = (200, 108)
                    self.assertEqual(next(events)["kind"], "hover-left")
                    self.assertEqual(client.get(f"/frame/{first['target']}", headers=headers).status_code, 410)
                    second = next(item for item in events if item["kind"] == "hover")
                    self.assertEqual(second["control"]["word"], "second")
                    client.delete("/session", headers=headers).raise_for_status()
        finally:
            server.shutdown()
            server.server_close()
            worker.join(timeout=2)

    def test_native_tooltip_flips_at_the_edges_of_the_current_monitor(self):
        position = self.desktop["tooltip_position"]
        self.assertEqual(position((100, 100), (0, 0, 1920, 1040), (320, 90)), (118, 124))
        self.assertEqual(position((-25, 855), (-1920, -200, 0, 880), (320, 90)), (-363, 751))
        label = self.desktop["control_label"]
        self.assertEqual(label({"name": "Track Changes", "role": "toggle", "state": "off"}), "Track Changes · toggle · Off")

    def test_selection_gesture_detects_drag_double_click_and_keyboard_selection(self):
        detector = self.desktop["SelectionGesture"]()
        self.assertIsNone(detector.update((10, 20), True, False, 0))
        self.assertIsNone(detector.update((10, 20), False, False, 0.1))
        self.assertIsNone(detector.update((10, 20), True, False, 0.25))
        self.assertEqual(detector.update((10, 20), False, False, 0.3), "mouse")
        self.assertIsNone(detector.update((10, 20), True, False, 1))
        self.assertIsNone(detector.update((30, 20), True, False, 1.1))
        self.assertEqual(detector.update((30, 20), False, False, 1.2), "mouse")
        self.assertIsNone(detector.update((30, 20), False, True, 1.5))
        self.assertEqual(detector.update((30, 20), False, False, 1.6), "keyboard")

    def test_selected_text_is_delivered_with_hover_turned_off(self):
        class SelectionDesktop:
            ticks = 0

            def sample(self):
                self.ticks += 1
                return (200 if self.ticks < 3 else 240, 100), False, False

            def selection_input(self):
                return self.ticks in {2, 3}, False

            def at_text_cursor(self):
                return True

        class Lookup:
            def read(self, point, source):
                return {"text": "  selected terminology  "} if source == "mouse-text" else None

        origin = "http://localhost:8000"
        server = self.desktop["CompanionServer"](SelectionDesktop(), {origin}, {origin}, "", port=0, lookup=Lookup())
        worker = Thread(target=server.serve_forever, daemon=True)
        worker.start()
        try:
            with httpx.Client(base_url=f"http://127.0.0.1:{server.server_port}", timeout=5) as client:
                start = client.post("/session", headers={"Origin": origin})
                headers = {"Origin": origin, "X-Jarvis-Session": start.json()["session"]}
                client.post("/options", headers=headers, json={"hover": False}).raise_for_status()
                with client.stream("GET", "/events", headers=headers) as response:
                    events = (json.loads(line) for line in response.iter_lines() if line)
                    selected = next(item for item in events if item["kind"] == "selection")
                    self.assertEqual(selected["selected_text"], "selected terminology")
                    client.delete("/session", headers=headers).raise_for_status()
        finally:
            server.shutdown()
            server.server_close()
            worker.join(timeout=2)

    def test_companion_pairs_one_site_and_returns_only_one_frame_per_target(self):
        class FakeDesktop:
            ticks = 0
            captures = 0

            def sample(self):
                self.ticks += 1
                return (-16, 180), self.ticks == 2, False

            def selection_input(self):
                return False, False

            def at_text_cursor(self):
                return False

            def capture(self, point):
                if point != (-16, 180):
                    raise AssertionError("Frame was not requested for the native pointer")
                self.captures += 1
                if self.captures == 1:
                    raise OSError("Transient capture failure")
                return b"jpeg-sample"

        class FakeTooltip:
            detail = ""

            def show(self, point, title, detail):
                self.detail = detail

            def hide(self):
                self.detail = ""

        origin = "https://jarvis.example"
        tooltip = FakeTooltip()
        server = self.desktop["CompanionServer"](FakeDesktop(), {origin, "https://another.example"}, set(), "test-pair", port=0, tooltip=tooltip)
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            with httpx.Client(base_url=f"http://127.0.0.1:{server.server_port}", timeout=5) as client:
                self.assertEqual(client.post("/session", headers={"Origin": "https://invalid.example"}).status_code, 403)
                self.assertEqual(client.post("/session", headers={"Origin": origin}).status_code, 401)
                start = client.post("/session", headers={"Origin": origin, "Authorization": "Bearer test-pair"})
                self.assertEqual(start.status_code, 201)
                headers = {"Origin": origin, "X-Jarvis-Session": start.json()["session"]}
                self.assertEqual(client.get("/events", headers={**headers, "Origin": "https://another.example"}).status_code, 403)
                with client.stream("GET", "/events", headers=headers) as response:
                    self.assertEqual(response.status_code, 200)
                    events = (json.loads(line) for line in response.iter_lines() if line)
                    target = next(item for item in events if item["kind"] == "hotkey")["target"]
                    self.assertEqual(client.get(f"/frame/{target}", headers=headers).status_code, 422)
                    frame = client.get(f"/frame/{target}", headers=headers)
                    self.assertEqual(frame.content, b"jpeg-sample")
                    self.assertEqual(client.get(f"/frame/{target}", headers=headers).status_code, 410)
                    client.post(f"/present/{target}", headers=headers, json={"text": "Final explanation", "revision": 2})
                    client.post(f"/present/{target}", headers=headers, json={"text": "Stale fragment", "revision": 1})
                    self.assertEqual(tooltip.detail, "Final explanation")
                    self.assertEqual(client.delete("/session", headers=headers).status_code, 200)
                    self.assertEqual(next(events)["kind"], "stopped")
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=2)

    def test_installed_companion_pairs_only_after_windows_approval(self):
        origin = self.desktop["LIVE_ORIGIN"]
        approval = Mock(side_effect=[False, True])
        server = self.desktop["CompanionServer"](None, {origin}, set(), "unused", port=0, approve=approval)
        worker = Thread(target=server.serve_forever, daemon=True)
        worker.start()
        try:
            with httpx.Client(base_url=f"http://127.0.0.1:{server.server_port}", timeout=5) as client:
                response = client.post("/session", headers={"Origin": "https://another.example"})
                self.assertEqual(response.status_code, 403)
                approval.assert_not_called()
                headers = {"Origin": origin}
                self.assertEqual(client.post("/session", headers={**headers, "Authorization": "Bearer wrong"}).status_code, 401)
                approval.assert_not_called()
                self.assertEqual(client.post("/session", headers=headers).status_code, 403)
                self.assertIsNone(server.share)
                started = client.post("/session", headers=headers).raise_for_status()
                self.assertEqual(started.headers["Access-Control-Allow-Origin"], origin)
                self.assertEqual(approval.call_args_list, [call(origin), call(origin)])
                headers["X-Jarvis-Session"] = started.json()["session"]
                client.delete("/session", headers=headers).raise_for_status()
        finally:
            server.shutdown()
            server.server_close()
            worker.join(timeout=2)


class FakeStreamClient:
    response = None
    last_body = None
    last_stream = None
    last_post_url = None
    last_post_headers = None
    last_post_json = None
    get_responses = []

    def build_request(self, method, url, headers, json):
        self.__class__.last_body = json
        return httpx.Request(method, url, headers=headers, json=json)

    async def send(self, _request, stream=False):
        self.__class__.last_stream = stream
        return self.__class__.response

    async def post(self, url, headers=None, json=None, timeout=None):
        self.__class__.last_post_url = url
        self.__class__.last_post_headers = headers
        self.__class__.last_post_json = json
        return self.__class__.response

    async def get(self, url, params=None, headers=None, timeout=None):
        if self.__class__.get_responses:
            return self.__class__.get_responses.pop(0)
        raise AssertionError(f"Unexpected GET {url}")


class JarvisMultiUserTests(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        db_path = Path(self.tmpdir.name) / "test_jarvis.db"
        database.configure_database(f"sqlite:///{db_path.as_posix()}")
        database.init_db()
        rate_limiter.reset()
        http_client.weather_cache.clear()
        http_client.news_cache.clear()
        http_client.search_cache.clear()
        FakeStreamClient.get_responses = []
        self.client = TestClient(main.app, base_url="http://localhost")

    def tearDown(self):
        self.client.close()
        database.engine.dispose()
        self.tmpdir.cleanup()

    def _register(self, email, name, password="Password123"):
        resp = self.client.post(
            "/api/v1/auth/register",
            json={"email": email, "display_name": name, "password": password},
        )
        self.assertEqual(resp.status_code, 201, resp.text)
        data = resp.json()
        return data["access_token"], data["user"]

    def test_project_pdf_pages_and_conversations_are_private(self):
        alice, _ = self._register("project-owner@example.com", "Owner")
        bob, _ = self._register("project-guest@example.com", "Guest")
        owner = {"Authorization": f"Bearer {alice}"}
        guest = {"Authorization": f"Bearer {bob}"}
        project = self.client.post("/api/v1/projects", headers=owner, json={"name": "Atlas", "context": "A private project"}).json()
        base = f"/api/v1/projects/{project['id']}"
        chat = self.client.post("/api/v1/conversations", headers=owner, json={"project_id": project["id"]})
        self.assertEqual(chat.status_code, 201)
        self.assertEqual(self.client.post("/api/v1/conversations", headers=guest, json={"project_id": project["id"]}).status_code, 404)
        writer = PdfWriter()
        for sentence in ("Introduction", "Atlas deployment uses a blue switch"):
            page = writer.add_blank_page(width=200, height=200)
            page[NameObject("/Resources")] = DictionaryObject({NameObject("/Font"): DictionaryObject({
                NameObject("/F1"): DictionaryObject({NameObject("/Type"): NameObject("/Font"),
                    NameObject("/Subtype"): NameObject("/Type1"), NameObject("/BaseFont"): NameObject("/Helvetica")}),
            })})
            stream = DecodedStreamObject()
            stream.set_data(f"BT /F1 12 Tf 10 100 Td ({sentence}) Tj ET".encode())
            page[NameObject("/Contents")] = writer._add_object(stream)
        pdf = BytesIO()
        writer.write(pdf)
        upload = self.client.post(f"{base}/documents?filename=Guide.pdf", headers=owner, content=pdf.getvalue())
        self.assertEqual(upload.status_code, 201, upload.text)
        excerpts = self.client.get(f"{base}/context?query=deployment+switch", headers=owner).json()["excerpts"]
        self.assertEqual(excerpts[0]["page"], 2)
        self.assertIn("blue switch", excerpts[0]["text"])
        self.assertEqual(self.client.get(f"{base}/context?query=deployment", headers=guest).status_code, 404)
        self.assertEqual(self.client.delete(base, headers=owner).status_code, 204)
        self.assertIsNone(self.client.get(f"/api/v1/conversations/{chat.json()['id']}", headers=owner).json()["project_id"])

    def test_routine_requires_the_reviewed_version_and_starts_a_timer(self):
        token, _ = self._register("routine-owner@example.com", "Routines")
        headers = {"Authorization": f"Bearer {token}"}
        routine = {"name": "Interview prep", "steps": [{"kind": "timer", "value": "Review answers", "minutes": 30}]}
        created = self.client.post("/api/v1/routines", headers=headers, json=routine).json()
        path = f"/api/v1/routines/{created['id']}"
        updated = self.client.put(path, headers=headers, json={**routine, "name": "Study"}).json()
        self.assertEqual(self.client.post(f"{path}/run", headers=headers, json={"version": created["version"], "timezone": "UTC"}).status_code, 409)
        result = self.client.post(f"{path}/run", headers=headers, json={"version": updated["version"], "timezone": "UTC"})
        self.assertEqual(result.json()["steps"][0]["status"], "success")
        self.assertEqual(self.client.get("/api/v1/tasks", headers=headers).json()[0]["content"], "Review answers")

    def test_calendar_free_slots_skip_overlapping_events(self):
        from app.routers.calendar import find_slots

        day = datetime(2027, 1, 3, 9, tzinfo=timezone.utc)
        def timestamp(minute):
            return (day + timedelta(minutes=minute)).isoformat()

        slots = find_slots(day, day + timedelta(hours=3), timedelta(minutes=30), [
            {"start": timestamp(20), "end": timestamp(65)}, {"start": timestamp(50), "end": timestamp(100)},
        ])
        self.assertEqual([slot["start"].isoformat() for slot in slots], [timestamp(100), timestamp(130)])

    def test_vercel_scheduler_requires_its_secret(self):
        with patch.dict(os.environ, {"VERCEL": "1", "CRON_SECRET": "test-scheduler-secret"}), patch(
            "main.run_due_tasks", new_callable=AsyncMock
        ) as due, patch("main.send_due_push") as push:
            path = "/api/internal/scheduled-tasks"
            self.assertEqual(self.client.post(path).status_code, 401)
            self.assertEqual(self.client.post(path, headers={"Authorization": "Bearer wrong"}).status_code, 401)
            due.assert_not_awaited()
            push.assert_not_called()
            response = self.client.post(path, headers={"Authorization": "Bearer test-scheduler-secret"})
            self.assertEqual(response.status_code, 200)
            due.assert_awaited_once()
            push.assert_called_once()

    def test_scheduled_reminder_delivers_once_and_is_private(self):
        alice, _ = self._register("reminders@example.com", "Reminders")
        bob, _ = self._register("separate@example.com", "Separate")
        owner = {"Authorization": f"Bearer {alice}"}
        other = {"Authorization": f"Bearer {bob}"}
        response = self.client.post("/api/v1/tasks", headers=owner, json={
            "kind": "reminder", "content": "Stretch", "delay_minutes": 1, "timezone": "Asia/Kolkata",
        })
        self.assertEqual(response.status_code, 201, response.text)
        task_id = response.json()["id"]
        self.assertEqual(self.client.get("/api/v1/tasks", headers=other).json(), [])
        self.assertEqual(self.client.delete(f"/api/v1/tasks/{task_id}", headers=other).status_code, 204)
        with database.SessionLocal() as db:
            db.get(ScheduledTask, task_id).next_run_at = utcnow() - timedelta(seconds=1)
            db.commit()
        claimed = scheduler.claim_tasks()
        self.assertEqual([task.id for task in claimed], [task_id])
        self.assertEqual(scheduler.claim_tasks(), [])
        asyncio.run(scheduler.run_task(claimed[0]))
        asyncio.run(scheduler.run_task(claimed[0]))
        notices = self.client.get("/api/v1/notices", headers=owner).json()
        self.assertEqual(len(notices), 1)
        self.assertEqual(notices[0]["lines"], [{"text": "Stretch", "url": ""}])
        self.assertEqual(self.client.get("/api/v1/notices", headers=other).json(), [])
        self.assertEqual(self.client.get("/api/v1/tasks", headers=owner).json(), [])

    def test_weekly_and_weekday_schedules_keep_their_local_time(self):
        tz = ZoneInfo("America/New_York")
        after = datetime(2026, 3, 6, 15, tzinfo=timezone.utc)
        weekday = scheduler.next_run(date(2026, 3, 7), time(8), tz, "weekdays", after)
        weekly = scheduler.next_run(date(2026, 3, 6), time(8), tz, "weekly", after)
        self.assertEqual(weekday, datetime(2026, 3, 9, 12, tzinfo=timezone.utc))
        self.assertEqual(weekly, datetime(2026, 3, 13, 12, tzinfo=timezone.utc))

    def test_briefing_creates_notice_and_push_outbox(self):
        token, _ = self._register("briefing@example.com", "Briefing")
        headers = {"Authorization": f"Bearer {token}"}
        configured = replace(settings, push_private_key="key", push_public_key="public", push_subject="mailto:admin@example.com")
        args = {"endpoint": "https://fcm.googleapis.com/fcm/send/demo", "keys": {"p256dh": "A" * 87, "auth": "A" * 22}}
        with patch("app.routers.automation.settings", configured):
            self.assertEqual(self.client.put("/api/v1/push/subscription", headers=headers, json=args).status_code, 204)
        result = self.client.post("/api/v1/tasks", headers=headers, json={
            "kind": "briefing", "when": (utcnow() + timedelta(minutes=1)).isoformat(),
            "timezone": "UTC", "repeat": "daily", "location": "Mumbai",
        })
        self.assertEqual(result.status_code, 201)
        with database.SessionLocal() as db:
            db.get(ScheduledTask, result.json()["id"]).next_run_at = utcnow() - timedelta(seconds=1)
            db.commit()
        task = scheduler.claim_tasks()[0]
        weather = {"location": "Mumbai", "condition": "Clear", "current": {"temperature_2m": 29}, "current_units": {"temperature_2m": "°C"}}
        news = {"news": [{"title": "A headline", "source": "News", "link": "https://example.com/"}]}
        with patch("app.scheduler.settings", configured), patch("app.scheduler.get_weather", AsyncMock(return_value=weather)), patch("app.scheduler.get_news", AsyncMock(return_value=news)):
            asyncio.run(scheduler.run_task(task))
            with database.SessionLocal() as db:
                self.assertIsNotNone(db.scalar(select(PushDelivery)))
            with patch("app.scheduler.webpush", return_value=httpx.Response(201)) as push:
                scheduler.send_due_push()
                push.assert_called_once()
            with database.SessionLocal() as db:
                self.assertIsNone(db.scalar(select(PushDelivery)))
        notice = self.client.get("/api/v1/notices", headers=headers).json()[0]
        self.assertIn("29°C", notice["lines"][0]["text"])
        self.assertEqual(notice["lines"][1]["url"], "https://example.com/")
        self.assertEqual(len(self.client.get("/api/v1/tasks", headers=headers).json()), 1)

    def test_calendar_authorization_state_is_single_use_and_token_is_encrypted(self):
        token, user = self._register("calendar@example.com", "Calendar")
        headers = {"Authorization": f"Bearer {token}"}
        key = Fernet.generate_key()
        config = replace(settings, calendar_client_id="test-client", calendar_client_secret="test-secret",
                         calendar_redirect_uri="http://localhost:5173/", calendar_encryption_key=key.decode())
        scope = "https://www.googleapis.com/auth/calendar.events.readonly"
        with patch("app.routers.calendar.settings", config), patch("app.routers.calendar.request_token", AsyncMock(return_value={
            "refresh_token": "demo-refresh-token", "scope": scope,
        })) as exchange:
            response = self.client.post("/api/v1/calendar/authorize", headers=headers)
            query = parse_qs(urlsplit(response.json()["url"]).query)
            self.assertEqual(query["scope"], [scope])
            self.assertEqual(query["code_challenge_method"], ["S256"])
            state = query["state"][0]
            callback = {"code": "demo-code", "state": state}
            self.assertEqual(self.client.post("/api/v1/calendar/complete", headers=headers, json={**callback, "state": "x" * 32}).status_code, 400)
            self.assertEqual(self.client.post("/api/v1/calendar/complete", headers=headers, json=callback).status_code, 200)
            self.assertEqual(self.client.post("/api/v1/calendar/complete", headers=headers, json=callback).status_code, 400)
            exchange.assert_awaited_once()
            with database.SessionLocal() as db:
                record = db.get(CalendarConnection, user["id"])
                self.assertNotIn("demo-refresh-token", record.refresh_token)
                self.assertEqual(Fernet(key).decrypt(record.refresh_token.encode()), b"demo-refresh-token")

    def test_focus_routine_retains_timer_when_an_app_cannot_open(self):
        token, _ = self._register("focus@example.com", "Focus")
        headers = {"Authorization": f"Bearer {token}"}
        body = {"minutes": 45, "timezone": "UTC"}
        with patch("app.routers.tools.settings", replace(settings, enable_local_system_commands=False)):
            self.assertEqual(self.client.post("/api/v1/system/focus", headers=headers, json=body).status_code, 403)
        with patch("app.routers.automation._require_local_system"), patch("app.routers.automation.settings", replace(settings,
            focus_app="Visual Studio Code", focus_dashboard_url="https://example.com/",
        )), patch("app.routers.automation.execute_system_command", AsyncMock(side_effect=ValueError("Missing app"))), patch(
            "app.routers.automation.open_local_website", AsyncMock(return_value={"status": "success"}),
        ) as dashboard:
            result = self.client.post("/api/v1/system/focus", headers=headers, json=body)
        self.assertEqual(result.status_code, 200, result.text)
        self.assertEqual([step["status"] for step in result.json()["steps"]], ["success", "error", "success"])
        self.assertEqual(self.client.get("/api/v1/tasks", headers=headers).json()[0]["kind"], "focus")
        dashboard.assert_awaited_once()

    def test_public_health_and_settings(self):
        health = self.client.get("/api/v1/health")
        self.assertEqual(health.status_code, 200)
        self.assertEqual(health.json()["modules"]["database"], "operational")
        with patch("app.routers.settings.settings", replace(settings, enable_local_system_commands=False)):
            cfg = self.client.get("/api/v1/settings")
        self.assertEqual(cfg.status_code, 200)
        self.assertIn("voice_languages", cfg.json())
        self.assertFalse(cfg.json()["local_system_commands_enabled"])
        with patch("app.routers.settings.check_db_health", return_value=False):
            degraded = self.client.get("/api/v1/health")
        self.assertEqual(degraded.status_code, 503)

    def test_protected_routes_require_auth(self):
        self.assertEqual(self.client.post("/api/v1/proxy/chat", json={"messages": [{"role": "user", "content": "hi"}]}).status_code, 401)
        self.assertEqual(self.client.get("/api/v1/search", params={"query": "ai"}).status_code, 401)
        self.assertEqual(self.client.get("/api/v1/weather", params={"location": "London"}).status_code, 401)
        self.assertEqual(self.client.get("/api/v1/news").status_code, 401)
        self.assertEqual(self.client.get("/api/v1/conversations").status_code, 401)
        self.assertEqual(self.client.get("/api/v1/memories").status_code, 401)
        self.assertEqual(self.client.get("/api/v1/preferences").status_code, 401)
        self.assertEqual(self.client.post("/api/v1/system/execute", json={"action": "calculator"}).status_code, 401)

    def test_account_deletion_removes_only_owners_data_and_sessions(self):
        alice_token, _ = self._register("delete@example.com", "Delete User")
        bob_token, _ = self._register("keep@example.com", "Keep User")
        alice = {"Authorization": f"Bearer {alice_token}"}
        bob = {"Authorization": f"Bearer {bob_token}"}
        conv = self.client.post("/api/v1/conversations", headers=alice, json={"title": "Private"}).json()
        self.client.post(f"/api/v1/conversations/{conv['id']}/messages", headers=alice, json={"role": "user", "content": "Private message"})
        self.client.post("/api/v1/memories", headers=alice, json={"fact": "Private memory"})
        self.client.post("/api/v1/memories", headers=bob, json={"fact": "Keep memory"})
        wrong = self.client.request("DELETE", "/api/v1/auth/me", headers=alice, json={"password": "WrongPassword1"})
        self.assertEqual(wrong.status_code, 400)
        self.assertEqual(self.client.get("/api/v1/auth/me", headers=alice).status_code, 200)
        deleted = self.client.request("DELETE", "/api/v1/auth/me", headers=alice, json={"password": "Password123"})
        self.assertEqual(deleted.status_code, 204)
        self.assertEqual(self.client.get("/api/v1/auth/me", headers=alice).status_code, 401)
        self.assertEqual(self.client.get("/api/v1/auth/me", headers=bob).status_code, 200)
        self.assertEqual(len(self.client.get("/api/v1/memories", headers=bob).json()), 1)
        with database.SessionLocal() as db:
            from app.models import Conversation, Memory, Message, User, UserSession
            self.assertIsNone(db.get(Conversation, conv["id"]))
            self.assertEqual(db.query(Message).count(), 0)
            self.assertEqual(db.query(Memory).count(), 1)
            self.assertEqual(db.query(User).count(), 1)
            self.assertEqual(db.query(UserSession).count(), 1)

    def test_proxy_rejects_unbounded_or_unsupported_payloads(self):
        token, _ = self._register("limits@example.com", "Limits")
        headers = {"Authorization": f"Bearer {token}"}
        with patch.dict(os.environ, {"GEMINI_API_KEY": "test-key"}):
            huge = self.client.post("/api/v1/proxy/chat", headers=headers, json={"messages": [{"role": "user", "content": "x" * 60001}]})
            bad_tool = self.client.post("/api/v1/proxy/chat", headers=headers, json={"messages": [{"role": "user", "content": "hello"}], "tools": [{"type": "function", "function": {"name": "run_shell"}}]})
            bad_choice = self.client.post("/api/v1/proxy/chat", headers=headers, json={"messages": [{"role": "user", "content": "hello"}], "tool_choice": {"type": "function"}})
        self.assertEqual(huge.status_code, 413)
        self.assertEqual(bad_tool.status_code, 400)
        self.assertEqual(bad_choice.status_code, 400)

    def test_registration_login_password_change_and_logout(self):
        weak = self.client.post("/api/v1/auth/register", json={
            "email": "weak@example.com", "display_name": "Weak", "password": "passwordonly",
        })
        self.assertEqual(weak.status_code, 422)

        token1, user = self._register("Alice@Example.com", "Alice")
        self.assertEqual(user["email"], "alice@example.com")

        dup = self.client.post("/api/v1/auth/register", json={
            "email": "alice@example.com", "display_name": "Alice Two", "password": "Password123",
        })
        self.assertEqual(dup.status_code, 409)

        bad_login = self.client.post("/api/v1/auth/login", json={
            "email": "alice@example.com", "password": "WrongPassword9",
        })
        self.assertEqual(bad_login.status_code, 401)

        login2 = self.client.post("/api/v1/auth/login", json={
            "email": "alice@example.com", "password": "Password123",
        })
        self.assertEqual(login2.status_code, 200)
        token2 = login2.json()["access_token"]

        sessions = self.client.get("/api/v1/auth/sessions", headers={"Authorization": f"Bearer {token2}"})
        self.assertEqual(sessions.status_code, 200)
        self.assertEqual(len(sessions.json()), 2)

        # Changing password revokes token1 while keeping token2 active.
        changed = self.client.post(
            "/api/v1/auth/change-password",
            headers={"Authorization": f"Bearer {token2}"},
            json={"current_password": "Password123", "new_password": "NewPassword456"},
        )
        self.assertEqual(changed.status_code, 200)
        self.assertEqual(changed.json()["revoked_other_sessions"], 1)
        self.assertEqual(self.client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token1}"}).status_code, 401)
        self.assertEqual(self.client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token2}"}).status_code, 200)

        out = self.client.post("/api/v1/auth/logout", headers={"Authorization": f"Bearer {token2}"})
        self.assertEqual(out.status_code, 200)
        self.assertEqual(self.client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token2}"}).status_code, 401)

    def test_strict_multi_user_data_isolation(self):
        alice_token, _ = self._register("alice@example.com", "Alice")
        bob_token, _ = self._register("bob@example.com", "Bob")
        alice_h = {"Authorization": f"Bearer {alice_token}"}
        bob_h = {"Authorization": f"Bearer {bob_token}"}

        # Preferences isolated
        self.client.put("/api/v1/preferences", headers=alice_h, json={
            "voice_enabled": False, "voice_lang": "en-GB", "voice_rate": 1.2, "voice_pitch": 1.0,
            "voice_name": "UK Voice", "auto_send_voice": True, "system_persona": "Use British spelling.",
        })
        bob_prefs = self.client.get("/api/v1/preferences", headers=bob_h).json()
        self.assertTrue(bob_prefs["voice_enabled"])
        self.assertEqual(bob_prefs["voice_lang"], "en-US")
        self.assertEqual(bob_prefs["system_persona"], "")

        # Memories isolated
        mem = self.client.post("/api/v1/memories", headers=alice_h, json={"fact": "Alice loves Rust"}).json()
        self.assertEqual(len(self.client.get("/api/v1/memories", headers=bob_h).json()), 0)
        self.assertEqual(self.client.delete(f"/api/v1/memories/{mem['id']}", headers=bob_h).status_code, 404)

        # Conversations & messages isolated
        conv = self.client.post("/api/v1/conversations", headers=alice_h, json={"title": "New conversation"}).json()
        msg = self.client.post(
            f"/api/v1/conversations/{conv['id']}/messages",
            headers=alice_h,
            json={"role": "user", "content": "Private Alice prompt"},
        )
        self.assertEqual(msg.status_code, 201)
        conv_detail = self.client.get(f"/api/v1/conversations/{conv['id']}", headers=alice_h).json()
        self.assertEqual(conv_detail["title"], "Private Alice prompt")
        self.assertEqual(len(conv_detail["messages"]), 1)

        # Bob cannot view, modify, post into, or delete Alice's conversation.
        self.assertEqual(len(self.client.get("/api/v1/conversations", headers=bob_h).json()), 0)
        self.assertEqual(self.client.get(f"/api/v1/conversations/{conv['id']}", headers=bob_h).status_code, 404)
        self.assertEqual(self.client.patch(f"/api/v1/conversations/{conv['id']}", headers=bob_h, json={"title": "Hijacked"}).status_code, 404)
        self.assertEqual(self.client.post(f"/api/v1/conversations/{conv['id']}/messages", headers=bob_h, json={"role": "user", "content": "Inject"}).status_code, 404)
        self.assertEqual(self.client.delete(f"/api/v1/conversations/{conv['id']}", headers=bob_h).status_code, 404)

    def test_simultaneous_multi_user_requests(self):
        tokens = []
        for idx in range(5):
            token, _ = self._register(f"user{idx}@example.com", f"User {idx}")
            tokens.append((idx, token))

        def user_workflow(item):
            idx, token = item
            headers = {"Authorization": f"Bearer {token}"}
            c = TestClient(main.app)
            try:
                conv = c.post("/api/v1/conversations", headers=headers, json={"title": "New conversation"})
                assert conv.status_code == 201
                cid = conv.json()["id"]
                m = c.post(f"/api/v1/conversations/{cid}/messages", headers=headers, json={"role": "user", "content": f"Secret {idx}"})
                assert m.status_code == 201
                mem = c.post("/api/v1/memories", headers=headers, json={"fact": f"Memory {idx}"})
                assert mem.status_code == 201
                fetched = c.get(f"/api/v1/conversations/{cid}", headers=headers).json()
                assert fetched["messages"][0]["content"] == f"Secret {idx}"
                assert len(c.get("/api/v1/memories", headers=headers).json()) == 1
                return idx
            finally:
                c.close()

        with ThreadPoolExecutor(max_workers=5) as pool:
            results = sorted(pool.map(user_workflow, tokens))
        self.assertEqual(results, [0, 1, 2, 3, 4])

    def test_direct_answer_streams_through_backend(self):
        token, _ = self._register("stream@example.com", "Stream User")
        headers = {"Authorization": f"Bearer {token}"}
        FakeStreamClient.response = httpx.Response(
            200,
            content=b'data: {"choices":[{"delta":{"content":"Hello"}}]}\n\ndata: [DONE]\n\n',
        )
        with patch.dict(os.environ, {"GEMINI_API_KEY": "test-key"}), patch(
            "app.routers.assistant.get_http_client", return_value=FakeStreamClient()
        ):
            response = self.client.post(
                "/api/v1/proxy/chat",
                headers=headers,
                json={"model": "gemini-2.5-flash", "messages": [{"role": "user", "content": "Hello"}], "stream": True},
            )
        self.assertEqual(response.status_code, 200)
        self.assertIn('"content":"Hello"', response.text)
        self.assertTrue(FakeStreamClient.last_stream)
        self.assertNotIn("apiKey", FakeStreamClient.last_body)

    def test_disallowed_model_and_upstream_error(self):
        token, _ = self._register("model@example.com", "Model User")
        headers = {"Authorization": f"Bearer {token}"}
        with patch.dict(os.environ, {"GEMINI_API_KEY": "test-key"}):
            bad_model = self.client.post(
                "/api/v1/proxy/chat",
                headers=headers,
                json={"model": "unauthorized-expensive-model", "messages": [{"role": "user", "content": "Hi"}]},
            )
        self.assertEqual(bad_model.status_code, 400)

        FakeStreamClient.response = httpx.Response(401, json={"error": {"message": "Invalid API key"}})
        with patch.dict(os.environ, {"GEMINI_API_KEY": "test-key"}), patch(
            "app.routers.assistant.get_http_client", return_value=FakeStreamClient()
        ):
            response = self.client.post(
                "/api/v1/proxy/chat",
                headers=headers,
                json={"model": "gemini-2.5-flash", "messages": [{"role": "user", "content": "Hello"}], "stream": True},
            )
        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.json()["detail"], "Invalid API key")

    def test_audio_transcription_fallback(self):
        token, _ = self._register("voice@example.com", "Voice User")
        headers = {"Authorization": f"Bearer {token}"}
        FakeStreamClient.response = httpx.Response(
            200,
            json={"candidates": [{"content": {"parts": [{"text": "What is the weather today?"}]}}]},
        )
        audio_b64 = base64.b64encode(b"fake-audio-bytes").decode("ascii")
        with patch.dict(os.environ, {"GEMINI_API_KEY": "test-key"}), patch(
            "app.routers.assistant.get_http_client", return_value=FakeStreamClient()
        ):
            ok = self.client.post(
                "/api/v1/audio/transcribe",
                headers=headers,
                json={"audio_base64": audio_b64, "mime_type": "audio/webm;codecs=opus", "language": "en-US"},
            )
            bad_mime = self.client.post(
                "/api/v1/audio/transcribe",
                headers=headers,
                json={"audio_base64": audio_b64, "mime_type": "application/x-executable", "language": "en-US"},
            )
        self.assertEqual(ok.status_code, 200)
        self.assertEqual(ok.json()["transcript"], "What is the weather today?")
        self.assertEqual(FakeStreamClient.last_post_json["contents"][0]["parts"][1]["inlineData"]["mimeType"], "audio/webm")
        self.assertEqual(FakeStreamClient.last_post_headers["x-goog-api-key"], "test-key")
        self.assertEqual(bad_mime.status_code, 400)

    def test_search_weather_and_news_tools(self):
        token, _ = self._register("tools@example.com", "Tools User")
        headers = {"Authorization": f"Bearer {token}"}

        captured = []
        timelimits = []

        class FakeDDGS:
            def __init__(self, **_kwargs):
                pass

            def __enter__(self):
                return self

            def __exit__(self, *_args):
                pass

            def text(self, _query, max_results, timelimit=None):
                captured.append(max_results)
                timelimits.append(timelimit)
                return [
                    {"title": "Source", "body": "Verified finding", "href": "https://example.com"},
                    {"title": "Unsafe", "body": "Bad link", "href": "javascript:alert(1)"},
                ]

        with patch("app.routers.tools.DDGS", FakeDDGS):
            res = self.client.get("/api/v1/search", headers=headers, params={"query": "recent finding", "max_results": 100})
        self.assertEqual(res.status_code, 200)
        self.assertEqual(captured, [4])
        self.assertEqual(len(res.json()["results"]), 1)
        self.assertEqual(res.json()["results"][0]["url"], "https://example.com")
        with patch("app.routers.tools.DDGS", FakeDDGS):
            fresh = self.client.get("/api/v1/search", headers=headers, params={"query": "recent finding", "freshness": "week"})
        self.assertEqual(fresh.status_code, 200)
        self.assertEqual(timelimits, [None, "w"])
        self.assertEqual(self.client.get("/api/v1/search", headers=headers, params={"query": "recent finding", "freshness": "year"}).status_code, 422)

        req = httpx.Request("GET", "https://mock.local")
        FakeStreamClient.get_responses = [
            httpx.Response(200, json={"results": [{"name": "Tokyo", "admin1": "Tokyo", "country": "Japan", "latitude": 35.68, "longitude": 139.69}]}, request=req),
            httpx.Response(200, json={"current": {"temperature_2m": 18, "weather_code": 2}, "current_units": {"temperature_2m": "°C"}, "daily": {}, "daily_units": {}}, request=req),
        ]
        with patch("app.routers.tools.get_http_client", return_value=FakeStreamClient()):
            w = self.client.get("/api/v1/weather", headers=headers, params={"location": "Tokyo"})
        self.assertEqual(w.status_code, 200)
        self.assertEqual(w.json()["condition"], "Partly cloudy")

        rss = """<?xml version="1.0"?><rss><channel><item><title>AI Update</title><link>https://news.example.com/1</link><source>Tech Daily</source><pubDate>Today</pubDate></item></channel></rss>"""
        FakeStreamClient.get_responses = [httpx.Response(200, text=rss, request=req)]
        with patch("app.routers.tools.get_http_client", return_value=FakeStreamClient()):
            n = self.client.get("/api/v1/news", headers=headers, params={"topic": "AI", "country": "UK"})
        self.assertEqual(n.status_code, 200)
        self.assertEqual(n.json()["country"], "GB")
        self.assertEqual(n.json()["news"][0]["title"], "AI Update")
        FakeStreamClient.get_responses = [httpx.Response(200, text=rss, request=req)]
        with patch("app.routers.tools.get_http_client", return_value=FakeStreamClient()):
            nepal = self.client.get("/api/v1/news", headers=headers, params={"topic": "technology", "country": "Nepal"})
        self.assertEqual(nepal.status_code, 200)
        self.assertEqual(nepal.json()["country"], "NP")
        invalid_country = self.client.get("/api/v1/news", headers=headers, params={"country": "Atlantis"})
        self.assertEqual(invalid_country.status_code, 400)

    def test_system_commands_disabled_by_default_and_allowlisted_when_enabled(self):
        token, _ = self._register("sys@example.com", "Sys User")
        headers = {"Authorization": f"Bearer {token}"}

        with patch("app.routers.tools.settings", replace(settings, enable_local_system_commands=False)):
            disabled = self.client.post("/api/v1/system/execute", headers=headers, json={"action": "calculator"})
        self.assertEqual(disabled.status_code, 403)

        enabled_settings = replace(settings, enable_local_system_commands=True)
        with patch("app.routers.tools.settings", enabled_settings), patch(
            "app.routers.tools.sys.platform", "win32"
        ), patch("app.routers.tools.subprocess.Popen") as launch:
            blocked = self.client.post("/api/v1/system/execute", headers=headers, json={"action": "cmd /c del files"})
            allowed = self.client.post("/api/v1/system/execute", headers=headers, json={"action": "calculator"})
        self.assertEqual(blocked.status_code, 400)
        self.assertEqual(allowed.status_code, 200)
        self.assertEqual(launch.call_args.args[0], ["calc.exe"])
        self.assertFalse(launch.call_args.kwargs["shell"])
        proxied_settings = replace(settings, enable_local_system_commands=True, trust_proxy_headers=True)
        with patch("app.routers.tools.settings", proxied_settings), patch("app.routers.tools.sys.platform", "win32"):
            proxied = self.client.post(
                "/api/v1/system/execute",
                headers={**headers, "X-Forwarded-For": "127.0.0.1"},
                json={"action": "calculator"},
            )
        self.assertEqual(proxied.status_code, 403)
        custom_settings = replace(settings, enable_local_system_commands=True, local_app_allowlist={"my editor": "C:\\Apps\\Editor.exe"})
        with patch("app.routers.tools.settings", custom_settings), patch("app.routers.tools.sys.platform", "win32"), patch("app.routers.tools.subprocess.Popen") as custom_launch:
            custom = self.client.post("/api/v1/system/execute", headers=headers, json={"action": "my editor"})
        self.assertEqual(custom.status_code, 200)
        self.assertEqual(custom_launch.call_args.args[0], ["C:\\Apps\\Editor.exe"])
        production_settings = replace(settings, env="production", enable_local_system_commands=True)
        with patch("app.routers.tools.settings", production_settings), patch("app.routers.tools.sys.platform", "win32"):
            production = self.client.post("/api/v1/system/execute", headers=headers, json={"action": "calculator"})
        self.assertEqual(production.status_code, 403)

    def test_local_app_allowlist_requires_absolute_executables(self):
        executable = str(Path(self.tmpdir.name) / "Editor.exe")
        with patch.dict(os.environ, {"LOCAL_APP_ALLOWLIST_JSON": '{"My Editor":"' + executable.replace('\\', '\\\\') + '"}'}):
            self.assertEqual(_local_app_allowlist(), {"my editor": executable})
        with patch.dict(os.environ, {"LOCAL_APP_ALLOWLIST_JSON": '{"Editor":"Editor.exe"}'}):
            with self.assertRaises(ValueError):
                _local_app_allowlist()

    def test_installed_start_menu_app_and_local_website(self):
        token, _ = self._register("open@example.com", "Open User")
        headers = {"Authorization": f"Bearer {token}"}
        programs = Path(self.tmpdir.name) / "Microsoft" / "Windows" / "Start Menu" / "Programs"
        programs.mkdir(parents=True)
        shortcut = programs / "Discord.lnk"
        shortcut.touch()
        enabled_settings = replace(settings, enable_local_system_commands=True)
        with patch.dict(os.environ, {"APPDATA": self.tmpdir.name, "PROGRAMDATA": ""}), patch(
            "app.routers.tools.settings", enabled_settings
        ), patch("app.routers.tools.sys.platform", "win32"), patch("app.routers.tools.os.startfile", create=True) as launch:
            app = self.client.post("/api/v1/system/execute", headers=headers, json={"action": "Discord"})
            website = self.client.post("/api/v1/system/open-website", headers=headers, json={"url": "https://example.com/docs"})
            invalid_url = self.client.post("/api/v1/system/open-website", headers=headers, json={"url": "file:///C:/secret.txt"})
        self.assertEqual(app.status_code, 200, app.text)
        self.assertEqual(website.status_code, 200, website.text)
        self.assertEqual(invalid_url.status_code, 400)
        self.assertEqual(launch.call_args_list[0].args[0], str(shortcut))
        self.assertEqual(launch.call_args_list[1].args[0], "https://example.com/docs")

    def test_rate_limiting_protects_endpoints(self):
        strict_settings = replace(settings, rate_limit_auth_per_min=2, trust_proxy_headers=True)
        with patch("app.routers.auth.settings", strict_settings):
            r1 = self.client.post("/api/v1/auth/login", headers={"X-Forwarded-For": "198.51.100.1"}, json={"email": "a@example.com", "password": "Password1"})
            r2 = self.client.post("/api/v1/auth/login", headers={"X-Forwarded-For": "198.51.100.2"}, json={"email": "a@example.com", "password": "Password1"})
            r3 = self.client.post("/api/v1/auth/login", headers={"X-Forwarded-For": "198.51.100.3"}, json={"email": "a@example.com", "password": "Password1"})
        self.assertEqual(r1.status_code, 401)
        self.assertEqual(r2.status_code, 401)
        self.assertEqual(r3.status_code, 429)

    def test_security_hardening_regressions(self):
        alice_token, _ = self._register("alice_sec@example.com", "Alice")
        bob_token, _ = self._register("bob_sec@example.com", "Bob")
        alice_h = {"Authorization": f"Bearer {alice_token}"}
        bob_h = {"Authorization": f"Bearer {bob_token}"}

        # 1. Cross-user message ID collision must return 409 rather than silently minting a new ID.
        alice_conv = self.client.post("/api/v1/conversations", headers=alice_h, json={"title": "Alice"}).json()
        alice_msg = self.client.post(
            f"/api/v1/conversations/{alice_conv['id']}/messages",
            headers=alice_h,
            json={"role": "user", "content": "Alice message"},
        ).json()
        bob_conv = self.client.post("/api/v1/conversations", headers=bob_h, json={"title": "Bob"}).json()
        collision = self.client.post(
            f"/api/v1/conversations/{bob_conv['id']}/messages",
            headers=bob_h,
            json={"id": alice_msg["id"], "role": "user", "content": "Colliding ID"},
        )
        self.assertEqual(collision.status_code, 409)

        # 2. Cookie-authenticated CSRF check blocks cross-origin Origin, Referer, and Sec-Fetch-Site.
        self.client.cookies.set(settings.session_cookie_name, alice_token)
        try:
            bad_origin = self.client.post(
                "/api/v1/conversations",
                headers={"Origin": "https://evil.example"},
                json={"title": "CSRF"},
            )
            bad_referer = self.client.post(
                "/api/v1/conversations",
                headers={"Referer": "https://evil.example/attack"},
                json={"title": "CSRF"},
            )
            bad_fetch_site = self.client.post(
                "/api/v1/conversations",
                headers={"Sec-Fetch-Site": "cross-site"},
                json={"title": "CSRF"},
            )
            self.assertEqual(bad_origin.status_code, 403)
            self.assertEqual(bad_referer.status_code, 403)
            self.assertEqual(bad_fetch_site.status_code, 403)
        finally:
            self.client.cookies.clear()

        # 3. RSS parser rejects XML DTD/entity declarations before ElementTree parsing.
        evil_rss = '<?xml version="1.0"?><!DOCTYPE rss [<!ENTITY xxe "boom">]><rss><channel><item><title>&xxe;</title></item></channel></rss>'
        req = httpx.Request("GET", "https://mock.local")
        FakeStreamClient.get_responses = [httpx.Response(200, text=evil_rss, request=req)]
        with patch("app.routers.tools.get_http_client", return_value=FakeStreamClient()):
            news = self.client.get("/api/v1/news", headers=alice_h, params={"topic": "xxe-test", "country": "US"})
        self.assertEqual(news.status_code, 200)
        self.assertEqual(news.json()["status"], "error")

        # 4. Login runs password verification even when email does not exist (timing mitigation).
        with patch("app.routers.auth.verify_password", return_value=False) as mock_verify:
            missing = self.client.post("/api/v1/auth/login", json={"email": "nobody@example.com", "password": "Password123"})
        self.assertEqual(missing.status_code, 401)
        mock_verify.assert_called_once()

        # 5. change-password is rate-limited per user.
        strict_settings = replace(settings, rate_limit_auth_per_min=1)
        with patch("app.routers.auth.settings", strict_settings):
            pw1 = self.client.post(
                "/api/v1/auth/change-password",
                headers=alice_h,
                json={"current_password": "WrongPassword1", "new_password": "NewPassword456"},
            )
            pw2 = self.client.post(
                "/api/v1/auth/change-password",
                headers=alice_h,
                json={"current_password": "WrongPassword1", "new_password": "NewPassword456"},
            )
        self.assertEqual(pw1.status_code, 400)
        self.assertEqual(pw2.status_code, 429)


if __name__ == "__main__":
    unittest.main()
