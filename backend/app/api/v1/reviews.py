"""Review routes."""

from uuid import UUID

from fastapi import APIRouter, Query
from sqlalchemy import select

from app.api.deps import CurrentUser, DbSession
from app.core.exceptions import NotFoundError
from app.models.pull_request import PullRequest
from app.models.review import Review, ReviewFinding
from app.schemas.review import ReviewDetailRead, ReviewFindingRead, ReviewRead

router = APIRouter()


@router.get(
    "/pull-requests/{pr_id}/reviews",
    response_model=list[ReviewRead],
)
async def list_reviews(
    pr_id: UUID, current_user: CurrentUser, db: DbSession
) -> list[ReviewRead]:
    """List all reviews for a pull request."""
    result = await db.execute(
        select(Review).where(Review.pr_id == pr_id).order_by(Review.created_at.desc())
    )
    reviews = result.scalars().all()
    return [ReviewRead.model_validate(r) for r in reviews]


@router.get(
    "/pull-requests/{pr_id}/reviews/{review_id}",
    response_model=ReviewDetailRead,
)
async def get_review(
    pr_id: UUID, review_id: UUID, current_user: CurrentUser, db: DbSession
) -> ReviewDetailRead:
    """Get a full review with findings."""
    result = await db.execute(
        select(Review).where(Review.id == review_id, Review.pr_id == pr_id)
    )
    review = result.scalar_one_or_none()
    if review is None:
        raise NotFoundError("Review", str(review_id))

    findings_result = await db.execute(
        select(ReviewFinding).where(ReviewFinding.review_id == review_id)
    )
    findings = findings_result.scalars().all()

    review_data = ReviewRead.model_validate(review)
    return ReviewDetailRead(
        **review_data.model_dump(),
        findings=[ReviewFindingRead.model_validate(f) for f in findings],
    )


@router.get(
    "/pull-requests/{pr_id}/reviews/{review_id}/findings",
    response_model=list[ReviewFindingRead],
)
async def list_findings(
    pr_id: UUID,
    review_id: UUID,
    current_user: CurrentUser,
    db: DbSession,
    severity: str | None = Query(None),
    agent_type: str | None = Query(None),
    page: int = Query(1, ge=1),
    per_page: int = Query(20, ge=1, le=100),
) -> list[ReviewFindingRead]:
    """List findings for a review (paginated, filterable)."""
    query = select(ReviewFinding).where(ReviewFinding.review_id == review_id)

    if severity:
        query = query.where(ReviewFinding.severity == severity)
    if agent_type:
        query = query.where(ReviewFinding.agent_type == agent_type)

    offset = (page - 1) * per_page
    query = query.offset(offset).limit(per_page)

    result = await db.execute(query)
    findings = result.scalars().all()
    return [ReviewFindingRead.model_validate(f) for f in findings]
