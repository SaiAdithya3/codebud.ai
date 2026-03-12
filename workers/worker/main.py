"""ARQ worker entry point.

Run with::

    arq worker.main.WorkerSettings

The module defines ``WorkerSettings`` which arq discovers automatically.  It
registers all background tasks and provides startup / shutdown hooks for
shared resources (DB engine, HTTP client, Redis pool).
"""

from __future__ import annotations

import logging
import sys
import os
from typing import Any

import httpx
from arq.connections import RedisSettings
from sqlalchemy.ext.asyncio import AsyncEngine, async_sessionmaker, create_async_engine

from worker.config import settings

# Add backend to path so we can import the github_app module
_backend_path = os.path.join(os.path.dirname(__file__), "..", "..", "backend")
if _backend_path not in sys.path:
    sys.path.insert(0, os.path.abspath(_backend_path))
from worker.tasks.build_graph import build_graph
from worker.tasks.index_repo import index_repo
from worker.tasks.reply_comment import reply_comment
from worker.tasks.review_pr import review_pr
from worker.tasks.sync_installation_prs import sync_installation_prs
from worker.tasks.sync_repos import sync_repos

logger = logging.getLogger("codebud.worker")


async def startup(ctx: dict[str, Any]) -> None:
    """Initialise shared resources on worker boot.

    Called once by arq when the worker process starts.  Adds an async DB
    engine, an HTTP client, and a reusable session factory to the worker
    context dict so tasks can share connections.
    """
    logger.info("Worker starting up …")

    engine: AsyncEngine = create_async_engine(
        settings.database_url,
        echo=False,
        pool_size=5,
        max_overflow=10,
    )
    ctx["db_engine"] = engine
    ctx["db_session_factory"] = async_sessionmaker(engine, expire_on_commit=False)

    # Get GitHub App installation token for bot identity
    github_token = ""
    if settings.github_app_id and settings.github_app_installation_id and settings.github_app_private_key_path:
        try:
            from app.core.github_app import get_installation_token
            github_token = await get_installation_token(
                settings.github_app_id,
                settings.github_app_installation_id,
                settings.github_app_private_key_path,
            )
            logger.info("Using GitHub App installation token (comments will appear as bot)")
        except Exception as exc:
            logger.error("Failed to get GitHub App token: %s", exc)
    else:
        logger.error("GitHub App not configured — set CODEBUD_GITHUB_APP_ID, CODEBUD_GITHUB_APP_INSTALLATION_ID, CODEBUD_GITHUB_APP_PRIVATE_KEY_PATH")

    ctx["http_client"] = httpx.AsyncClient(
        base_url="https://api.github.com",
        headers={
            "Authorization": f"Bearer {github_token}",
            "Accept": "application/vnd.github.v3+json",
            "X-GitHub-Api-Version": "2022-11-28",
        },
        timeout=30.0,
    )

    logger.info("Worker startup complete.")


async def shutdown(ctx: dict[str, Any]) -> None:
    """Tear down shared resources on worker shutdown.

    Closes the HTTP client and disposes of the database engine so
    connections are released cleanly.
    """
    logger.info("Worker shutting down …")

    http_client: httpx.AsyncClient | None = ctx.get("http_client")
    if http_client:
        await http_client.aclose()

    engine: AsyncEngine | None = ctx.get("db_engine")
    if engine:
        await engine.dispose()

    logger.info("Worker shutdown complete.")


class WorkerSettings:
    """ARQ worker configuration — discovered by ``arq worker.main.WorkerSettings``."""

    # -- Task functions -------------------------------------------------------
    functions = [
        index_repo,
        review_pr,
        reply_comment,
        sync_repos,
        sync_installation_prs,
        build_graph,
    ]

    # -- Lifecycle hooks ------------------------------------------------------
    on_startup = startup
    on_shutdown = shutdown

    # -- Redis connection -----------------------------------------------------
    _rs = RedisSettings.from_dsn(settings.redis_url_str)
    redis_settings = RedisSettings(
        host=_rs.host, port=_rs.port, password=_rs.password,
        username=_rs.username, database=_rs.database,
        conn_timeout=10, conn_retries=5,
    )

    # -- Tuning ---------------------------------------------------------------
    max_jobs = settings.max_jobs
    job_timeout = settings.job_timeout_seconds
