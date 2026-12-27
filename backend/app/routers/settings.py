import sys

from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy.orm import Session

from ..config import settings
from ..database import check_db_health
from ..deps import get_db
from ..models import AppSetting
from ..security import is_loopback_host

router = APIRouter(prefix="/api/v1", tags=["settings"])


@router.get("/health")
def api_health(response: Response):
    db_ok = check_db_health()
    if not db_ok:
        response.status_code = 503
    return {
        "status": "online" if db_ok else "degraded",
        "system": "JARVIS Multi-User AI Core",
        "modules": {
            "database": "operational" if db_ok else "unavailable",
            "gemini_proxy": "ready" if settings.effective_gemini_key else "missing_key",
            "audio_transcription": "ready" if settings.effective_gemini_key else "missing_key",
            "local_system_controls": "enabled" if (settings.enable_local_system_commands and not settings.is_production and sys.platform == "win32") else "disabled",
        },
    }


@router.get("/settings")
def public_settings(request: Request, db: Session = Depends(get_db)):
    voice_langs_row = db.get(AppSetting, "voice_languages")
    voice_languages = (
        voice_langs_row.value_json.get("value", [])
        if voice_langs_row and isinstance(voice_langs_row.value_json, dict)
        else []
    )
    local_commands_available = bool(
        settings.enable_local_system_commands
        and not settings.is_production
        and not settings.trust_proxy_headers
        and sys.platform == "win32"
        and is_loopback_host(request.client.host if request.client else None)
        and is_loopback_host(request.url.hostname)
    )
    return {
        "assistant_name": "JARVIS",
        "allow_registration": settings.allow_registration,
        "ai_configured": bool(settings.effective_gemini_key),
        "default_model": settings.gemini_model,
        "audio_transcription_available": bool(settings.effective_gemini_key),
        "live_voice_available": bool(settings.effective_gemini_key and settings.live_model),
        "push_public_key": settings.push_public_key if settings.push_configured else "",
        "focus_app": settings.focus_app if local_commands_available else "",
        "focus_has_dashboard": bool(local_commands_available and settings.focus_dashboard_url),
        "local_system_commands_enabled": local_commands_available,
        "local_app_actions": sorted(settings.local_app_allowlist) if local_commands_available else [],
        "max_image_bytes": settings.max_image_data_url_bytes,
        "voice_languages": voice_languages,
    }
