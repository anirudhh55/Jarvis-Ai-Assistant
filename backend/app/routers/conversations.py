from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..config import settings
from ..deps import get_current_user, get_db
from ..models import Conversation, Message, Project, User, as_utc, new_id, utcnow
from ..schemas import (
    ConversationCreate,
    ConversationDetailOut,
    ConversationSummaryOut,
    ConversationUpdate,
    MessageCreate,
    MessageOut,
)

router = APIRouter(prefix="/api/v1/conversations", tags=["conversations"])


def _message_out(message: Message) -> MessageOut:
    return MessageOut(
        id=message.id,
        conversation_id=message.conversation_id,
        role=message.role,
        content=message.content,
        message_type=message.message_type,
        image_data=message.image_data,
        sources=message.sources_json if isinstance(message.sources_json, list) else [],
        created_at=as_utc(message.created_at) or utcnow(),
    )


def _get_user_conversation(db: Session, user_id: str, conversation_id: str) -> Conversation:
    conv = db.scalar(
        select(Conversation).where(
            Conversation.id == conversation_id,
            Conversation.user_id == user_id,
        )
    )
    if conv is None:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    return conv


def _derive_title(text: str) -> str:
    cleaned = " ".join(text.strip().split())
    if not cleaned:
        return "Image analysis"
    if len(cleaned) <= 56:
        return cleaned
    return cleaned[:53].rstrip() + "..."


@router.get("", response_model=list[ConversationSummaryOut])
def list_conversations(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.execute(
        select(Conversation, func.count(Message.id))
        .outerjoin(Message, Message.conversation_id == Conversation.id)
        .where(Conversation.user_id == user.id)
        .group_by(Conversation.id)
        .order_by(Conversation.updated_at.desc())
        .limit(100)
    ).all()
    now = utcnow()
    return [
        ConversationSummaryOut(
            id=conv.id,
            title=conv.title,
            project_id=conv.project_id,
            created_at=as_utc(conv.created_at) or now,
            updated_at=as_utc(conv.updated_at) or now,
            message_count=int(count or 0),
        )
        for conv, count in rows
    ]


@router.post("", response_model=ConversationDetailOut, status_code=201)
def create_conversation(
    payload: ConversationCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if payload.project_id and not db.scalar(select(Project.id).where(Project.id == payload.project_id, Project.user_id == user.id)):
        raise HTTPException(status_code=404, detail="Project not found.")
    now = utcnow()
    conv = Conversation(user_id=user.id, title=payload.title, project_id=payload.project_id, created_at=now, updated_at=now)
    db.add(conv)
    db.commit()
    db.refresh(conv)
    return ConversationDetailOut(
        id=conv.id,
        title=conv.title,
        project_id=conv.project_id,
        created_at=as_utc(conv.created_at) or now,
        updated_at=as_utc(conv.updated_at) or now,
        message_count=0,
        messages=[],
    )


@router.get("/{conversation_id}", response_model=ConversationDetailOut)
def get_conversation(
    conversation_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    conv = _get_user_conversation(db, user.id, conversation_id)
    messages = db.scalars(
        select(Message)
        .where(Message.conversation_id == conv.id, Message.user_id == user.id)
        .order_by(Message.created_at.asc())
        .limit(500)
    ).all()
    now = utcnow()
    return ConversationDetailOut(
        id=conv.id,
        title=conv.title,
        project_id=conv.project_id,
        created_at=as_utc(conv.created_at) or now,
        updated_at=as_utc(conv.updated_at) or now,
        message_count=len(messages),
        messages=[_message_out(m) for m in messages],
    )


@router.patch("/{conversation_id}", response_model=ConversationSummaryOut)
def rename_conversation(
    conversation_id: str,
    payload: ConversationUpdate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    conv = _get_user_conversation(db, user.id, conversation_id)
    conv.title = payload.title
    conv.updated_at = utcnow()
    db.commit()
    db.refresh(conv)
    count = db.scalar(select(func.count(Message.id)).where(Message.conversation_id == conv.id)) or 0
    return ConversationSummaryOut(
        id=conv.id,
        title=conv.title,
        project_id=conv.project_id,
        created_at=as_utc(conv.created_at) or utcnow(),
        updated_at=as_utc(conv.updated_at) or utcnow(),
        message_count=int(count),
    )


@router.delete("/{conversation_id}", status_code=204)
def delete_conversation(
    conversation_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    conv = _get_user_conversation(db, user.id, conversation_id)
    db.delete(conv)
    db.commit()
    return Response(status_code=204)


@router.post("/{conversation_id}/messages", response_model=MessageOut, status_code=201)
def add_message(
    conversation_id: str,
    payload: MessageCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    conv = _get_user_conversation(db, user.id, conversation_id)
    image_data = payload.image_data
    if image_data is not None:
        if not image_data.startswith("data:image/"):
            raise HTTPException(status_code=400, detail="Only image data URLs are allowed.")
        if len(image_data.encode("utf-8")) > settings.max_image_data_url_bytes:
            raise HTTPException(status_code=413, detail="Image is too large to store.")

    safe_sources = []
    if payload.sources:
        for src in payload.sources[:8]:
            uri = str(src.get("uri", ""))
            if uri.startswith(("http://", "https://")):
                safe_sources.append({
                    "title": str(src.get("title", uri))[:160],
                    "uri": uri[:1000],
                    "snippet": str(src.get("snippet", ""))[:350],
                })

    msg_id = payload.id or new_id()
    existing = db.get(Message, msg_id)
    if existing is not None:
        if existing.user_id != user.id or existing.conversation_id != conv.id:
            raise HTTPException(status_code=409, detail="Message ID conflicts with an existing message.")
        existing.content = payload.content
        existing.sources_json = safe_sources
        existing.image_data = image_data if image_data is not None else existing.image_data
        conv.updated_at = utcnow()
        db.commit()
        db.refresh(existing)
        return _message_out(existing)

    now = utcnow()
    message = Message(
        id=msg_id,
        conversation_id=conv.id,
        user_id=user.id,
        role=payload.role,
        content=payload.content,
        message_type=payload.message_type,
        image_data=image_data,
        sources_json=safe_sources,
        created_at=now,
    )
    db.add(message)
    if conv.title == "New conversation" and payload.role == "user":
        conv.title = _derive_title(payload.content)
    conv.updated_at = now
    db.commit()
    db.refresh(message)
    return _message_out(message)
