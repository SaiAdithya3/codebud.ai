"""GitHub App connect flow endpoints."""

import logging

import httpx
from fastapi import APIRouter
from sqlalchemy import func, select

from app.api.deps import DbSession
from app.config import settings
from app.models.organization import Organization
from app.models.pull_request import PullRequest
from app.models.repository import Repository

logger = logging.getLogger(__name__)
router = APIRouter()


@router.get("/github/install-url")
async def get_install_url() -> dict:
    """Return the GitHub App installation URL for connecting an org."""
    url = f"https://github.com/apps/{settings.github_app_slug}/installations/new"
    return {
        "url": url,
        "app_slug": settings.github_app_slug,
        "app_id": settings.github_app_id,
    }


@router.get("/github/sync-status")
async def get_sync_status(db: DbSession) -> dict:
    """Return current sync status — org count, repo count, PR count.

    Frontend polls this after GitHub App installation to show live progress.
    """
    org_count_result = await db.execute(select(func.count(Organization.id)))
    org_count = org_count_result.scalar() or 0

    repo_count_result = await db.execute(select(func.count(Repository.id)))
    repo_count = repo_count_result.scalar() or 0

    pr_count_result = await db.execute(select(func.count(PullRequest.id)))
    pr_count = pr_count_result.scalar() or 0

    # Fetch org names for display
    orgs_result = await db.execute(select(Organization.name, Organization.settings).limit(10))
    orgs = []
    for row in orgs_result:
        org_info = {"name": row.name}
        settings_data = row.settings or {}
        if "sync_status" in settings_data:
            org_info["sync_status"] = settings_data["sync_status"]
            org_info["sync_repos_total"] = settings_data.get("sync_repos_total", 0)
        orgs.append(org_info)

    # Determine overall status
    status = "idle"
    if orgs:
        any_syncing = any(o.get("sync_status") == "syncing" for o in orgs)
        any_done = any(o.get("sync_status") == "done" for o in orgs)
        if any_syncing:
            status = "syncing"
        elif any_done or repo_count > 0:
            status = "done"

    return {
        "status": status,
        "org_count": org_count,
        "repo_count": repo_count,
        "pr_count": pr_count,
        "orgs": orgs,
    }
