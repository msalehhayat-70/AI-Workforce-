"""Auth ka business logic: register, login, refresh token rotation, logout."""
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import AppError
from app.core.passwords import DUMMY_HASH, hash_password, verify_password
from app.core.tokens import create_access_token, hash_token, new_refresh_token
from app.db.models import RefreshToken, User


def _invalid_credentials() -> AppError:
    # Ek hi message: email ghalat ho ya password, bahar se farq nahi pata chalna chahiye.
    return AppError("INVALID_CREDENTIALS", "Email ya password ghalat hai", 401)


def invalid_refresh_error() -> AppError:
    return AppError("INVALID_REFRESH_TOKEN", "Session khatam ho gaya, dobara login karein", 401)


def register_user(db: Session, email: str, password: str, name: str) -> User:
    user = User(email=email, password_hash=hash_password(password), name=name)
    db.add(user)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        if "uq_users_email_lower" not in str(exc.orig):
            raise
        raise AppError("EMAIL_TAKEN", "Yeh email pehle se registered hai", 409) from exc
    db.refresh(user)  # server-side defaults (created_at) load karne ke liye
    return user


def authenticate(db: Session, email: str, password: str) -> User:
    user = db.scalar(select(User).where(func.lower(User.email) == email))
    if user is None:
        verify_password(DUMMY_HASH, password)  # timing barabar rakhne ke liye
        raise _invalid_credentials()
    if not verify_password(user.password_hash, password) or not user.is_active:
        raise _invalid_credentials()
    return user


def issue_tokens(db: Session, user: User, settings: Settings) -> tuple[str, str]:
    """(access_token, raw_refresh_token). Refresh token ka sirf hash store hota hai. Commit caller karta hai."""
    raw = new_refresh_token()
    expires = datetime.now(timezone.utc) + timedelta(days=settings.refresh_token_days)
    db.add(RefreshToken(user_id=user.id, token_hash=hash_token(raw), expires_at=expires))
    access = create_access_token(user.id, user.role, settings.jwt_secret, settings.access_token_minutes)
    return access, raw


def rotate_refresh(db: Session, raw_token: str, settings: Settings) -> tuple[User, str, str]:
    """Purana refresh token revoke karke naya jodi deta hai.

    Revoke ek hi atomic UPDATE se hota hai: do requests ek saath same token laayen to sirf ek jeet-ti hai.
    Pehle se revoke ho chuka (valid muddat wala) token dobara aaye to isay chori ka ishara maan kar
    us user ke saare sessions revoke kar dete hain.
    """
    token_hash = hash_token(raw_token)
    now = datetime.now(timezone.utc)

    claimed = db.execute(
        update(RefreshToken)
        .where(
            RefreshToken.token_hash == token_hash,
            RefreshToken.revoked_at.is_(None),
            RefreshToken.expires_at > now,
        )
        .values(revoked_at=now)
        .returning(RefreshToken.user_id)
    ).first()

    if claimed is None:
        existing = db.scalar(select(RefreshToken).where(RefreshToken.token_hash == token_hash))
        if existing is not None and existing.revoked_at is not None and existing.expires_at > now:
            db.execute(
                update(RefreshToken)
                .where(RefreshToken.user_id == existing.user_id, RefreshToken.revoked_at.is_(None))
                .values(revoked_at=now)
            )
        db.commit()
        raise invalid_refresh_error()

    user = db.get(User, claimed.user_id)
    if user is None or not user.is_active:
        db.commit()
        raise invalid_refresh_error()

    access, new_raw = issue_tokens(db, user, settings)
    db.commit()
    return user, access, new_raw


def revoke_refresh(db: Session, raw_token: str | None) -> None:
    """Logout: token revoke. Token na ho ya pehle se revoke ho to bhi error nahi (idempotent)."""
    if not raw_token:
        return
    db.execute(
        update(RefreshToken)
        .where(RefreshToken.token_hash == hash_token(raw_token), RefreshToken.revoked_at.is_(None))
        .values(revoked_at=datetime.now(timezone.utc))
    )
    db.commit()
