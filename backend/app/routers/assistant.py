import base64
import binascii
import json
import logging
import time

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
import httpx

from ..config import settings
from ..deps import get_current_user
from ..http_client import get_http_client
from ..models import User
from ..schemas import AudioTranscribeRequest, ChatProxyRequest
from ..security import rate_limiter

logger = logging.getLogger("jarvis.assistant")
router = APIRouter(prefix="/api/v1", tags=["assistant"])

ALLOWED_AUDIO_MIMES = {
    "audio/webm",
    "audio/mp4",
    "audio/ogg",
    "audio/wav",
    "audio/mpeg",
    "audio/mp3",
    "audio/aac",
    "audio/flac",
}


def _validate_messages(messages: list[dict]) -> None:
    if len(messages) > settings.max_messages_per_request:
        raise HTTPException(status_code=400, detail="Conversation context is too long for a single request.")
    total_text_length = 0
    image_count = 0
    for msg in messages:
        if not isinstance(msg, dict) or msg.get("role") not in {"system", "user", "assistant", "tool"}:
            raise HTTPException(status_code=400, detail="Invalid message format.")
        content = msg.get("content")
        if isinstance(content, str):
            total_text_length += len(content)
        elif content is not None and not isinstance(content, list):
            raise HTTPException(status_code=400, detail="Invalid message content.")
        if isinstance(content, list):
            for part in content:
                if not isinstance(part, dict) or part.get("type") not in {"text", "image_url"}:
                    raise HTTPException(status_code=400, detail="Invalid message part.")
                if part["type"] == "text":
                    if not isinstance(part.get("text"), str):
                        raise HTTPException(status_code=400, detail="Invalid message text.")
                    total_text_length += len(part["text"])
                if part.get("type") == "image_url":
                    image_count += 1
                    url = str((part.get("image_url") or {}).get("url") or "")
                    if not url.startswith("data:image/"):
                        raise HTTPException(status_code=400, detail="Only inline image uploads are supported.")
                    if len(url.encode("utf-8")) > settings.max_image_data_url_bytes:
                        raise HTTPException(status_code=413, detail="Attached image exceeds maximum allowed size.")
        if total_text_length > 60000 or image_count > 1:
            raise HTTPException(status_code=413, detail="Chat request exceeds the text or image limit.")


@router.post("/proxy/chat")
async def proxy_gemini_chat(payload: ChatProxyRequest, user: User = Depends(get_current_user)):
    """Authenticated streaming proxy to Gemini OpenAI-compatible Chat Completions API."""
    rate_limiter.check(f"chat:{user.id}", settings.rate_limit_chat_per_min)

    token = settings.effective_gemini_key
    if not token:
        raise HTTPException(status_code=503, detail="GEMINI_API_KEY is not configured on the server.")

    _validate_messages(payload.messages)
    allowed_tool_names = {"get_weather", "get_news", "search_web", "open_website", "execute_system_command", "schedule_task", "start_focus", "run_routine", "find_calendar_time", "draft_calendar_event"}
    if payload.tools is not None:
        if len(payload.tools) > len(allowed_tool_names) or len(json.dumps(payload.tools)) > 12000 or any(
            not isinstance(tool, dict)
            or tool.get("type") != "function"
            or not isinstance(tool.get("function"), dict)
            or tool["function"].get("name") not in allowed_tool_names
            for tool in payload.tools
        ):
            raise HTTPException(status_code=400, detail="Unsupported AI tool declaration.")
    if payload.tool_choice is not None and (not isinstance(payload.tool_choice, str) or payload.tool_choice not in {"auto", "none"}):
        raise HTTPException(status_code=400, detail="Unsupported AI tool choice.")

    model = payload.model.strip() if payload.model else settings.gemini_model
    if model not in settings.allowed_models:
        raise HTTPException(status_code=400, detail="Requested AI model is not enabled on this server.")

    max_tokens = min(payload.max_tokens or 1500, settings.max_output_tokens)
    body: dict = {
        "model": model,
        "messages": payload.messages,
        "max_tokens": max_tokens,
    }
    if payload.tools is not None:
        body["tools"] = payload.tools
    if payload.tool_choice is not None:
        body["tool_choice"] = payload.tool_choice
    if payload.prefer_fast and not payload.tools:
        if model.startswith("gemini-2.5-flash"):
            body["reasoning_effort"] = "none"
        elif model.startswith(("gemini-3", "gemini-4")):
            body["reasoning_effort"] = "low"
    if payload.stream:
        body["stream"] = True

    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {token}",
    }

    client = get_http_client()
    started = time.perf_counter()
    try:
        request = client.build_request(
            "POST",
            "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions",
            headers=headers,
            json=body,
        )
        response = await client.send(request, stream=payload.stream)
    except httpx.HTTPError as exc:
        logger.warning("Gemini connection failed for user=%s: %s", user.id, exc.__class__.__name__)
        raise HTTPException(status_code=502, detail=f"AI provider connection failed ({exc.__class__.__name__}).") from exc

    logger.info("Gemini upstream headers in %.0f ms (user=%s model=%s)", (time.perf_counter() - started) * 1000, user.id, model)

    if response.is_error:
        detail = "AI request failed."
        try:
            raw_body = response.content if not payload.stream else await response.aread()
            parsed = json.loads(raw_body.decode("utf-8", errors="replace"))
            if isinstance(parsed, list) and parsed:
                parsed = parsed[0]
            if isinstance(parsed, dict):
                detail = parsed.get("error", {}).get("message") or detail
        except (ValueError, AttributeError):
            pass
        finally:
            await response.aclose()
        raise HTTPException(status_code=response.status_code, detail=detail)

    if not payload.stream:
        try:
            return response.json()
        finally:
            await response.aclose()

    async def relay():
        try:
            async for chunk in response.aiter_bytes():
                yield chunk
        except httpx.HTTPError:
            logger.exception("Gemini stream interrupted for user=%s", user.id)
            yield b'event: error\ndata: {"message":"AI stream interrupted. Please try again."}\n\n'
        finally:
            await response.aclose()
            logger.info("Gemini stream completed in %.0f ms (user=%s)", (time.perf_counter() - started) * 1000, user.id)

    return StreamingResponse(
        relay(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache, no-transform",
            "X-Accel-Buffering": "no",
        },
    )


@router.post("/audio/transcribe")
async def transcribe_audio(payload: AudioTranscribeRequest, user: User = Depends(get_current_user)):
    """Cross-browser speech-to-text fallback using Gemini multimodal audio transcription."""
    rate_limiter.check(f"transcribe:{user.id}", settings.rate_limit_chat_per_min)

    token = settings.effective_gemini_key
    if not token:
        raise HTTPException(status_code=503, detail="Speech transcription is unavailable because GEMINI_API_KEY is not configured.")

    if len(payload.audio_base64.encode("utf-8")) > settings.max_audio_base64_bytes:
        raise HTTPException(status_code=413, detail="Audio clip is too large. Please keep recordings short.")

    base_mime = payload.mime_type.split(";")[0].strip().lower()
    if base_mime not in ALLOWED_AUDIO_MIMES:
        raise HTTPException(status_code=400, detail=f"Unsupported audio format: {base_mime}")

    try:
        decoded = base64.b64decode(payload.audio_base64, validate=True)
        if not decoded:
            raise HTTPException(status_code=400, detail="Audio clip is empty.")
    except (binascii.Error, ValueError):
        raise HTTPException(status_code=400, detail="Invalid base64 audio payload.")

    language = payload.language.strip() or "en-US"
    hint = "mixed Hindi and English; preserve code-switching, app names, and date or time phrases" if language == "hi-en" else language
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{settings.gemini_model}:generateContent"
    body = {
        "contents": [
            {
                "parts": [
                    {
                        "text": (
                            f"Transcribe the spoken audio accurately into plain text (language hint: {hint}). "
                            "Return ONLY the exact transcription with proper punctuation and capitalization. "
                            "If no clear speech is present, return an empty string."
                        )
                    },
                    {
                        "inlineData": {
                            "mimeType": base_mime,
                            "data": payload.audio_base64,
                        }
                    },
                ]
            }
        ],
        "generationConfig": {"temperature": 0.0, "maxOutputTokens": 512},
    }

    client = get_http_client()
    try:
        response = await client.post(
            url,
            headers={"Content-Type": "application/json", "x-goog-api-key": token},
            json=body,
            timeout=30.0,
        )
    except httpx.HTTPError as exc:
        logger.warning("Audio transcription failed for user=%s: %s", user.id, exc.__class__.__name__)
        raise HTTPException(status_code=502, detail="Transcription service connection failed.") from exc

    if response.is_error:
        detail = "Transcription failed."
        try:
            err = response.json()
            detail = err.get("error", {}).get("message") or detail
        except ValueError:
            pass
        raise HTTPException(status_code=response.status_code, detail=detail)

    data = response.json()
    parts = (((data.get("candidates") or [{}])[0].get("content") or {}).get("parts")) or []
    transcript = " ".join(part.get("text", "") for part in parts if isinstance(part, dict)).strip()
    return {"status": "success", "transcript": transcript}
