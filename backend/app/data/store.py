"""Worker ki taraf se file lookup: DB se record, disk se bytes. Path kabhi user se nahi aata (server ka `{uuid}.csv`),
phir bhi parhne se pehle dobara check hota hai ke file upload_dir ke andar hi hai."""
import uuid
from pathlib import Path

from sqlalchemy import text
from sqlalchemy.orm import Session, sessionmaker

from app.agents.analyst import StoredFile
from app.data import sql
from app.data.disk import FileUnavailable, safe_read  # noqa: F401


class DbFileStore:
    def __init__(self, session_factory: "sessionmaker[Session]", upload_dir: str) -> None:
        self._sf = session_factory
        self._root = Path(upload_dir).resolve()

    def for_task(self, task_id: str) -> StoredFile | None:
        with self._sf() as db:
            row = db.execute(text(sql.FILE_FOR_TASK), {"task_id": uuid.UUID(task_id)}).first()
        if row is None:
            return None
        return StoredFile(id=str(row.id), filename=row.filename, size_bytes=int(row.size_bytes), path=row.path)

    def read(self, f: StoredFile) -> bytes:
        return safe_read(self._root, f.path)
