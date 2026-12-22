import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.config import Settings, get_settings
from app.core.errors import AppError
from app.db.models import Event, User
from app.db.session import get_db
from app.delivery import sql
from app.schemas.approval import ApprovalList, ApprovalOut, DeliveryOptions, approval_from_row

router = APIRouter(tags=["approvals"])


def _not_found() -> AppError:
    return AppError("APPROVAL_NOT_FOUND", "Approval not found", 404)


def _get(db: Session, user: User, approval_id: uuid.UUID) -> ApprovalOut:
    row = db.execute(text(sql.GET_APPROVAL), {"id": approval_id, "user_id": user.id}).first()
    if row is None:
        raise _not_found()  # dusre user ki approval bhi 404: wajood hi nahi batate
    return approval_from_row(row)


@router.get("/delivery/options", response_model=DeliveryOptions)
def delivery_options(user: User = Depends(get_current_user), settings: Settings = Depends(get_settings)) -> DeliveryOptions:
    return DeliveryOptions(email=settings.email_enabled, webhook=settings.webhook_enabled, email_default=user.email)


@router.get("/approvals", response_model=ApprovalList)
def list_approvals(
    status: Literal["pending", "decided", "all"] = "pending",
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ApprovalList:
    rows = db.execute(text(sql.LIST_APPROVALS), {"user_id": user.id, "status": status, "limit": limit}).all()
    return ApprovalList(items=[approval_from_row(r) for r in rows])


@router.get("/approvals/{approval_id}", response_model=ApprovalOut)
def get_approval(approval_id: uuid.UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> ApprovalOut:
    return _get(db, user, approval_id)


def _decide(db: Session, user: User, approval_id: uuid.UUID, decision: str) -> ApprovalOut:
    _get(db, user, approval_id)  # 404 agar meri nahi
    row = db.execute(text(sql.DECIDE), {"id": approval_id, "user_id": user.id, "decision": decision}).first()
    if row is None:
        db.rollback()
        raise AppError("APPROVAL_ALREADY_DECIDED", "This approval was already decided.", 409)
    msg = "You approved the result. It is being sent." if decision == "approved" else "You chose not to send the result. Nothing was sent."
    db.add(Event(task_id=row.task_id, type="approval_" + decision, message=msg))
    db.commit()
    return _get(db, user, approval_id)


@router.post("/approvals/{approval_id}/approve", response_model=ApprovalOut)
def approve(approval_id: uuid.UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> ApprovalOut:
    return _decide(db, user, approval_id, "approved")


@router.post("/approvals/{approval_id}/reject", response_model=ApprovalOut)
def reject(approval_id: uuid.UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> ApprovalOut:
    return _decide(db, user, approval_id, "rejected")


@router.post("/approvals/{approval_id}/resend", response_model=ApprovalOut)
def resend(approval_id: uuid.UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> ApprovalOut:
    _get(db, user, approval_id)
    row = db.execute(text(sql.RESEND), {"id": approval_id, "user_id": user.id}).first()
    if row is None:
        db.rollback()
        raise AppError("APPROVAL_NOT_RESENDABLE", "Only a failed delivery can be sent again.", 409)
    db.add(Event(task_id=row.task_id, type="delivery_resend", message="You asked to send the result again."))
    db.commit()
    return _get(db, user, approval_id)
