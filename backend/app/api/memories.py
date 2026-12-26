import uuid
from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.errors import AppError
from app.db.models import User
from app.db.session import get_db
from app.memory import sql
from app.memory.rules import KINDS, MAX_CONTENT, MAX_PER_USER, MemoryRuleError, check_kind, clean_content

router = APIRouter(tags=["memory"])


class MemoryIn(BaseModel):
    kind: str = "note"
    content: str


class MemoryOut(BaseModel):
    id: uuid.UUID
    kind: str
    content: str
    source_task_id: uuid.UUID | None = None
    created_at: datetime


class MemoryList(BaseModel):
    items: list[MemoryOut]
    limit: int = MAX_PER_USER
    max_content: int = MAX_CONTENT
    kinds: list[str] = list(KINDS)


def _out(r: Any) -> MemoryOut:
    return MemoryOut(id=r.id, kind=r.kind, content=r.content, source_task_id=r.source_task_id, created_at=r.created_at)


@router.get("/memories", response_model=MemoryList)
def list_memories(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> MemoryList:
    rows = db.execute(text(sql.LIST), {"user_id": user.id, "limit": MAX_PER_USER}).all()
    return MemoryList(items=[_out(r) for r in rows])


@router.post("/memories", response_model=MemoryOut, status_code=201)
def add_memory(body: MemoryIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> MemoryOut:
    try:
        kind, content = check_kind(body.kind), clean_content(body.content)
    except MemoryRuleError as e:
        raise AppError(e.code, str(e), 422) from e
    db.execute(text(sql.LOCK_USER), {"user_id": str(user.id)})
    row = db.execute(text(sql.INSERT_CAPPED), {"user_id": user.id, "kind": kind, "content": content, "cap": MAX_PER_USER}).first()
    if row is None:
        db.rollback()
        raise AppError("MEMORY_LIMIT", f"You can keep up to {MAX_PER_USER} notes. Delete one first.", 409)
    db.commit()
    return _out(row)


@router.delete("/memories/{memory_id}", status_code=204)
def delete_memory(memory_id: uuid.UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> None:
    row = db.execute(text(sql.DELETE_ONE), {"id": memory_id, "user_id": user.id}).first()
    if row is None:
        db.rollback()
        raise AppError("MEMORY_NOT_FOUND", "Note not found", 404)  # dusre user ka note bhi 404
    db.commit()
