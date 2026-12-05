"""Access token (JWT) aur refresh token ke helpers. Settings se bilkul alag (secret argument mein aata hai),
is liye in ko database ya FastAPI ke baghair test kiya ja sakta hai."""
import hashlib
import secrets
import uuid
from datetime import datetime, timedelta, timezone

import jwt

ALGORITHM = "HS256"
ACCESS_TYPE = "access"


class TokenError(Exception):
    """Token ghalat, expire ya tampered hai."""


def create_access_token(
    user_id: uuid.UUID, role: str, secret: str, minutes: int, now: datetime | None = None
) -> str:
    now = now or datetime.now(timezone.utc)
    payload = {
        "sub": str(user_id),
        "role": role,
        "type": ACCESS_TYPE,
        "jti": uuid.uuid4().hex,
        "iat": now,
        "exp": now + timedelta(minutes=minutes),
    }
    return jwt.encode(payload, secret, algorithm=ALGORITHM)


def decode_access_token(token: str, secret: str) -> dict:
    """Signature, expiry aur type check karke claims deta hai; kuch bhi ghalat ho to TokenError."""
    try:
        claims = jwt.decode(
            token,
            secret,
            algorithms=[ALGORITHM],  # sirf HS256; "alg: none" wagera reject
            options={"require": ["exp", "iat", "sub"]},
        )
    except jwt.PyJWTError as exc:
        raise TokenError(str(exc)) from exc
    if claims.get("type") != ACCESS_TYPE:
        raise TokenError("wrong token type")
    return claims


def new_refresh_token() -> str:
    """Random opaque token (JWT nahi). Sirf iska hash database mein jata hai."""
    return secrets.token_urlsafe(48)


def hash_token(raw: str) -> str:
    # Token already high-entropy random hai, is liye salt ke baghair SHA-256 kaafi hai.
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()
