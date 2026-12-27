from dataclasses import dataclass, field
from pathlib import Path
import json
import os
import re

from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BACKEND_DIR / ".env")
load_dotenv()


def _parse_bool(value: str | None, default: bool) -> bool:
    if value is None or value.strip() == "":
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _parse_int(value: str | None, default: int, minimum: int = 1) -> int:
    if value is None or value.strip() == "":
        return default
    try:
        parsed = int(value.strip())
    except ValueError:
        return default
    return max(minimum, parsed)


def _normalize_database_url(raw_url: str | None) -> str:
    url = (raw_url or "").strip()
    if os.getenv("VERCEL") == "1" and not url.startswith(("postgres://", "postgresql://", "postgresql+psycopg://")):
        raise RuntimeError("The Vercel backend requires a PostgreSQL DATABASE_URL.")
    if not url:
        db_path = (BACKEND_DIR / "data" / "jarvis.db").resolve()
        db_path.parent.mkdir(parents=True, exist_ok=True)
        return f"sqlite:///{db_path.as_posix()}"
    if url.startswith("postgres://"):
        return "postgresql+psycopg://" + url[len("postgres://"):]
    if url.startswith("postgresql://"):
        return "postgresql+psycopg://" + url[len("postgresql://"):]
    if url.startswith("sqlite:///"):
        sqlite_target = url[len("sqlite:///"):]
        if sqlite_target and sqlite_target != ":memory:" and not sqlite_target.startswith("/"):
            resolved = (BACKEND_DIR / sqlite_target).resolve()
            resolved.parent.mkdir(parents=True, exist_ok=True)
            return f"sqlite:///{resolved.as_posix()}"
    return url


def _default_allowed_origins(env: str) -> list[str]:
    configured = [
        origin.strip().rstrip("/")
        for origin in os.getenv("CORS_ORIGINS", "").split(",")
        if origin.strip()
    ]
    if env == "production":
        return list(dict.fromkeys(configured))
    dev_defaults = [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:4173",
        "http://127.0.0.1:4173",
    ]
    return list(dict.fromkeys([*dev_defaults, *configured]))


def _default_allowed_models() -> list[str]:
    default_model = os.getenv("GEMINI_MODEL", "gemini-2.5-flash").strip() or "gemini-2.5-flash"
    raw = os.getenv("ALLOWED_MODELS", "gemini-2.5-flash,gemini-2.5-flash-lite,gemini-2.0-flash")
    models = [m.strip() for m in raw.split(",") if m.strip()]
    if default_model not in models:
        models.insert(0, default_model)
    return list(dict.fromkeys(models))


def _local_app_allowlist() -> dict[str, str]:
    raw = os.getenv("LOCAL_APP_ALLOWLIST_JSON", "").strip()
    if not raw:
        return {}
    try:
        configured = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ValueError("LOCAL_APP_ALLOWLIST_JSON must be a JSON object.") from exc
    if not isinstance(configured, dict) or len(configured) > 30:
        raise ValueError("LOCAL_APP_ALLOWLIST_JSON must contain at most 30 app names.")
    allowed: dict[str, str] = {}
    for name, executable in configured.items():
        if not isinstance(name, str) or not isinstance(executable, str):
            raise ValueError("Local app names and paths must be strings.")
        normalized = name.strip().lower()
        if not re.fullmatch(r"[a-z0-9][a-z0-9 _-]{0,63}", normalized):
            raise ValueError("Local app names may only contain letters, numbers, spaces, hyphens, and underscores.")
        path = Path(executable.strip())
        if not path.is_absolute() or path.suffix.lower() != ".exe":
            raise ValueError("Local app paths must be absolute .exe file paths.")
        allowed[normalized] = str(path)
    return allowed


@dataclass(frozen=True)
class Settings:
    env: str = field(default_factory=lambda: os.getenv("ENV", "development").strip().lower())
    database_url: str = field(default_factory=lambda: _normalize_database_url(os.getenv("DATABASE_URL")))
    gemini_api_key: str = field(default_factory=lambda: os.getenv("GEMINI_API_KEY", "").strip())
    gemini_model: str = field(default_factory=lambda: os.getenv("GEMINI_MODEL", "gemini-2.5-flash").strip() or "gemini-2.5-flash")
    allowed_models: list[str] = field(default_factory=_default_allowed_models)
    newsapi_api_key: str = field(default_factory=lambda: os.getenv("NEWSAPI_API_KEY", "").strip())
    newsdata_api_key: str = field(default_factory=lambda: os.getenv("NEWSDATA_API_KEY", "").strip())
    cors_origins: list[str] = field(default_factory=lambda: _default_allowed_origins(os.getenv("ENV", "development").strip().lower()))
    session_cookie_name: str = field(default_factory=lambda: os.getenv("SESSION_COOKIE_NAME", "jarvis_session").strip() or "jarvis_session")
    session_ttl_hours: int = field(default_factory=lambda: _parse_int(os.getenv("SESSION_TTL_HOURS"), 168))
    cookie_secure: bool = field(
        default_factory=lambda: _parse_bool(
            os.getenv("COOKIE_SECURE"),
            os.getenv("ENV", "development").strip().lower() == "production",
        )
    )
    cookie_samesite: str = field(default_factory=lambda: (os.getenv("COOKIE_SAMESITE", "lax").strip().lower() or "lax"))
    trust_proxy_headers: bool = field(default_factory=lambda: _parse_bool(os.getenv("TRUST_PROXY_HEADERS"), False))
    allow_registration: bool = field(default_factory=lambda: _parse_bool(os.getenv("ALLOW_REGISTRATION"), True))
    enable_local_system_commands: bool = field(default_factory=lambda: _parse_bool(os.getenv("ENABLE_LOCAL_SYSTEM_COMMANDS"), False))
    local_app_allowlist: dict[str, str] = field(default_factory=_local_app_allowlist)
    focus_app: str = field(default_factory=lambda: os.getenv("FOCUS_APP", "Visual Studio Code").strip())
    focus_dashboard_url: str = field(default_factory=lambda: os.getenv("FOCUS_DASHBOARD_URL", "").strip())
    live_model: str = field(default_factory=lambda: os.getenv("GEMINI_LIVE_MODEL", "gemini-live-1").strip())
    push_private_key: str = field(default_factory=lambda: os.getenv("WEB_PUSH_PRIVATE_KEY", "").strip())
    push_public_key: str = field(default_factory=lambda: os.getenv("WEB_PUSH_PUBLIC_KEY", "").strip())
    push_subject: str = field(default_factory=lambda: os.getenv("WEB_PUSH_SUBJECT", "").strip())
    calendar_client_id: str = field(default_factory=lambda: os.getenv("GOOGLE_CALENDAR_CLIENT_ID", "").strip())
    calendar_client_secret: str = field(default_factory=lambda: os.getenv("GOOGLE_CALENDAR_CLIENT_SECRET", "").strip())
    calendar_redirect_uri: str = field(default_factory=lambda: os.getenv("GOOGLE_CALENDAR_REDIRECT_URI", "").strip())
    calendar_encryption_key: str = field(default_factory=lambda: os.getenv("CALENDAR_ENCRYPTION_KEY", "").strip())
    rate_limit_auth_per_min: int = field(default_factory=lambda: _parse_int(os.getenv("RATE_LIMIT_AUTH_PER_MIN"), 20))
    rate_limit_chat_per_min: int = field(default_factory=lambda: _parse_int(os.getenv("RATE_LIMIT_CHAT_PER_MIN"), 30))
    rate_limit_tools_per_min: int = field(default_factory=lambda: _parse_int(os.getenv("RATE_LIMIT_TOOLS_PER_MIN"), 60))
    max_output_tokens: int = field(default_factory=lambda: _parse_int(os.getenv("MAX_OUTPUT_TOKENS"), 2048))
    max_messages_per_request: int = field(default_factory=lambda: _parse_int(os.getenv("MAX_MESSAGES_PER_REQUEST"), 40))
    max_image_data_url_bytes: int = field(default_factory=lambda: _parse_int(os.getenv("MAX_IMAGE_DATA_URL_BYTES"), 3 * 1024 * 1024))
    max_audio_base64_bytes: int = field(default_factory=lambda: _parse_int(os.getenv("MAX_AUDIO_BASE64_BYTES"), 6 * 1024 * 1024))
    frontend_dist_dir: Path = field(
        default_factory=lambda: Path(os.getenv("FRONTEND_DIST_DIR", str(BACKEND_DIR.parent / "frontend" / "dist"))).resolve()
    )

    @property
    def is_production(self) -> bool:
        return self.env == "production"

    @property
    def is_vercel(self) -> bool:
        return os.getenv("VERCEL") == "1"

    @property
    def push_configured(self) -> bool:
        return bool(self.push_private_key and self.push_public_key and self.push_subject.startswith("mailto:"))

    @property
    def calendar_configured(self) -> bool:
        return bool(self.calendar_client_id and self.calendar_client_secret and self.calendar_redirect_uri and self.calendar_encryption_key)

    @property
    def effective_gemini_key(self) -> str:
        live = os.getenv("GEMINI_API_KEY", "").strip()
        key = live if live else self.gemini_api_key
        if not key or key == "your_gemini_api_key_here":
            return ""
        return key

    @property
    def effective_newsapi_key(self) -> str:
        key = os.getenv("NEWSAPI_API_KEY", self.newsapi_api_key).strip()
        return "" if not key or "your_newsapi_key" in key else key

    @property
    def effective_newsdata_key(self) -> str:
        key = os.getenv("NEWSDATA_API_KEY", self.newsdata_api_key).strip()
        return "" if not key or "your_newsdata_key" in key else key


settings = Settings()
