"""FastAPI app. Chalane ke liye (backend folder se): uvicorn app.main:app --reload"""
import logging
import re
import uuid

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from app.api import approvals, auth, files, health, memories, tasks, usage
from app.core.config import get_settings
from app.core.errors import register_error_handlers
from app.core.logging import request_id_ctx, setup_logging
from app.security.middleware import BodyLimitMiddleware, OriginCheckMiddleware, RateLimitMiddleware, SecurityHeadersMiddleware
from app.security.ratelimit import RateLimiter

logger = logging.getLogger(__name__)
_SAFE_ID = re.compile(r"[A-Za-z0-9_-]{8,64}")  # fullmatch ke saath use hota hai (trailing newline bhi reject)


def create_app() -> FastAPI:
    settings = get_settings()
    setup_logging(settings.log_level)

    production = settings.environment == "production"
    # Production mein API ka naqsha (docs) public nahi: hamlawar ko free mein routes ki fehrist na mile.
    app = FastAPI(
        title=settings.app_name, version=settings.version,
        docs_url=None if production else "/docs", redoc_url=None if production else "/redoc",
        openapi_url=None if production else "/openapi.json",
    )
    prefix = settings.api_prefix

    # add_middleware: baad mein lagne wala bahar hota hai. Andar se bahar: RateLimit, BodyLimit, OriginCheck, CORS, RequestID, SecurityHeaders.
    app.add_middleware(RateLimitMiddleware, limiter=RateLimiter(), prefix=prefix,
                       trusted_proxies=settings.trusted_proxy_count, enabled=settings.rate_limit_enabled)
    app.add_middleware(BodyLimitMiddleware, default_limit=settings.max_body_bytes,
                       overrides={f"{prefix}/files": settings.max_upload_bytes * 2 + 8192})  # JSON escaping ki gunjaish
    app.add_middleware(OriginCheckMiddleware, allowed_origins=settings.cors_origins,
                       protected_paths={f"{prefix}/auth/refresh", f"{prefix}/auth/logout"})
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "Accept", "Last-Event-ID", "X-Request-ID"],
        expose_headers=["Content-Disposition", "Retry-After", "X-Request-ID"],
        max_age=600,
    )

    @app.middleware("http")
    async def request_id_middleware(request: Request, call_next):
        incoming = request.headers.get("X-Request-ID", "")
        # Client ki di hui id sirf tab maanein jab safe ho (log injection se bachao).
        rid = incoming if _SAFE_ID.fullmatch(incoming) else uuid.uuid4().hex
        request.state.request_id = rid
        token = request_id_ctx.set(rid)
        try:
            response = await call_next(request)
        finally:
            request_id_ctx.reset(token)
        response.headers["X-Request-ID"] = rid
        return response

    app.add_middleware(SecurityHeadersMiddleware, hsts=production, csp_exempt_prefixes=("/docs", "/redoc", "/openapi.json"))

    register_error_handlers(app)
    app.include_router(health.router, prefix=settings.api_prefix)
    app.include_router(auth.router, prefix=settings.api_prefix)
    app.include_router(tasks.router, prefix=settings.api_prefix)
    app.include_router(files.router, prefix=settings.api_prefix)
    app.include_router(approvals.router, prefix=settings.api_prefix)
    app.include_router(usage.router, prefix=settings.api_prefix)
    app.include_router(memories.router, prefix=settings.api_prefix)
    return app


app = create_app()
