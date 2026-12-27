from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..deps import get_current_user, get_db
from ..models import Memory, User, as_utc, utcnow
from ..schemas import MemoryCreate, MemoryOut

router = APIRouter(prefix="/api/v1/memories", tags=["memories"])


def _memory_out(mem: Memory) -> MemoryOut:
    now = utcnow()
    return MemoryOut(
        id=mem.id,
        fact=mem.fact,
        category=mem.category,
        created_at=as_utc(mem.created_at) or now,
        updated_at=as_utc(mem.updated_at) or now,
    )


@router.get("", response_model=list[MemoryOut])
def list_memories(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    memories = db.scalars(
        select(Memory).where(Memory.user_id == user.id).order_by(Memory.created_at.desc()).limit(200)
    ).all()
    return [_memory_out(m) for m in memories]


@router.post("", response_model=MemoryOut, status_code=201)
def create_memory(payload: MemoryCreate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    now = utcnow()
    existing_count = len(db.scalars(select(Memory.id).where(Memory.user_id == user.id).limit(201)).all())
    if existing_count >= 200:
        raise HTTPException(status_code=400, detail="Memory limit reached (200). Delete an older memory first.")
    memory = Memory(
        user_id=user.id,
        fact=payload.fact,
        category=payload.category,
        created_at=now,
        updated_at=now,
    )
    db.add(memory)
    db.commit()
    db.refresh(memory)
    return _memory_out(memory)


@router.delete("/{memory_id}", status_code=204)
def delete_memory(memory_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    memory = db.scalar(select(Memory).where(Memory.id == memory_id, Memory.user_id == user.id))
    if memory is None:
        raise HTTPException(status_code=404, detail="Memory not found.")
    db.delete(memory)
    db.commit()
    return Response(status_code=204)
