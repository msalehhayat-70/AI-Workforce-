import uuid

from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.config import Settings, get_settings
from app.core.errors import AppError
from app.db.models import User
from app.db.session import get_db
from app.schemas.task import ColumnOut, FileCreate, FileUploaded
from app.services import file_service

router = APIRouter(prefix="/files", tags=["files"])


@router.post("", response_model=FileUploaded, status_code=201)
def upload_file(
    body: FileCreate,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> FileUploaded:
    """CSV ka text JSON mein (`{filename, content}`). Upload par hi parse hoti hai; kharab file 422 deti hai."""
    declared = request.headers.get("content-length")
    if declared and declared.isdigit() and int(declared) > settings.max_upload_bytes * 2:  # JSON escaping ki gunjaish
        raise AppError("FILE_TOO_LARGE", f"File {settings.max_upload_bytes // 1_000_000} MB se badi hai", 413)
    row, summary = file_service.upload(
        db, user.id, body.filename, body.content,
        upload_dir=settings.upload_dir, max_bytes=settings.max_upload_bytes, max_unattached=settings.max_unattached_files,
    )
    return FileUploaded(
        id=row.id, filename=row.filename, size_bytes=row.size_bytes,
        rows=summary["rows"], columns=[ColumnOut(**c) for c in summary["columns"]],
    )


@router.delete("/{file_id}", status_code=204)
def delete_file(
    file_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> Response:
    file_service.delete_unattached(db, user.id, file_id, upload_dir=settings.upload_dir)
    return Response(status_code=204)
