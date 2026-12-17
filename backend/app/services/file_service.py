"""CSV upload ka business logic. File user ki apni hoti hai: doosre ki file kabhi nazar nahi aati (404).

Disk par naam hamesha server ka banaya `{uuid}.csv` hota hai. User ka diya naam sirf dikhane ke liye hai (saaf kar ke),
isliye path traversal ka rasta hi nahi. Upload par hi file ko parse + profile kar ke dekha jata hai: kharab file task banne se pehle
saaf wajah ke saath wapas ho jati hai."""
import uuid
from pathlib import Path

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.data.errors import DataError
from app.data.profile import profile_table
from app.data import disk, sql
from app.data.table import decode, parse_csv
from app.db.models import File

def clean_filename(name: str) -> str:
    try:
        return disk.clean_filename(name)
    except disk.BadFileName as exc:
        raise AppError("FILE_TYPE_NOT_ALLOWED", exc.user_message, 415) from exc


def _not_found() -> AppError:
    return AppError("FILE_NOT_FOUND", "File nahi mili", 404)


def upload(db: Session, user_id: uuid.UUID, filename: str, content: str, *, upload_dir: str, max_bytes: int, max_unattached: int) -> tuple[File, dict]:
    name = clean_filename(filename)
    raw = content.encode("utf-8")
    if len(raw) > max_bytes:
        raise AppError("FILE_TOO_LARGE", f"File {max_bytes // 1_000_000} MB se badi hai", 413)
    try:
        table = parse_csv(decode(raw))
        profile = profile_table(table)
    except DataError as exc:
        raise AppError("FILE_INVALID", exc.user_message, 422) from exc
    pending = db.scalar(select(func.count()).select_from(File).where(File.user_id == user_id, File.task_id.is_(None))) or 0
    if pending >= max_unattached:
        raise AppError("TOO_MANY_FILES", f"Aap ki {max_unattached} files kisi task se juri nahi. Pehle koi hata dein ya task banayein", 429)
    file_id = uuid.uuid4()
    rel = f"{file_id}.csv"
    root = Path(upload_dir)
    root.mkdir(parents=True, exist_ok=True)
    with open(root / rel, "xb") as fh:  # "x": kabhi kisi maujooda file par nahi likhta
        fh.write(raw)
    row = File(id=file_id, user_id=user_id, filename=name, mime="text/csv", size_bytes=len(raw), path=rel)
    db.add(row)
    try:
        db.commit()
    except Exception:
        db.rollback()
        (root / rel).unlink(missing_ok=True)  # DB fail ho to disk par yateem file na bache
        raise
    db.refresh(row)
    summary = {"rows": len(table.rows), "columns": [{"name": c.name, "type": c.type} for c in profile.columns]}
    return row, summary


def get_own(db: Session, user_id: uuid.UUID, file_id: uuid.UUID) -> File:
    row = db.scalar(select(File).where(File.id == file_id, File.user_id == user_id))
    if row is None:
        raise _not_found()
    return row


def delete_unattached(db: Session, user_id: uuid.UUID, file_id: uuid.UUID, *, upload_dir: str) -> None:
    row = get_own(db, user_id, file_id)
    if row.task_id is not None:
        raise AppError("FILE_IN_USE", "Ye file ek task se juri hai, hata nahi sakte", 409)
    path = row.path
    db.delete(row)
    db.commit()
    (Path(upload_dir) / path).unlink(missing_ok=True)


def attach_to_task(db: Session, user_id: uuid.UUID, file_id: uuid.UUID, task_id: uuid.UUID) -> File:
    """Task banate waqt usi transaction mein. Atomic UPDATE: do tasks ek hi file nahi le sakte."""
    row = get_own(db, user_id, file_id)
    res = db.execute(text(sql.ATTACH_FILE), {"file_id": file_id, "user_id": user_id, "task_id": task_id}).first()
    if res is None:
        raise AppError("FILE_IN_USE", "Ye file pehle se kisi task se juri hai", 409)
    return row


def for_task(db: Session, task_id: uuid.UUID) -> File | None:
    return db.scalar(select(File).where(File.task_id == task_id).order_by(File.created_at).limit(1))

