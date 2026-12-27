from datetime import datetime
import re
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _normalize_email(value: str) -> str:
    cleaned = value.strip().lower()
    if len(cleaned) > 254 or not EMAIL_RE.match(cleaned):
        raise ValueError("Please enter a valid email address.")
    return cleaned


class RegisterRequest(BaseModel):
    email: str
    display_name: str = Field(min_length=1, max_length=80)
    password: str = Field(min_length=8, max_length=128)

    @field_validator("email")
    @classmethod
    def validate_email(cls, v: str) -> str:
        return _normalize_email(v)

    @field_validator("display_name")
    @classmethod
    def validate_name(cls, v: str) -> str:
        cleaned = " ".join(v.strip().split())
        if not cleaned:
            raise ValueError("Display name is required.")
        return cleaned

    @field_validator("password")
    @classmethod
    def validate_password(cls, v: str) -> str:
        if not any(ch.isalpha() for ch in v) or not any(ch.isdigit() for ch in v):
            raise ValueError("Password must be at least 8 characters and include a letter and a number.")
        return v


class LoginRequest(BaseModel):
    email: str
    password: str = Field(min_length=1, max_length=128)

    @field_validator("email")
    @classmethod
    def validate_email(cls, v: str) -> str:
        return _normalize_email(v)


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=8, max_length=128)

    @field_validator("new_password")
    @classmethod
    def validate_new_password(cls, v: str) -> str:
        if not any(ch.isalpha() for ch in v) or not any(ch.isdigit() for ch in v):
            raise ValueError("New password must be at least 8 characters and include a letter and a number.")
        return v


class DeleteAccountRequest(BaseModel):
    password: str = Field(min_length=1, max_length=128)


class UpdateProfileRequest(BaseModel):
    display_name: str = Field(min_length=1, max_length=80)

    @field_validator("display_name")
    @classmethod
    def validate_name(cls, v: str) -> str:
        cleaned = " ".join(v.strip().split())
        if not cleaned:
            raise ValueError("Display name is required.")
        return cleaned


class UserOut(BaseModel):
    id: str
    email: str
    display_name: str
    role: str
    created_at: datetime


class AuthResponse(BaseModel):
    user: UserOut
    access_token: str
    token_type: str = "bearer"
    expires_at: datetime


class SessionOut(BaseModel):
    id: str
    user_agent: str
    created_at: datetime
    last_seen_at: datetime
    expires_at: datetime
    is_current: bool


class PreferencesPayload(BaseModel):
    voice_enabled: bool = True
    voice_name: str = Field(default="", max_length=200)
    voice_lang: str = Field(default="en-US", max_length=20)
    voice_rate: float = Field(default=1.0, ge=0.5, le=2.0)
    voice_pitch: float = Field(default=0.95, ge=0.5, le=2.0)
    auto_send_voice: bool = False
    hinglish: bool = False
    system_persona: str = Field(default="", max_length=400)


class PreferencesOut(PreferencesPayload):
    updated_at: datetime


class ConversationCreate(BaseModel):
    title: str = Field(default="New conversation", min_length=1, max_length=120)
    project_id: str | None = Field(default=None, max_length=36)

    @field_validator("title")
    @classmethod
    def clean_title(cls, v: str) -> str:
        return " ".join(v.strip().split()) or "New conversation"


class ConversationUpdate(BaseModel):
    title: str = Field(min_length=1, max_length=120)

    @field_validator("title")
    @classmethod
    def clean_title(cls, v: str) -> str:
        cleaned = " ".join(v.strip().split())
        if not cleaned:
            raise ValueError("Title cannot be empty.")
        return cleaned


class MessageCreate(BaseModel):
    id: str | None = Field(default=None, max_length=36)
    role: Literal["user", "assistant"]
    content: str = Field(default="", max_length=30000)
    message_type: Literal["text", "multimodal"] = "text"
    image_data: str | None = None
    sources: list[dict[str, Any]] | None = None


class MessageOut(BaseModel):
    id: str
    conversation_id: str
    role: str
    content: str
    message_type: str
    image_data: str | None = None
    sources: list[dict[str, Any]] = Field(default_factory=list)
    created_at: datetime


class ConversationSummaryOut(BaseModel):
    id: str
    title: str
    created_at: datetime
    updated_at: datetime
    message_count: int = 0
    project_id: str | None = None


class ConversationDetailOut(ConversationSummaryOut):
    messages: list[MessageOut] = Field(default_factory=list)


class MemoryCreate(BaseModel):
    fact: str = Field(min_length=1, max_length=500)
    category: str = Field(default="Saved by user", min_length=1, max_length=60)

    @field_validator("fact", "category")
    @classmethod
    def strip_text(cls, v: str) -> str:
        cleaned = " ".join(v.strip().split())
        if not cleaned:
            raise ValueError("Value cannot be empty.")
        return cleaned


class MemoryOut(BaseModel):
    id: str
    fact: str
    category: str
    created_at: datetime
    updated_at: datetime


class CommandRequest(BaseModel):
    action: str = Field(min_length=1, max_length=64)


class WebsiteRequest(BaseModel):
    url: str = Field(min_length=8, max_length=2048)


class ChatProxyRequest(BaseModel):
    model: str | None = Field(default=None, max_length=100)
    messages: list[dict[str, Any]] = Field(min_length=1)
    stream: bool = False
    max_tokens: int | None = Field(default=None, ge=1, le=4096)
    tools: list[dict[str, Any]] | None = None
    tool_choice: str | dict[str, Any] | None = None
    prefer_fast: bool = False


class AudioTranscribeRequest(BaseModel):
    audio_base64: str = Field(min_length=1)
    mime_type: str = Field(default="audio/webm", max_length=80)
    language: str = Field(default="en-US", max_length=20)
