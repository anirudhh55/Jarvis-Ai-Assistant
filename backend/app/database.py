from sqlalchemy import create_engine, event, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from .config import settings


class Base(DeclarativeBase):
    pass


def _create_engine(database_url: str) -> Engine:
    is_sqlite = database_url.startswith("sqlite")
    kwargs: dict = {"pool_pre_ping": True}
    if is_sqlite:
        kwargs["connect_args"] = {"check_same_thread": False}
    else:
        kwargs["pool_size"] = 2 if settings.is_vercel else 10
        kwargs["max_overflow"] = 3 if settings.is_vercel else 20
        kwargs["pool_recycle"] = 1800

    engine = create_engine(database_url, **kwargs)

    if is_sqlite:
        @event.listens_for(engine, "connect")
        def _set_sqlite_pragmas(dbapi_connection, _connection_record):
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.execute("PRAGMA journal_mode=WAL")
            cursor.execute("PRAGMA synchronous=NORMAL")
            cursor.execute("PRAGMA busy_timeout=5000")
            cursor.close()

    return engine


engine = _create_engine(settings.database_url)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


def configure_database(database_url: str) -> None:
    """Reconfigure engine and SessionLocal (used by isolated test runs)."""
    global engine, SessionLocal
    engine.dispose()
    engine = _create_engine(database_url)
    SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


def init_db() -> None:
    from . import models  # noqa: F401
    Base.metadata.create_all(bind=engine)
    with SessionLocal.begin() as db:
        seed_default_settings(db)


def seed_default_settings(db: Session) -> None:
    from .models import AppSetting

    default_settings = {
        "assistant_name": {"value": "JARVIS"},
        "default_model": {"value": settings.gemini_model},
        "voice_languages": {
            "value": [
                {"code": "en-US", "label": "English (US)"},
                {"code": "en-GB", "label": "English (UK)"},
                {"code": "en-IN", "label": "English (India)"},
                {"code": "hi-IN", "label": "Hindi (India)"},
                {"code": "es-ES", "label": "Spanish"},
                {"code": "fr-FR", "label": "French"},
                {"code": "de-DE", "label": "German"},
                {"code": "ja-JP", "label": "Japanese"},
            ]
        },
    }
    for key, value in default_settings.items():
        if db.get(AppSetting, key) is None:
            db.add(AppSetting(key=key, value_json=value))


def check_db_health() -> bool:
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return True
    except Exception:
        return False
