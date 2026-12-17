"""CSV ko safe tarah table mein badalna. File user ki di hui, yani untrusted hai: size/rows/columns/cell ki hadd, binary aur
non-UTF-8 band, ragged rows ginti mein."""
from __future__ import annotations

import csv
import io
import re
from dataclasses import dataclass

from app.data.errors import DataError

MAX_BYTES = 2 * 1024 * 1024
MAX_ROWS = 100_000
MAX_COLS = 60
MAX_CELL = 2000
MAX_NAME = 80
DELIMITERS = ",;\t|"


@dataclass
class Table:
    header: list[str]
    rows: list[list[str]]
    delimiter: str
    ragged_rows: int = 0  # kam ya zyada cells wali rows (pad/truncate hui)


def decode(raw: bytes, max_bytes: int = MAX_BYTES) -> str:
    if len(raw) > max_bytes:
        raise DataError(f"The file is larger than {max_bytes // (1024 * 1024)} MB.")
    if b"\x00" in raw:
        raise DataError("This does not look like a text CSV file.")
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise DataError("The file must be UTF-8 text. In Excel use Save As, then CSV UTF-8.") from None


def _first_line(text: str) -> str:
    for line in text.splitlines():
        if line.strip():
            return line
    return ""


def _count_outside_quotes(line: str, ch: str) -> int:
    n, inq = 0, False
    for c in line:
        if c == '"':
            inq = not inq
        elif c == ch and not inq:
            n += 1
    return n


def detect_delimiter(text: str) -> str:
    line = _first_line(text)
    best, best_n = ",", 0
    for d in DELIMITERS:
        n = _count_outside_quotes(line, d)
        if n > best_n:
            best, best_n = d, n
    return best


_CTRL = re.compile(r"[\x00-\x1f\x7f]")


def clean_header(cells: list[str]) -> list[str]:
    out: list[str] = []
    seen: dict[str, int] = {}
    for i, raw in enumerate(cells, 1):
        name = " ".join(_CTRL.sub(" ", raw).split())[:MAX_NAME] or f"column_{i}"
        key = name.lower()
        seen[key] = seen.get(key, 0) + 1
        out.append(name if seen[key] == 1 else f"{name}_{seen[key]}")
    return out


def parse_csv(text: str, *, max_rows: int = MAX_ROWS, max_cols: int = MAX_COLS, max_cell: int = MAX_CELL) -> Table:
    text = text.lstrip("\ufeff")  # decode() BOM hata deta hai; seedha parse_csv par bhi
    delimiter = detect_delimiter(text)
    reader = csv.reader(io.StringIO(text, newline=""), delimiter=delimiter)
    header: list[str] | None = None
    rows: list[list[str]] = []
    ragged = 0
    try:
        for cells in reader:
            if not any(c.strip() for c in cells):
                continue  # khali line
            if any(len(c) > max_cell for c in cells):
                raise DataError(f"A cell is longer than {max_cell} characters, so this is probably not a normal data table.")
            if header is None:
                if len(cells) > max_cols:
                    raise DataError(f"The file has more than {max_cols} columns.")
                header = clean_header(cells)
                continue
            if len(cells) != len(header):
                ragged += 1
                cells = (cells + [""] * len(header))[: len(header)]
            rows.append(cells)
            if len(rows) > max_rows:
                raise DataError(f"The file has more than {max_rows:,} rows.")
    except csv.Error as exc:
        raise DataError(f"The file is not valid CSV ({exc}).") from None
    if header is None:
        raise DataError("The file is empty.")
    if not rows:
        raise DataError("The file has a header but no data rows.")
    return Table(header=header, rows=rows, delimiter=delimiter, ragged_rows=ragged)
