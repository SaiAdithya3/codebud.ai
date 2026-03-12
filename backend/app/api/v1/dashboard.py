"""Dashboard and analytics routes."""

from uuid import UUID

from fastapi import APIRouter, Query
from pydantic import BaseModel
from sqlalchemy import select, func, and_

from app.schemas import CAMEL_CONFIG

from app.api.deps import CurrentUser, DbSession
from app.core.exceptions import AuthorizationError
from app.models.organization import OrgMember
from app.models.repository import Repository
from app.models.pull_request import PullRequest

router = APIRouter()


async def _verify_org_membership(db, user_id: UUID, org_id: UUID):
    result = await db.execute(
        select(OrgMember).where(
            and_(OrgMember.user_id == user_id, OrgMember.org_id == org_id)
        )
    )
    if result.scalar_one_or_none() is None:
        raise AuthorizationError("You are not a member of this organization")


class DashboardSummary(BaseModel):
    """Dashboard summary response."""

    model_config = CAMEL_CONFIG

    total_repositories: int = 0
    total_pull_requests: int = 0
    pending_reviews: int = 0
    avg_review_score: float = 0.0
    security_issues: int = 0
    recent_activity: list[dict] = []


class AnalyticsData(BaseModel):
    """Analytics data response."""

    period: str
    period_start: str
    total_prs: int
    total_reviews: int
    avg_review_score: float | None
    findings_by_severity: dict | None
    findings_by_agent: dict | None
    total_tokens: int
    total_cost: float


class SecurityOverview(BaseModel):
    """Security findings summary."""

    critical_count: int
    high_count: int
    medium_count: int
    low_count: int
    top_categories: list[dict]
    trend: list[dict]


class CostBreakdown(BaseModel):
    """AI token usage and cost breakdown."""

    total_tokens: int
    total_cost: float
    by_provider: dict
    by_agent: dict
    trend: list[dict]


@router.get("/organizations/{org_id}/dashboard", response_model=DashboardSummary)
async def get_dashboard(
    org_id: UUID, current_user: CurrentUser, db: DbSession
) -> DashboardSummary:
    """Get dashboard summary for an organization."""
    await _verify_org_membership(db, current_user.id, org_id)

    # Count repos
    repo_count = (await db.execute(
        select(func.count(Repository.id)).where(Repository.org_id == org_id)
    )).scalar() or 0

    # Count open PRs
    pr_count = 0
    pending_reviews = 0
    try:
        repo_ids_subq = select(Repository.id).where(Repository.org_id == org_id)
        pr_count = (await db.execute(
            select(func.count(PullRequest.id)).where(
                and_(PullRequest.repo_id.in_(repo_ids_subq), PullRequest.status == "open")
            )
        )).scalar() or 0
    except Exception:
        pass

    return DashboardSummary(
        total_repositories=repo_count,
        total_pull_requests=pr_count,
        pending_reviews=pending_reviews,
        avg_review_score=0.0,
        security_issues=0,
        recent_activity=[],
    )


@router.get("/organizations/{org_id}/analytics", response_model=list[AnalyticsData])
async def get_analytics(
    org_id: UUID,
    current_user: CurrentUser,
    db: DbSession,
    period: str = Query("weekly", pattern="^(daily|weekly|monthly)$"),
) -> list[AnalyticsData]:
    """Get analytics data for an organization."""
    await _verify_org_membership(db, current_user.id, org_id)
    return []


@router.get("/organizations/{org_id}/security/overview", response_model=SecurityOverview)
async def get_security_overview(
    org_id: UUID, current_user: CurrentUser, db: DbSession
) -> SecurityOverview:
    """Get security findings summary."""
    await _verify_org_membership(db, current_user.id, org_id)
    return SecurityOverview(
        critical_count=0, high_count=0, medium_count=0, low_count=0,
        top_categories=[], trend=[],
    )


@router.get("/organizations/{org_id}/cost", response_model=CostBreakdown)
async def get_cost_breakdown(
    org_id: UUID, current_user: CurrentUser, db: DbSession
) -> CostBreakdown:
    """Get AI token usage and cost breakdown."""
    await _verify_org_membership(db, current_user.id, org_id)
    return CostBreakdown(
        total_tokens=0, total_cost=0.0,
        by_provider={}, by_agent={}, trend=[],
    )
