"""FastAPI application entry point."""

import logging
from contextlib import asynccontextmanager
from typing import AsyncGenerator
from urllib.parse import urlparse, urlunparse

import asyncpg
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import create_async_engine

from app.api.v1.router import api_v1_router
from app.config import settings
from app.core.exceptions import (
    AuthenticationError,
    AuthorizationError,
    CodeBudException,
    IndexingError,
    NotFoundError,
    ProviderError,
    WebhookValidationError,
)
from app.database import Base, engine

logger = logging.getLogger(__name__)


async def _ensure_database_exists() -> None:
    """Create the target database if it doesn't exist.

    Connects to 'template1' to check/create the target database,
    using 'template0' as the template to avoid locking issues.
    """
    db_url = settings.database_url
    raw_url = db_url.replace("postgresql+asyncpg://", "postgresql://")
    parsed = urlparse(raw_url)
    db_name = parsed.path.lstrip("/")

    if not db_name:
        return

    admin_url = urlunparse(parsed._replace(path="/template1"))

    try:
        conn = await asyncpg.connect(admin_url)
        try:
            exists = await conn.fetchval(
                "SELECT 1 FROM pg_database WHERE datname = $1", db_name
            )
            if not exists:
                # Use template0 to avoid "template1 is being accessed" errors
                await conn.execute(
                    f'CREATE DATABASE "{db_name}" TEMPLATE template0'
                )
                logger.info("Created database: %s", db_name)
            else:
                logger.info("Database already exists: %s", db_name)
        finally:
            await conn.close()
    except Exception as exc:
        logger.warning("Could not ensure database exists: %s", exc)


async def _create_tables() -> None:
    """Create all tables from SQLAlchemy models if they don't exist."""
    try:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        logger.info("Database tables ensured.")
    except Exception as exc:
        logger.error("Failed to create tables: %s", exc)
        raise


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """Application lifespan: startup and shutdown events."""
    # Startup
    logger.info("CodeBud backend starting up...")
    # Ensure all tables exist (dev convenience — use Alembic in production)
    import app.models  # noqa: F401 — register all models
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    await _ensure_database_exists()
    await _create_tables()
    yield
    # Shutdown
    logger.info("CodeBud backend shutting down...")
    await engine.dispose()


app = FastAPI(
    title=settings.app_name,
    version="0.1.0",
    description="AI-powered code intelligence and PR review system",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ---------------------------------------------------------------------------
# Exception handlers for CodeBudException subtypes
# ---------------------------------------------------------------------------

@app.exception_handler(NotFoundError)
async def not_found_error_handler(request: Request, exc: NotFoundError) -> JSONResponse:
    return JSONResponse(
        status_code=404,
        content={"error": exc.code, "message": exc.message},
    )


@app.exception_handler(AuthenticationError)
async def authentication_error_handler(request: Request, exc: AuthenticationError) -> JSONResponse:
    return JSONResponse(
        status_code=401,
        content={"error": exc.code, "message": exc.message},
    )


@app.exception_handler(AuthorizationError)
async def authorization_error_handler(request: Request, exc: AuthorizationError) -> JSONResponse:
    return JSONResponse(
        status_code=403,
        content={"error": exc.code, "message": exc.message},
    )


@app.exception_handler(WebhookValidationError)
async def webhook_validation_error_handler(request: Request, exc: WebhookValidationError) -> JSONResponse:
    return JSONResponse(
        status_code=400,
        content={"error": exc.code, "message": exc.message},
    )


@app.exception_handler(ProviderError)
async def provider_error_handler(request: Request, exc: ProviderError) -> JSONResponse:
    return JSONResponse(
        status_code=502,
        content={"error": exc.code, "message": exc.message},
    )


@app.exception_handler(IndexingError)
async def indexing_error_handler(request: Request, exc: IndexingError) -> JSONResponse:
    return JSONResponse(
        status_code=500,
        content={"error": exc.code, "message": exc.message},
    )


@app.exception_handler(CodeBudException)
async def codebud_exception_handler(request: Request, exc: CodeBudException) -> JSONResponse:
    return JSONResponse(
        status_code=500,
        content={"error": exc.code, "message": exc.message},
    )


app.include_router(api_v1_router, prefix="/api/v1")


@app.get("/health")
async def health_check() -> dict[str, str]:
    """Health check endpoint."""
    return {"status": "ok"}
