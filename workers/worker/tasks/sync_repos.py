"""Task: synchronise all repositories from a GitHub organisation.

Fetches the repo list from the GitHub API, upserts metadata into Postgres,
and optionally enqueues ``index_repo`` jobs for new or updated repositories.
"""

from __future__ import annotations

import logging
from typing import Any

import httpx
from arq import ArqRedis
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

logger = logging.getLogger("codebud.worker.sync_repos")

# GitHub API pagination limit
_PAGE_SIZE = 100


async def _fetch_org_repos(
    http_client: httpx.AsyncClient,
    org_name: str,
) -> list[dict[str, Any]]:
    """Paginate through the GitHub API to get all repos for *org_name*.

    Returns a list of raw repo dicts from the GitHub API.
    """
    repos: list[dict[str, Any]] = []
    page = 1

    while True:
        resp = await http_client.get(
            f"/orgs/{org_name}/repos",
            params={"page": page, "per_page": _PAGE_SIZE, "type": "all"},
        )
        resp.raise_for_status()
        batch = resp.json()
        if not batch:
            break
        repos.extend(batch)
        if len(batch) < _PAGE_SIZE:
            break
        page += 1

    return repos


async def _upsert_repos(
    session_factory: async_sessionmaker[AsyncSession],
    org_id: int,
    repos: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Upsert repository metadata into Postgres.

    Returns a list of dicts for repos that are new or have been updated
    since the last sync (i.e., those that need re-indexing).
    """
    # TODO: match on github id, upsert name/default_branch/updated_at, etc.
    logger.debug("Upserting %d repos for org %d (stub)", len(repos), org_id)
    return repos  # stub: treat all as needing re-index


async def _enqueue_index_jobs(
    redis: ArqRedis,
    repos_to_index: list[dict[str, Any]],
) -> int:
    """Enqueue ``index_repo`` jobs for each repository that needs indexing.

    Returns the number of jobs enqueued.
    """
    count = 0
    for repo in repos_to_index:
        await redis.enqueue_job(
            "index_repo",
            repo_id=repo.get("db_id", 0),
            repo_clone_url=repo.get("clone_url", ""),
            repo_full_name=repo.get("full_name", ""),
        )
        count += 1
    return count


async def sync_repos(
    ctx: dict[str, Any],
    *,
    org_id: int | None = None,
    org_name: str | None = None,
) -> dict[str, Any]:
    """Sync all repositories for a GitHub organisation.

    When called via cron (no arguments), syncs every onboarded org.
    When called with explicit *org_id* / *org_name*, syncs just that org.
    """
    http_client: httpx.AsyncClient = ctx["http_client"]
    session_factory: async_sessionmaker[AsyncSession] = ctx["db_session_factory"]
    redis: ArqRedis = ctx["redis"]

    if org_name is None:
        # TODO: load all onboarded orgs from DB and sync each
        logger.info("Cron sync triggered — no org specified, skipping (stub)")
        return {"org_name": None, "repos_found": 0, "repos_enqueued": 0}

    # 1. Fetch from GitHub
    github_repos = await _fetch_org_repos(http_client, org_name)
    logger.info("Fetched %d repos for org '%s'", len(github_repos), org_name)

    # 2. Upsert metadata
    repos_to_index = await _upsert_repos(session_factory, org_id or 0, github_repos)

    # 3. Enqueue indexing for new / updated repos
    enqueued = await _enqueue_index_jobs(redis, repos_to_index)

    return {
        "org_name": org_name,
        "repos_found": len(github_repos),
        "repos_enqueued": enqueued,
    }
