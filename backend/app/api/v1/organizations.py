"""Organization management routes."""

import logging
from uuid import UUID

from fastapi import APIRouter, Query
from sqlalchemy import select, and_

from app.api.deps import CurrentUser, DbSession
from app.config import settings
from app.core.exceptions import AuthorizationError, NotFoundError
from app.models.git_provider import GitProvider
from app.models.organization import OrgMember, Organization
from app.models.repository import Repository
from app.schemas.organization import (
    OrganizationRead,
    OrganizationSettingsUpdate,
    OrganizationSyncResponse,
)
from app.services.gitea import GiteaClient

logger = logging.getLogger(__name__)

router = APIRouter()


async def _verify_membership(db, user_id: UUID, org_id: UUID) -> OrgMember:
    """Verify the user is a member of the organization and return the membership."""
    result = await db.execute(
        select(OrgMember).where(
            and_(OrgMember.user_id == user_id, OrgMember.org_id == org_id)
        )
    )
    membership = result.scalar_one_or_none()
    if membership is None:
        raise AuthorizationError("You are not a member of this organization")
    return membership


@router.get("", response_model=list[OrganizationRead])
async def list_organizations(current_user: CurrentUser, db: DbSession) -> list[OrganizationRead]:
    """List all organizations the current user belongs to.

    If no organizations exist in DB for this user, fetch from Gitea API,
    store them, and create OrgMember records.

    Args:
        current_user: The authenticated user.
        db: Database session.

    Returns:
        List of organizations.
    """
    # Check for existing memberships
    result = await db.execute(
        select(Organization)
        .join(OrgMember, OrgMember.org_id == Organization.id)
        .where(OrgMember.user_id == current_user.id)
    )
    orgs = result.scalars().all()

    if orgs:
        return [OrganizationRead.model_validate(org) for org in orgs]

    # No orgs in DB yet: fetch from Gitea
    gitea_url = current_user.gitea_url or settings.gitea_url
    gitea = GiteaClient(base_url=gitea_url, access_token=current_user.access_token)
    gitea_orgs = await gitea.list_user_orgs()

    created_orgs: list[Organization] = []
    for go in gitea_orgs:
        # Check if org already exists (from another user)
        existing_result = await db.execute(
            select(Organization).where(Organization.gitea_id == go["id"])
        )
        org = existing_result.scalar_one_or_none()

        if org is None:
            org = Organization(
                gitea_id=go["id"],
                name=go.get("username", go.get("name", "")),
                description=go.get("description"),
                avatar_url=go.get("avatar_url"),
            )
            db.add(org)
            await db.flush()
            await db.refresh(org)

        # Create membership if it doesn't exist
        mem_result = await db.execute(
            select(OrgMember).where(
                and_(OrgMember.org_id == org.id, OrgMember.user_id == current_user.id)
            )
        )
        if mem_result.scalar_one_or_none() is None:
            member = OrgMember(
                org_id=org.id,
                user_id=current_user.id,
                role="member",
            )
            db.add(member)

        created_orgs.append(org)

    await db.flush()
    return [OrganizationRead.model_validate(org) for org in created_orgs]


@router.get("/{org_id}", response_model=OrganizationRead)
async def get_organization(
    org_id: UUID, current_user: CurrentUser, db: DbSession
) -> OrganizationRead:
    """Get details of a specific organization.

    Args:
        org_id: The organization UUID.
        current_user: The authenticated user.
        db: Database session.

    Returns:
        Organization details.
    """
    await _verify_membership(db, current_user.id, org_id)

    result = await db.execute(select(Organization).where(Organization.id == org_id))
    org = result.scalar_one_or_none()
    if org is None:
        raise NotFoundError("Organization", str(org_id))

    return OrganizationRead.model_validate(org)


@router.put("/{org_id}/settings", response_model=OrganizationRead)
async def update_organization_settings(
    org_id: UUID,
    payload: OrganizationSettingsUpdate,
    current_user: CurrentUser,
    db: DbSession,
) -> OrganizationRead:
    """Update organization settings (AI configuration, defaults, etc.).

    Args:
        org_id: The organization UUID.
        payload: The settings update payload.
        current_user: The authenticated user (must be admin).
        db: Database session.

    Returns:
        Updated organization.
    """
    membership = await _verify_membership(db, current_user.id, org_id)
    if membership.role not in ("admin", "owner"):
        raise AuthorizationError("Only admins can update organization settings")

    result = await db.execute(select(Organization).where(Organization.id == org_id))
    org = result.scalar_one_or_none()
    if org is None:
        raise NotFoundError("Organization", str(org_id))

    org.settings = payload.settings
    await db.flush()
    await db.refresh(org)

    return OrganizationRead.model_validate(org)


@router.post("/{org_id}/sync", response_model=OrganizationSyncResponse)
async def sync_organization(
    org_id: UUID,
    current_user: CurrentUser,
    db: DbSession,
    provider_id: UUID | None = Query(default=None, description="Git provider ID to sync from"),
) -> OrganizationSyncResponse:
    """Trigger a repository sync for this organization.

    If provider_id is given, syncs from that specific git provider.
    Otherwise falls back to the user's Gitea credentials (legacy behavior).

    Args:
        org_id: The organization UUID.
        current_user: The authenticated user.
        db: Database session.
        provider_id: Optional git provider UUID to sync from.

    Returns:
        Sync status with count of repos synced.
    """
    await _verify_membership(db, current_user.id, org_id)

    result = await db.execute(select(Organization).where(Organization.id == org_id))
    org = result.scalar_one_or_none()
    if org is None:
        raise NotFoundError("Organization", str(org_id))

    # Determine which provider to use
    if provider_id is not None:
        provider_result = await db.execute(
            select(GitProvider).where(
                and_(GitProvider.id == provider_id, GitProvider.org_id == org_id)
            )
        )
        provider = provider_result.scalar_one_or_none()
        if provider is None:
            raise NotFoundError("GitProvider", str(provider_id))

        gitea_url = provider.base_url
        access_token = provider.access_token
    else:
        # Legacy fallback: use user's stored credentials
        gitea_url = current_user.gitea_url or ""
        access_token = current_user.access_token
        if not gitea_url:
            raise NotFoundError(
                "GitProvider",
                "No provider_id specified and no legacy Gitea URL configured",
            )

    gitea = GiteaClient(base_url=gitea_url, access_token=access_token)

    # Fetch repos from Gitea
    gitea_repos = await gitea.list_org_repos(org.name)

    synced_count = 0
    for gr in gitea_repos:
        # Check if repo already exists
        repo_result = await db.execute(
            select(Repository).where(
                and_(Repository.gitea_id == gr["id"], Repository.org_id == org.id)
            )
        )
        repo = repo_result.scalar_one_or_none()

        if repo is None:
            repo = Repository(
                org_id=org.id,
                gitea_id=gr["id"],
                name=gr["name"],
                full_name=gr["full_name"],
                description=gr.get("description"),
                default_branch=gr.get("default_branch", "main"),
                language=gr.get("language"),
                clone_url=gr.get("clone_url"),
                is_private=gr.get("private", False),
                is_archived=gr.get("archived", False),
            )
            db.add(repo)
        else:
            repo.name = gr["name"]
            repo.full_name = gr["full_name"]
            repo.description = gr.get("description")
            repo.default_branch = gr.get("default_branch", "main")
            repo.language = gr.get("language")
            repo.clone_url = gr.get("clone_url")
            repo.is_private = gr.get("private", False)
            repo.is_archived = gr.get("archived", False)

        synced_count += 1

    await db.flush()

    # Register webhook on the org for PR and repo events
    webhook_url = f"{settings.backend_url}/api/v1/webhooks/gitea"
    webhook_secret = settings.gitea_webhook_secret
    if provider_id is not None and provider is not None and provider.webhook_secret:
        webhook_secret = provider.webhook_secret

    try:
        await gitea.create_org_webhook(
            org_name=org.name,
            target_url=webhook_url,
            secret=webhook_secret,
            events=["pull_request", "repository"],
        )
        logger.info("Registered org webhook for %s", org.name)
    except Exception as exc:
        # Webhook creation might fail if it already exists; log and continue
        logger.warning("Failed to create org webhook for %s: %s", org.name, exc)

    return OrganizationSyncResponse(
        message=f"Synced {synced_count} repositories for {org.name}",
    )
