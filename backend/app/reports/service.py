"""Task ka report: maalik ki jaanch, tayyar hone ki shart, phir build + render. Database sirf yahan se chhuti hai."""
import uuid
from datetime import timezone
from typing import Any

from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.reports.build import build_report
from app.reports.pdf import render_pdf
from app.reports.word import render_docx
from app.services import task_service

READY = ("completed", "needs_review", "waiting_approval")
TYPES = {"pdf": "application/pdf", "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document"}


def _iso(v: Any) -> str | None:
    return v.astimezone(timezone.utc).isoformat() if hasattr(v, "astimezone") else None


def generate(db: Session, user_id: uuid.UUID, task_id: uuid.UUID, fmt: str) -> tuple[bytes, str, str]:
    if fmt not in TYPES:
        raise AppError("REPORT_FORMAT_INVALID", "Choose pdf or docx.", 422)
    task = task_service.get_task(db, user_id, task_id)  # dusre ka task = 404
    if task.status not in READY:
        raise AppError("REPORT_NOT_READY", "A report is available once the task has finished.", 409)
    usage = task_service.get_usage(db, task.id)
    data = {
        "title": task.title, "request": task.request, "status": task.status, "created_at": _iso(task.created_at), "completed_at": _iso(task.completed_at),
        "result": task.result, "plan": task.plan, "usage": {"calls": usage.calls, "cost_usd": usage.cost_usd},
        "steps": [{"step_key": s.step_key, "agent": s.agent, "status": s.status, "output": s.output, "error": s.error} for s in task_service.get_steps(db, task.id)],
    }
    doc = build_report(data)
    body = render_pdf(doc) if fmt == "pdf" else render_docx(doc)
    stamp = (task.completed_at or task.created_at).strftime("%Y%m%d")
    return body, f"{doc.filename_stem}-{stamp}.{fmt}", TYPES[fmt]
