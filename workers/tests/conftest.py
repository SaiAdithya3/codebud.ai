"""Shared test fixtures for the workers test suite."""

from __future__ import annotations

from typing import Any
from unittest.mock import AsyncMock

import httpx
import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine


@pytest.fixture()
def anyio_backend() -> str:
    """Use asyncio as the async backend for pytest-asyncio."""
    return "asyncio"


@pytest.fixture()
def worker_ctx(
    db_session_factory: async_sessionmaker[AsyncSession],
    http_client: httpx.AsyncClient,
) -> dict[str, Any]:
    """Simulate the ARQ worker context dict passed to every task."""
    return {
        "db_engine": None,
        "db_session_factory": db_session_factory,
        "http_client": http_client,
        "redis": AsyncMock(),  # fake ArqRedis for enqueue_job calls
    }


@pytest.fixture()
def db_session_factory() -> async_sessionmaker[AsyncSession]:
    """Create an in-memory SQLite async session factory for tests.

    .. note:: SQLite is used for speed in unit tests.  Integration tests
       should use the real Postgres via ``docker compose``.
    """
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
    return async_sessionmaker(engine, expire_on_commit=False)


@pytest.fixture()
def http_client() -> httpx.AsyncClient:
    """Return an ``httpx.AsyncClient`` backed by a mock transport.

    Tests should set up expected responses via ``httpx.MockTransport``.
    """

    async def _default_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"mock": True})

    transport = httpx.MockTransport(_default_handler)
    return httpx.AsyncClient(transport=transport, base_url="http://gitea.test")


@pytest.fixture()
def sample_repo_payload() -> dict[str, Any]:
    """Minimal Gitea-style repository payload for testing."""
    return {
        "id": 1,
        "full_name": "test-org/test-repo",
        "clone_url": "http://gitea.test/test-org/test-repo.git",
        "default_branch": "main",
        "updated_at": "2026-01-01T00:00:00Z",
    }


@pytest.fixture()
def sample_diff() -> str:
    """A small unified diff for PR review tests."""
    return (
        "diff --git a/hello.py b/hello.py\n"
        "index 1234567..abcdefg 100644\n"
        "--- a/hello.py\n"
        "+++ b/hello.py\n"
        "@@ -1,3 +1,5 @@\n"
        " def greet(name: str) -> str:\n"
        "-    return f'Hello {name}'\n"
        "+    if not name:\n"
        "+        raise ValueError('name must not be empty')\n"
        "+    return f'Hello, {name}!'\n"
    )
