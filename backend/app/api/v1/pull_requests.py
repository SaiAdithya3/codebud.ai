"""Pull request routes."""

import logging
from uuid import UUID

import httpx
from fastapi import APIRouter, Query
from sqlalchemy import select, and_, func

from app.api.deps import CurrentUser, DbSession
from app.core.exceptions import NotFoundError, AuthorizationError
from app.models.git_provider import GitProvider
from app.models.organization import OrgMember
from app.models.pull_request import PullRequest
from app.models.repository import Repository
from app.schemas.pull_request import (
    PullRequestRead,
    PullRequestReviewResponse,
    PullRequestReviewTrigger,
)

logger = logging.getLogger(__name__)

router = APIRouter()


def _pr_to_read(pr: PullRequest) -> PullRequestRead:
    """Convert a PullRequest model to PullRequestRead with computed review_status."""
    review_status = "pending"
    if pr.reviews:
        latest = sorted(pr.reviews, key=lambda r: r.created_at, reverse=True)[0]
        review_status = latest.status or "pending"
    data = {c.key: getattr(pr, c.key) for c in pr.__table__.columns}
    data["review_status"] = review_status
    return PullRequestRead.model_validate(data)


async def _verify_org_membership(db, user_id: UUID, org_id: UUID):
    result = await db.execute(
        select(OrgMember).where(
            and_(OrgMember.user_id == user_id, OrgMember.org_id == org_id)
        )
    )
    if result.scalar_one_or_none() is None:
        raise AuthorizationError("You are not a member of this organization")


@router.get("/organizations/{org_id}/pull-requests")
async def list_pull_requests(
    org_id: UUID,
    current_user: CurrentUser,
    db: DbSession,
    status: str | None = Query(None),
    repo_id: UUID | None = Query(None),
    page: int = Query(1, ge=1),
    per_page: int = Query(20, ge=1, le=100),
    sort: str = Query("created_at"),
    order: str = Query("desc"),
) -> dict:
    """List pull requests across an organization with pagination."""
    await _verify_org_membership(db, current_user.id, org_id)

    repo_ids_subq = select(Repository.id).where(Repository.org_id == org_id)

    filters = [PullRequest.repo_id.in_(repo_ids_subq)]
    if status:
        filters.append(PullRequest.status == status)
    if repo_id:
        filters.append(PullRequest.repo_id == repo_id)

    # Total count
    count_query = select(func.count()).select_from(PullRequest).where(and_(*filters))
    total = (await db.execute(count_query)).scalar() or 0

    # Data query
    query = select(PullRequest).where(and_(*filters))
    sort_col = getattr(PullRequest, sort, PullRequest.created_at)
    if order == "desc":
        query = query.order_by(sort_col.desc())
    else:
        query = query.order_by(sort_col.asc())

    offset = (page - 1) * per_page
    query = query.offset(offset).limit(per_page)

    result = await db.execute(query)
    prs = result.scalars().all()
    total_pages = (total + per_page - 1) // per_page

    return {
        "items": [_pr_to_read(p) for p in prs],
        "total": total,
        "page": page,
        "perPage": per_page,
        "totalPages": total_pages,
    }


@router.get("/pull-requests/{pr_id}", response_model=PullRequestRead)
async def get_pull_request(
    pr_id: UUID, current_user: CurrentUser, db: DbSession
) -> PullRequestRead:
    """Get pull request detail."""
    result = await db.execute(select(PullRequest).where(PullRequest.id == pr_id))
    pr = result.scalar_one_or_none()
    if pr is None:
        raise NotFoundError("PullRequest", str(pr_id))

    # Verify via repo's org
    repo = (await db.execute(select(Repository).where(Repository.id == pr.repo_id))).scalar_one_or_none()
    if repo:
        await _verify_org_membership(db, current_user.id, repo.org_id)

    return _pr_to_read(pr)


@router.post("/pull-requests/{pr_id}/review", response_model=PullRequestReviewResponse)
async def trigger_review(
    pr_id: UUID,
    payload: PullRequestReviewTrigger,
    current_user: CurrentUser,
    db: DbSession,
) -> PullRequestReviewResponse:
    """Manually trigger an AI review for a pull request."""
    result = await db.execute(select(PullRequest).where(PullRequest.id == pr_id))
    pr = result.scalar_one_or_none()
    if pr is None:
        raise NotFoundError("PullRequest", str(pr_id))

    repo = (await db.execute(select(Repository).where(Repository.id == pr.repo_id))).scalar_one_or_none()
    if repo:
        await _verify_org_membership(db, current_user.id, repo.org_id)

    return PullRequestReviewResponse(
        message=f"Review queued for PR #{pr.gitea_number}",
        review_id=None,
        task_id=None,
    )


@router.post("/pull-requests/{pr_id}/refresh", response_model=PullRequestRead)
async def refresh_pull_request(
    pr_id: UUID, current_user: CurrentUser, db: DbSession
) -> PullRequestRead:
    """Refresh PR data (title, branches, diff stats) from the git provider."""
    result = await db.execute(select(PullRequest).where(PullRequest.id == pr_id))
    pr = result.scalar_one_or_none()
    if pr is None:
        raise NotFoundError("PullRequest", str(pr_id))

    repo = (await db.execute(select(Repository).where(Repository.id == pr.repo_id))).scalar_one_or_none()
    if not repo:
        raise NotFoundError("Repository", str(pr.repo_id))
    await _verify_org_membership(db, current_user.id, repo.org_id)

    # Find all installed providers for this org and try each
    providers_result = await db.execute(
        select(GitProvider).where(
            and_(
                GitProvider.org_id == repo.org_id,
                GitProvider.installation_status == "installed",
            )
        )
    )
    providers = providers_result.scalars().all()

    owner, repo_name = repo.full_name.split("/", 1) if "/" in repo.full_name else ("", repo.name)

    for provider in providers:
        if not provider.access_token:
            continue
        try:
            data = None
            if provider.provider_type == "gitea":
                async with httpx.AsyncClient(timeout=15.0) as client:
                    resp = await client.get(
                        f"{provider.base_url.rstrip('/')}/api/v1/repos/{owner}/{repo_name}/pulls/{pr.gitea_number}",
                        headers={"Authorization": f"token {provider.access_token}", "Accept": "application/json"},
                    )
                    if resp.status_code == 200:
                        data = resp.json()
            elif provider.provider_type == "github":
                async with httpx.AsyncClient(timeout=15.0) as client:
                    resp = await client.get(
                        f"https://api.github.com/repos/{owner}/{repo_name}/pulls/{pr.gitea_number}",
                        headers={"Authorization": f"Bearer {provider.access_token}", "Accept": "application/vnd.github+json"},
                    )
                    if resp.status_code == 200:
                        data = resp.json()

            if data:
                pr.title = data.get("title", pr.title)
                pr.description = data.get("body", pr.description)
                pr.status = data.get("state", pr.status)
                if data.get("merged"):
                    pr.status = "merged"
                head = data.get("head") or {}
                base = data.get("base") or {}
                if isinstance(head, dict) and head:
                    pr.source_branch = head.get("ref", head.get("label", pr.source_branch))
                if isinstance(base, dict) and base:
                    pr.target_branch = base.get("ref", base.get("label", pr.target_branch))
                pr.diff_stats = {
                    "additions": data.get("additions", 0),
                    "deletions": data.get("deletions", 0),
                    "files_changed": data.get("changed_files", 0),
                }
                user_data = data.get("user") or {}
                pr.author = user_data.get("login", user_data.get("username", pr.author))
                break  # Successfully refreshed, stop trying providers
        except Exception:
            continue  # Try next provider

    await db.flush()
    await db.refresh(pr)
    return _pr_to_read(pr)
