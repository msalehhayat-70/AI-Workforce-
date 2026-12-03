"""SQL file ko alag alag statements mein todna (migrations ke liye). Sirf standard library.

Hadood: file mein `--` se shuru hone wali comment lines hongi, aur string literals ke andar ';' nahi hoga.
"""


def split_statements(sql: str) -> list[str]:
    lines = [line for line in sql.splitlines() if not line.strip().startswith("--")]
    return [part.strip() for part in "\n".join(lines).split(";") if part.strip()]
