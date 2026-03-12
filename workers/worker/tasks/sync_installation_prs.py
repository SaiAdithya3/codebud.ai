"""Task: sync open PRs for all repos in a newly installed GitHub App org."""

from __future__ import annotations

import logging
import uuid
from datetime import datetime, timezone
from typing import Any

import httpx
from sqlalchemy import select, and_
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

logger = logging.getLogger("codebud.worker.sync_installation_prs")


async def sync_installation_prs(
    ctx: dict[str, Any],
    *,
    org_id: str,
    org_name: str,
    installation_id: int,
) -> dict[str, Any]:
    """Sync open PRs for all repos in a GitHub App installation.

    Called after the installation webhook imports repos.
    Fetches open PRs for each repo and upserts them into the DB.
    Updates org.settings with sync progress.
    """
    import sys
    import os
    backend_path = os.path.join(os.path.dirname(__file__), "..", "..", "..", "backend")
    if backend_path not in sys.path:
        sys.path.insert(0, os.path.abspath(backend_path))

    from app.models.organization import Organization
    from app.models.repository import Repository
    from app.models.pull_request import PullRequest

    http_client: httpx.AsyncClient = ctx["http_client"]
    session_factory: async_sessionmaker[AsyncSession] = ctx["db_session_factory"]

    logger.info("=== SYNC PRs for org=%s installation_id=%s ===", org_name, installation_id)

    pr_count = 0
    repo_count = 0

    async with session_factory() as session:
        # Get all repos for this org
        repos_result = await session.execute(
            select(Repository).where(Repository.org_id == uuid.UUID(org_id))
        )
        repos = repos_result.scalars().all()
        repo_count = len(repos)
        logger.info("Found %d repos to sync PRs for in org %s", repo_count, org_name)

        for repo in repos:
            owner = repo.full_name.split("/")[0] if "/" in repo.full_name else org_name
            repo_name = repo.full_name.split("/")[1] if "/" in repo.full_name else repo.name

            try:
                # Fetch open PRs
                page = 1
                while True:
                    resp = await http_client.get(
                        f"/repos/{owner}/{repo_name}/pulls",
                        params={"state": "open", "per_page": 100, "page": page},
                    )
                    if resp.status_code == 404:
                        break
                    resp.raise_for_status()
                    prs = resp.json()
                    if not prs:
                        break

                    for pr_data in prs:
                        pr_number = pr_data.get("number", 0)
                        existing = await session.execute(
                            select(PullRequest).where(
                                and_(
                                    PullRequest.repo_id == repo.id,
                                    PullRequest.gitea_number == pr_number,
                                )
                            )
                        )
                        pr = existing.scalar_one_or_none()

                        head = pr_data.get("head") or {}
                        base = pr_data.get("base") or {}
                        source_branch = head.get("ref", "") if isinstance(head, dict) else ""
                        target_branch = base.get("ref", "") if isinstance(base, dict) else ""
                        user_data = pr_data.get("user") or {}
                        author = user_data.get("login", "unknown")

                        if pr is None:
                            pr = PullRequest(
                                repo_id=repo.id,
                                gitea_number=pr_number,
                                title=pr_data.get("title", ""),
                                description=pr_data.get("body"),
                                author=author,
                                source_branch=source_branch,
                                target_branch=target_branch,
                                status=pr_data.get("state", "open"),
                            )
                            session.add(pr)
                            pr_count += 1
                        else:
                            pr.title = pr_data.get("title", pr.title)
                            pr.source_branch = source_branch
                            pr.target_branch = target_branch

                    await session.flush()

                    if len(prs) < 100:
                        break
                    page += 1

            except Exception as exc:
                logger.warning("Failed to sync PRs for %s: %s", repo.full_name, exc)
                continue

        # Update org sync status to done
        try:
            org_result = await session.execute(
                select(Organization).where(Organization.id == uuid.UUID(org_id))
            )
            org = org_result.scalar_one_or_none()
            if org:
                current_settings = org.settings or {}
                current_settings["sync_status"] = "done"
                current_settings["sync_prs_total"] = pr_count
                org.settings = current_settings
        except Exception as exc:
            logger.warning("Could not update org sync status: %s", exc)

        await session.commit()

    logger.info("=== SYNC COMPLETE: org=%s repos=%d prs=%d ===", org_name, repo_count, pr_count)
    return {"org_name": org_name, "repos_synced": repo_count, "prs_synced": pr_count}
