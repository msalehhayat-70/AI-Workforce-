import uuid

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import AppError
from app.core.tokens import TokenError, decode_access_token
from app.db.models import User
from app.db.session import get_db

_bearer = HTTPBearer(auto_error=False)
_WWW_AUTH = {"WWW-Authenticate": "Bearer"}


def get_current_user(
    creds: HTTPAuthorizationCredentials | None = Depends(_bearer),
    db: Session = Depends(get_db),
) -> User:
    if creds is None:
        raise AppError("NOT_AUTHENTICATED", "Login zaroori hai", 401, headers=_WWW_AUTH)
    try:
        claims = decode_access_token(creds.credentials, get_settings().jwt_secret)
        user_id = uuid.UUID(claims["sub"])
    except (TokenError, ValueError):
        raise AppError("INVALID_TOKEN", "Token ghalat ya expire ho gaya", 401, headers=_WWW_AUTH)
    user = db.get(User, user_id)
    if user is None or not user.is_active:
        raise AppError("INVALID_TOKEN", "Token ghalat ya expire ho gaya", 401, headers=_WWW_AUTH)
    return user


def require_admin(user: User = Depends(get_current_user)) -> User:
    if user.role != "admin":
        raise AppError("FORBIDDEN", "Is kaam ki ijazat nahi", 403)
    return user
