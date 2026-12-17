"""Upload folder ke andar safe naam aur safe parhai. Koi sqlalchemy/fastapi nahi, is liye seedha test hota hai."""
import re
from pathlib import Path

from app.data.errors import DataError
from app.data.table import MAX_BYTES, MAX_NAME

_SAFE = re.compile(r"[^\w .\-()]+", re.UNICODE)


class BadFileName(DataError):
    pass


class FileUnavailable(OSError):
    """File disk par nahi mili ya raasta upload folder se bahar ja raha hai."""


def clean_filename(name: str) -> str:
    """Dikhane wala naam: folder hata kar, ajeeb characters nikal kar, `.csv` lazmi."""
    base = re.split(r"[\\/]", name.strip())[-1]
    base = " ".join(_SAFE.sub("", base).split()).lstrip(".")
    if not base.lower().endswith(".csv"):
        raise BadFileName("Sirf .csv files upload ho sakti hain")
    stem = base[:-4].strip() or "data"
    return stem[: MAX_NAME - 4] + ".csv"


def safe_read(root: str | Path, rel: str, max_bytes: int = MAX_BYTES) -> bytes:
    base = Path(root).resolve()
    target = (base / rel).resolve()
    if base not in target.parents:  # "../x" ya absolute path andar nahi aa sakta
        raise FileUnavailable("path outside upload dir")
    try:
        if target.stat().st_size > max_bytes:
            raise FileUnavailable("file too large")
        return target.read_bytes()
    except OSError as exc:
        raise FileUnavailable("file missing") from exc
