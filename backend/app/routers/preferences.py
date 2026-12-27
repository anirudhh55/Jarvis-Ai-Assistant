from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..deps import get_current_user, get_db
from ..models import User, UserPreference, as_utc, utcnow
from ..schemas import PreferencesOut, PreferencesPayload

router = APIRouter(prefix="/api/v1/preferences", tags=["preferences"])


def _prefs_out(prefs: UserPreference) -> PreferencesOut:
    return PreferencesOut(
        voice_enabled=prefs.voice_enabled,
        voice_name=prefs.voice_name,
        voice_lang=prefs.voice_lang,
        voice_rate=prefs.voice_rate,
        voice_pitch=prefs.voice_pitch,
        auto_send_voice=prefs.auto_send_voice,
        hinglish=prefs.hinglish,
        system_persona=prefs.system_persona,
        updated_at=as_utc(prefs.updated_at) or utcnow(),
    )


def _get_or_create_prefs(db: Session, user_id: str) -> UserPreference:
    prefs = db.get(UserPreference, user_id)
    if prefs is None:
        prefs = UserPreference(user_id=user_id)
        db.add(prefs)
        db.commit()
        db.refresh(prefs)
    return prefs


@router.get("", response_model=PreferencesOut)
def get_preferences(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return _prefs_out(_get_or_create_prefs(db, user.id))


@router.put("", response_model=PreferencesOut)
def update_preferences(
    payload: PreferencesPayload,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    prefs = _get_or_create_prefs(db, user.id)
    prefs.voice_enabled = payload.voice_enabled
    prefs.voice_name = payload.voice_name.strip()
    prefs.voice_lang = payload.voice_lang.strip() or "en-US"
    prefs.voice_rate = payload.voice_rate
    prefs.voice_pitch = payload.voice_pitch
    prefs.auto_send_voice = payload.auto_send_voice
    if "hinglish" in payload.model_fields_set:
        prefs.hinglish = payload.hinglish
    prefs.system_persona = payload.system_persona.strip()
    prefs.updated_at = utcnow()
    db.commit()
    db.refresh(prefs)
    return _prefs_out(prefs)
