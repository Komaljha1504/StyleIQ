"""StyleIQ API application factory."""

from __future__ import annotations

import logging
import threading
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.base import BaseHTTPMiddleware

from app.api.v1.router import api_router
from app.computer_vision.registry import registry
from app.core.config import get_settings
from app.core.errors import register_error_handlers
from app.core.logging import RequestContextMiddleware, configure_logging
from app.database.seed import seed_reference_data
from app.database.session import session_scope
from app.services import (
    analysis_service,  # noqa: F401 - registers the analyze_item job handler
    jobs,
)

logger = logging.getLogger(__name__)


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        response.headers.setdefault("Permissions-Policy", "camera=(self), geolocation=()")
        return response


def _warm_models() -> None:
    try:
        registry.ensure_loaded()
    except Exception:
        logger.exception("Model warm-up failed")


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    with session_scope() as db:
        seed_reference_data(db)
    requeued = jobs.requeue_stale()
    if requeued:
        logger.info("Re-queued %d interrupted jobs", requeued)
    if settings.cv_warmup_on_startup and settings.cv_enabled:
        threading.Thread(target=_warm_models, name="model-warmup", daemon=True).start()
    jobs.start_workers(settings.cv_worker_threads)
    yield
    jobs.stop_workers()


def create_app() -> FastAPI:
    settings = get_settings()
    configure_logging(settings.log_level)
    app = FastAPI(title="StyleIQ API", version="0.1.0", lifespan=lifespan,
                  description="AI-powered personal fashion intelligence and wardrobe optimisation platform.",
                  docs_url="/api/docs", openapi_url="/api/openapi.json", redoc_url=None)
    app.add_middleware(SecurityHeadersMiddleware)
    app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origins, allow_credentials=True,
                       allow_methods=["GET", "POST", "PATCH", "PUT", "DELETE"],
                       allow_headers=["Content-Type", "Authorization", "X-StyleIQ-Client", "X-Request-ID"])
    app.add_middleware(RequestContextMiddleware)
    register_error_handlers(app)
    app.include_router(api_router, prefix=settings.api_prefix)
    return app


app = create_app()
