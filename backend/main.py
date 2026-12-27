import asyncio
from contextlib import asynccontextmanager
import logging
import os
from secrets import compare_digest

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse

from app import database
from app.config import settings
from app.database import check_db_health, init_db
from app.http_client import close_http_client, init_http_client
from app.routers import assistant, auth, automation, calendar, conversations, memories, preferences, projects, routines, settings as settings_router, tools
from app.scheduler import push_loop, run_due_tasks, scheduler_loop, send_due_push

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
)
logger = logging.getLogger("jarvis")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    if not settings.is_vercel:
        init_db()
    await init_http_client()
    stop = asyncio.Event()
    workers = [] if settings.is_vercel else [asyncio.create_task(scheduler_loop(stop)), asyncio.create_task(push_loop(stop))]
    logger.info("JARVIS backend started (env=%s, origins=%d)", settings.env, len(settings.cors_origins))
    try:
        yield
    finally:
        stop.set()
        await asyncio.gather(*workers)
        await close_http_client()
        database.engine.dispose()
        logger.info("JARVIS backend stopped")


app = FastAPI(
    title="JARVIS AI Assistant API",
    description="Multi-user backend API for JARVIS AI personal assistant",
    version="2.0.0",
    lifespan=lifespan,
    docs_url="/docs" if not settings.is_production else None,
    redoc_url=None,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "Accept"],
)


@app.middleware("http")
async def security_headers_middleware(request: Request, call_next):
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    response.headers.setdefault("Permissions-Policy", "microphone=(self), display-capture=(), camera=(), geolocation=()")
    if settings.is_production:
        response.headers.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
    return response


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception):
    logger.exception("Unhandled error on %s %s", request.method, request.url.path)
    return JSONResponse(status_code=500, content={"detail": "Internal server error."})


app.include_router(settings_router.router)
app.include_router(auth.router)
app.include_router(preferences.router)
app.include_router(conversations.router)
app.include_router(memories.router)
app.include_router(assistant.router)
app.include_router(tools.router)
app.include_router(automation.router)
app.include_router(calendar.router)
app.include_router(projects.router)
app.include_router(routines.router)


@app.post("/api/internal/scheduled-tasks", include_in_schema=False)
async def scheduled_tasks(request: Request):
    if not settings.is_vercel:
        raise HTTPException(status_code=404, detail="Not found.")
    secret = os.getenv("CRON_SECRET", "")
    authorization = request.headers.get("authorization", "")
    if not secret or not compare_digest(authorization.encode(), f"Bearer {secret}".encode()):
        raise HTTPException(status_code=401, detail="Invalid scheduler credentials.")
    await run_due_tasks()
    await asyncio.to_thread(send_due_push)
    return {"status": "ok"}


def _serve_spa_file(requested_path: str) -> FileResponse | None:
    dist_dir = settings.frontend_dist_dir
    if not dist_dir.is_dir():
        return None
    index_file = dist_dir / "index.html"
    if not index_file.is_file():
        return None
    if requested_path:
        candidate = (dist_dir / requested_path).resolve()
        try:
            candidate.relative_to(dist_dir)
        except ValueError:
            return None
        if candidate.is_file():
            return FileResponse(candidate)
    return FileResponse(index_file)


@app.get("/")
async def root():
    spa = _serve_spa_file("")
    if spa is not None:
        return spa
    db_ok = check_db_health()
    return {
        "status": "online" if db_ok else "degraded",
        "system": "JARVIS Multi-User AI Core",
        "modules": {
            "database": "operational" if db_ok else "unavailable",
            "gemini_proxy": "ready" if settings.effective_gemini_key else "missing_key",
            "audio_transcription": "ready" if settings.effective_gemini_key else "missing_key",
            "local_system_controls": "enabled" if settings.enable_local_system_commands else "disabled",
        },
    }


@app.get("/{full_path:path}")
async def spa_fallback(full_path: str):
    if full_path.startswith("api/"):
        raise HTTPException(status_code=404, detail="API endpoint not found.")
    spa = _serve_spa_file(full_path)
    if spa is not None:
        return spa
    raise HTTPException(status_code=404, detail="Not found.")
