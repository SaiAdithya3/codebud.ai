"""Policy management routes — organization and repository level."""

from uuid import UUID

from fastapi import APIRouter, Query
from pydantic import BaseModel
from sqlalchemy import select, and_, or_

from app.api.deps import CurrentUser, DbSession
from app.core.exceptions import NotFoundError, AuthorizationError
from app.models.organization import OrgMember
from app.models.policy import Policy
from app.models.repository import Repository
from app.schemas import CAMEL_CONFIG


class PolicyRead(BaseModel):
    """Schema for reading policy data."""

    model_config = CAMEL_CONFIG

    id: UUID
    org_id: UUID
    repo_id: UUID | None = None
    scope: str
    name: str
    description: str | None = None
    rules: dict | None = None
    is_active: bool
    severity: str


class PolicyCreate(BaseModel):
    """Schema for creating a new policy."""

    repo_id: UUID | None = None
    scope: str = "organization"  # "organization" or "repository"
    name: str
    description: str | None = None
    rules: dict | None = None
    is_active: bool = True
    severity: str = "warning"


class PolicyUpdate(BaseModel):
    """Schema for updating an existing policy."""

    name: str | None = None
    description: str | None = None
    rules: dict | None = None
    is_active: bool | None = None
    severity: str | None = None


router = APIRouter()


async def _verify_org_membership(db, user_id: UUID, org_id: UUID):
    result = await db.execute(
        select(OrgMember).where(
            and_(OrgMember.user_id == user_id, OrgMember.org_id == org_id)
        )
    )
    if result.scalar_one_or_none() is None:
        raise AuthorizationError("You are not a member of this organization")


@router.get(
    "/organizations/{org_id}/policies",
    response_model=list[PolicyRead],
)
async def list_policies(
    org_id: UUID,
    current_user: CurrentUser,
    db: DbSession,
    repo_id: UUID | None = Query(None, description="Filter by repository"),
    scope: str | None = Query(None, description="Filter by scope: organization or repository"),
) -> list[PolicyRead]:
    """List policies for an organization, optionally filtered by repo or scope."""
    await _verify_org_membership(db, current_user.id, org_id)

    query = select(Policy).where(Policy.org_id == org_id)
    if repo_id:
        # Show org-level + this repo's policies
        query = query.where(or_(Policy.repo_id == repo_id, Policy.repo_id.is_(None)))
    if scope:
        query = query.where(Policy.scope == scope)
    query = query.order_by(Policy.scope, Policy.name)

    result = await db.execute(query)
    return [PolicyRead.model_validate(p) for p in result.scalars().all()]


@router.post(
    "/organizations/{org_id}/policies",
    response_model=PolicyRead,
    status_code=201,
)
async def create_policy(
    org_id: UUID,
    payload: PolicyCreate,
    current_user: CurrentUser,
    db: DbSession,
) -> PolicyRead:
    """Create a new policy for an organization or repository."""
    await _verify_org_membership(db, current_user.id, org_id)

    # Validate repo belongs to org if repo-scoped
    if payload.scope == "repository":
        if not payload.repo_id:
            raise AuthorizationError("repo_id is required for repository-scoped policies")
        result = await db.execute(
            select(Repository).where(
                and_(Repository.id == payload.repo_id, Repository.org_id == org_id)
            )
        )
        if result.scalar_one_or_none() is None:
            raise NotFoundError("Repository", str(payload.repo_id))

    policy = Policy(
        org_id=org_id,
        repo_id=payload.repo_id if payload.scope == "repository" else None,
        scope=payload.scope,
        name=payload.name,
        description=payload.description,
        rules=payload.rules,
        is_active=payload.is_active,
        severity=payload.severity,
    )
    db.add(policy)
    await db.flush()
    await db.refresh(policy)
    return PolicyRead.model_validate(policy)


@router.put("/policies/{policy_id}", response_model=PolicyRead)
async def update_policy(
    policy_id: UUID,
    payload: PolicyUpdate,
    current_user: CurrentUser,
    db: DbSession,
) -> PolicyRead:
    """Update an existing policy."""
    result = await db.execute(select(Policy).where(Policy.id == policy_id))
    policy = result.scalar_one_or_none()
    if policy is None:
        raise NotFoundError("Policy", str(policy_id))
    await _verify_org_membership(db, current_user.id, policy.org_id)

    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(policy, field, value)
    await db.flush()
    await db.refresh(policy)
    return PolicyRead.model_validate(policy)


@router.delete("/policies/{policy_id}", status_code=204)
async def delete_policy(
    policy_id: UUID, current_user: CurrentUser, db: DbSession
) -> None:
    """Delete a policy."""
    result = await db.execute(select(Policy).where(Policy.id == policy_id))
    policy = result.scalar_one_or_none()
    if policy is None:
        raise NotFoundError("Policy", str(policy_id))
    await _verify_org_membership(db, current_user.id, policy.org_id)
    await db.delete(policy)
    await db.flush()
