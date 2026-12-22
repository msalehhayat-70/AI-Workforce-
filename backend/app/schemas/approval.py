import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel


class ApprovalOut(BaseModel):
    id: uuid.UUID
    task_id: uuid.UUID
    task_title: str
    channel: Literal["email", "webhook"]
    to: str | None = None
    subject: str
    body: str  # bilkul wahi jo bheja jayega (sample ho to banner approval screen par alag dikhta hai)
    sample: bool = False
    status: Literal["pending", "approved", "rejected"]
    delivery_status: Literal["none", "queued", "sending", "sent", "failed"]
    delivery_error: str | None = None
    created_at: datetime
    decided_at: datetime | None = None


class ApprovalList(BaseModel):
    items: list[ApprovalOut]


class DeliveryOptions(BaseModel):
    email: bool
    webhook: bool
    email_default: str | None = None  # user ka apna email, form mein pehle se bhara


def approval_from_row(r: Any) -> ApprovalOut:
    p = r.payload if isinstance(r.payload, dict) else {}
    return ApprovalOut(
        id=r.id, task_id=r.task_id, task_title=r.task_title,
        channel="webhook" if r.action_type == "send_webhook" else "email",
        to=p.get("to") if isinstance(p.get("to"), str) else None,
        subject=str(p.get("subject", "")), body=str(p.get("body", "")), sample=p.get("sample") is True,
        status=r.status, delivery_status=r.delivery_status, delivery_error=r.delivery_error,
        created_at=r.created_at, decided_at=r.decided_at,
    )
