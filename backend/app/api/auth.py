from fastapi import APIRouter, Cookie, Depends, Response
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.config import Settings, get_settings
from app.db.models import User
from app.db.session import get_db
from app.schemas.auth import LoginIn, RegisterIn, TokenOut, UserOut
from app.services import auth_service

router = APIRouter(prefix="/auth", tags=["auth"])

REFRESH_COOKIE = "aiw_refresh"


def _set_refresh_cookie(response: Response, raw: str, settings: Settings) -> None:
    response.set_cookie(
        REFRESH_COOKIE,
        raw,
        max_age=settings.refresh_token_days * 86400,
        httponly=True,  # JavaScript is cookie ko nahi parh sakta (XSS se bachao)
        secure=settings.environment == "production",
        samesite="lax",  # doosri site se aayi POST requests mein cookie nahi jati (CSRF se bachao)
        path=f"{settings.api_prefix}/auth",  # sirf auth endpoints ko jati hai
    )


def _clear_refresh_cookie(response: Response, settings: Settings) -> None:
    response.delete_cookie(REFRESH_COOKIE, path=f"{settings.api_prefix}/auth")


def _token_out(user: User, access: str, settings: Settings) -> TokenOut:
    return TokenOut(
        access_token=access,
        expires_in=settings.access_token_minutes * 60,
        user=UserOut.model_validate(user),
    )


@router.post("/register", response_model=TokenOut, status_code=201)
def register(
    body: RegisterIn,
    response: Response,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> TokenOut:
    user = auth_service.register_user(db, body.email, body.password, body.name)
    access, raw = auth_service.issue_tokens(db, user, settings)
    db.commit()
    _set_refresh_cookie(response, raw, settings)
    return _token_out(user, access, settings)


@router.post("/login", response_model=TokenOut)
def login(
    body: LoginIn,
    response: Response,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> TokenOut:
    user = auth_service.authenticate(db, body.email, body.password)
    access, raw = auth_service.issue_tokens(db, user, settings)
    db.commit()
    _set_refresh_cookie(response, raw, settings)
    return _token_out(user, access, settings)


@router.post("/refresh", response_model=TokenOut)
def refresh(
    response: Response,
    aiw_refresh: str | None = Cookie(default=None),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> TokenOut:
    if not aiw_refresh:
        raise auth_service.invalid_refresh_error()
    user, access, raw = auth_service.rotate_refresh(db, aiw_refresh, settings)
    _set_refresh_cookie(response, raw, settings)
    return _token_out(user, access, settings)


@router.post("/logout", status_code=204)
def logout(
    response: Response,
    aiw_refresh: str | None = Cookie(default=None),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> None:
    auth_service.revoke_refresh(db, aiw_refresh)
    _clear_refresh_cookie(response, settings)


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)) -> User:
    return user
