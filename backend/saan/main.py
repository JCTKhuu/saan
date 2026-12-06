import errno
import logging
import socket
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from importlib.metadata import version
from typing import Any

import asyncpg  # type: ignore[import-untyped]
import psycopg
from fastapi import APIRouter, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.exc import InterfaceError, OperationalError

from saan.api import router as api_router
from saan.api.documents import MAX_FILES
from saan.api.limits import BodyLimitMiddleware
from saan.auth.deps import seed_default_account
from saan.config import Settings, get_settings
from saan.db import make_engine, make_session_factory
from saan.health import check_health
from saan.jobs.app import app as procrastinate_app
from saan.storage import LocalDiskStore

logger = logging.getLogger(__name__)

# Driver/SQLAlchemy connection errors, plus OSError (asyncpg raises plain OSError when every
# resolved address refuses); storage OSErrors are told apart in the handler.
DB_ERRORS: tuple[type[Exception], ...] = (
    OSError,
    asyncpg.PostgresConnectionError,
    psycopg.OperationalError,
    OperationalError,
    InterfaceError,
)
_NETWORK_ERRNOS = {
    errno.ECONNREFUSED,
    errno.ECONNRESET,
    errno.ECONNABORTED,
    errno.EHOSTUNREACH,
    errno.ENETUNREACH,
    errno.ETIMEDOUT,
    errno.EPIPE,
}


def _is_connection_error(exc: Exception) -> bool:
    if not isinstance(exc, OSError):
        return True
    if isinstance(exc, ConnectionError | TimeoutError | socket.gaierror):
        return True
    # errno is None for asyncio's aggregated "Multiple exceptions" connect failure.
    return exc.errno is None or exc.errno in _NETWORK_ERRNOS


async def enqueue_parse(document_id: uuid.UUID) -> None:
    await procrastinate_app.configure_task("parse_document").defer_async(
        document_id=str(document_id)
    )


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    engine = make_engine(settings.database_url)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        async with procrastinate_app.open_async():
            await seed_default_account(app.state, app.state.session_factory)
            yield
        await engine.dispose()

    app = FastAPI(title="Saan", version=version("saan"), lifespan=lifespan)
    app.state.settings = settings
    app.state.session_factory = make_session_factory(engine)
    app.state.store = LocalDiskStore(settings.blob_dir)
    app.state.enqueue = enqueue_parse

    health = APIRouter(prefix="/api")

    @health.get("/health")
    async def health_check() -> dict[str, Any]:
        return await check_health(app.state.session_factory, version("saan"))

    async def db_unavailable(request: Request, exc: Exception) -> JSONResponse:
        if not _is_connection_error(exc):
            logger.error("storage error", exc_info=exc)
            if isinstance(exc, OSError) and exc.errno == errno.ENOSPC:
                return JSONResponse({"detail": "Storage full"}, status_code=507)
            return JSONResponse({"detail": "Storage error"}, status_code=500)
        logger.warning("database unavailable: %s", type(exc).__name__)
        return JSONResponse({"detail": "Database unavailable"}, status_code=503)

    for exc_type in DB_ERRORS:
        app.add_exception_handler(exc_type, db_unavailable)

    app.add_middleware(
        BodyLimitMiddleware, max_bytes=(settings.max_upload_mb * MAX_FILES + 1) * 1024 * 1024
    )
    if settings.cors_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=settings.cors_origins,
            allow_methods=["*"],
            allow_headers=["*"],
        )
    app.include_router(health)
    app.include_router(api_router)
    return app


app = create_app()
