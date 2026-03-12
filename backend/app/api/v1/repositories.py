"""Repository management and code intelligence routes."""

import asyncio
import logging
from uuid import UUID

from fastapi import APIRouter, Query
from sqlalchemy import select, func, and_
from app.api.deps import CurrentUser, DbSession
from app.config import settings
from app.core.exceptions import NotFoundError, AuthorizationError
from app.models.git_provider import GitProvider
from app.models.organization import OrgMember
from app.models.repo_dependency import RepoDependency
from app.models.repository import Repository
from app.schemas.repository import (
    BlastRadiusResponse,
    CodeEntityRead,
    DependencyGraphResponse,
    RepoDependencyEdge,
    RepoGraphNode,
    RepoGraphResponse,
    RepositoryIndexResponse,
    RepositoryRead,
)
from app.services.analysis_status import AnalysisRun, get_run, is_running, start_run

logger = logging.getLogger(__name__)

router = APIRouter()


async def _verify_org_membership(db, user_id: UUID, org_id: UUID):
    result = await db.execute(
        select(OrgMember).where(
            and_(OrgMember.user_id == user_id, OrgMember.org_id == org_id)
        )
    )
    if result.scalar_one_or_none() is None:
        raise AuthorizationError("You are not a member of this organization")


@router.get("/organizations/{org_id}/repositories")
async def list_repositories(
    org_id: UUID,
    current_user: CurrentUser,
    db: DbSession,
    page: int = Query(1, ge=1),
    per_page: int = Query(20, ge=1, le=100),
    sort: str = Query("name"),
    order: str = Query("asc"),
    search: str | None = Query(None),
    language: str | None = Query(None),
) -> dict:
    """List repositories for an organization with pagination."""
    await _verify_org_membership(db, current_user.id, org_id)

    base_filter = Repository.org_id == org_id
    filters = [base_filter]

    if search:
        filters.append(
            Repository.name.ilike(f"%{search}%")
            | Repository.full_name.ilike(f"%{search}%")
        )
    if language:
        filters.append(Repository.language == language)

    # Total count
    count_query = select(func.count()).select_from(Repository).where(and_(*filters))
    total = (await db.execute(count_query)).scalar() or 0

    # Data query
    query = select(Repository).where(and_(*filters))
    sort_col = getattr(Repository, sort, Repository.name)
    if order == "desc":
        query = query.order_by(sort_col.desc())
    else:
        query = query.order_by(sort_col.asc())

    offset = (page - 1) * per_page
    query = query.offset(offset).limit(per_page)

    result = await db.execute(query)
    repos = result.scalars().all()
    total_pages = (total + per_page - 1) // per_page

    return {
        "items": [RepositoryRead.model_validate(r) for r in repos],
        "total": total,
        "page": page,
        "perPage": per_page,
        "totalPages": total_pages,
    }


@router.get("/repositories/{repo_id}", response_model=RepositoryRead)
async def get_repository(
    repo_id: UUID, current_user: CurrentUser, db: DbSession
) -> RepositoryRead:
    """Get detailed information about a specific repository."""
    result = await db.execute(select(Repository).where(Repository.id == repo_id))
    repo = result.scalar_one_or_none()
    if repo is None:
        raise NotFoundError("Repository", str(repo_id))
    await _verify_org_membership(db, current_user.id, repo.org_id)
    return RepositoryRead.model_validate(repo)


@router.post("/repositories/{repo_id}/index", response_model=RepositoryIndexResponse)
async def trigger_index(
    repo_id: UUID, current_user: CurrentUser, db: DbSession
) -> RepositoryIndexResponse:
    """Trigger re-indexing of a repository."""
    result = await db.execute(select(Repository).where(Repository.id == repo_id))
    repo = result.scalar_one_or_none()
    if repo is None:
        raise NotFoundError("Repository", str(repo_id))
    await _verify_org_membership(db, current_user.id, repo.org_id)

    repo.index_status = "queued"
    await db.flush()

    return RepositoryIndexResponse(
        message=f"Indexing queued for {repo.full_name}",
        task_id=None,
    )


@router.get(
    "/repositories/{repo_id}/entities",
    response_model=list[CodeEntityRead],
)
async def list_code_entities(
    repo_id: UUID,
    current_user: CurrentUser,
    db: DbSession,
    entity_type: str | None = Query(None),
    file_path: str | None = Query(None),
    page: int = Query(1, ge=1),
    per_page: int = Query(20, ge=1, le=100),
) -> list[CodeEntityRead]:
    """List code entities for a repository (paginated, filterable)."""
    result = await db.execute(select(Repository).where(Repository.id == repo_id))
    repo = result.scalar_one_or_none()
    if repo is None:
        raise NotFoundError("Repository", str(repo_id))
    await _verify_org_membership(db, current_user.id, repo.org_id)

    # Stub — code entities are populated by the indexer
    return []


@router.get(
    "/repositories/{repo_id}/graph",
    response_model=DependencyGraphResponse,
)
async def get_dependency_graph(
    repo_id: UUID, current_user: CurrentUser, db: DbSession
) -> DependencyGraphResponse:
    """Get the dependency graph (nodes and edges) for a repository."""
    result = await db.execute(select(Repository).where(Repository.id == repo_id))
    repo = result.scalar_one_or_none()
    if repo is None:
        raise NotFoundError("Repository", str(repo_id))
    await _verify_org_membership(db, current_user.id, repo.org_id)

    return DependencyGraphResponse(nodes=[], edges=[])


@router.get(
    "/repositories/{repo_id}/graph/blast-radius",
    response_model=BlastRadiusResponse,
)
async def get_blast_radius(
    repo_id: UUID,
    current_user: CurrentUser,
    db: DbSession,
    entity_ids: list[UUID] = Query(...),
) -> BlastRadiusResponse:
    """Get the blast radius for given entity IDs."""
    result = await db.execute(select(Repository).where(Repository.id == repo_id))
    repo = result.scalar_one_or_none()
    if repo is None:
        raise NotFoundError("Repository", str(repo_id))
    await _verify_org_membership(db, current_user.id, repo.org_id)

    return BlastRadiusResponse(
        entity_ids=entity_ids,
        affected_nodes=[],
        affected_edges=[],
        impact_score=0.0,
    )


async def _run_analysis_background(
    org_id: UUID, base_url: str, access_token: str, provider_type: str, run: AnalysisRun
) -> None:
    """Run dependency analysis in a background task with its own DB session."""
    from app.database import async_session_factory
    from app.services.dependency_agent import run_dependency_analysis

    try:
        async with async_session_factory() as db:
            async with db.begin():
                result = await run_dependency_analysis(
                    db, org_id, base_url, access_token,
                    provider_type=provider_type, run=run,
                )
                run.complete(result)
    except Exception as e:
        logger.exception("Background dependency analysis failed for org %s", org_id)
        run.fail(str(e))


@router.post(
    "/organizations/{org_id}/analyze-dependencies",
)
async def analyze_dependencies(
    org_id: UUID,
    current_user: CurrentUser,
    db: DbSession,
) -> dict:
    """Trigger AI-powered inter-repo dependency analysis (runs in background)."""
    await _verify_org_membership(db, current_user.id, org_id)

    # Check if already running
    if is_running(org_id):
        existing = get_run(org_id)
        return {
            "message": "Analysis already running",
            "status": existing.to_dict() if existing else {},
        }

    # Get the git provider for this org (optional — GitHub App doesn't require one)
    provider_result = await db.execute(
        select(GitProvider).where(
            and_(
                GitProvider.org_id == org_id,
                GitProvider.is_active.is_(True),
            )
        ).limit(1)
    )
    provider = provider_result.scalar_one_or_none()

    # Resolve provider type and access token.
    # GitHub App installation token always takes priority — it's more reliable than stored OAuth tokens.
    if settings.github_app_id and settings.github_app_private_key_path:
        from app.core.github_app import get_installation_token
        try:
            access_token = await get_installation_token(
                settings.github_app_id,
                settings.github_app_installation_id,
                settings.github_app_private_key_path,
            )
        except Exception as exc:
            return {"message": f"Failed to get GitHub App token: {exc}", "status": {}}
        provider_type = "github"
        base_url = "https://github.com"
    elif provider and provider.access_token:
        provider_type = provider.provider_type
        base_url = provider.base_url
        access_token = provider.access_token
    else:
        return {"message": "No git provider configured. Set GITHUB_APP_ID and GITHUB_APP_PRIVATE_KEY_PATH.", "status": {}}

    # Start tracked run and launch background task
    run = await start_run(org_id)

    asyncio.create_task(
        _run_analysis_background(org_id, base_url, access_token, provider_type, run)
    )

    return {
        "message": "Dependency analysis started",
        "status": run.to_dict(),
    }


@router.get("/organizations/{org_id}/analysis-status")
async def get_analysis_status(
    org_id: UUID,
    current_user: CurrentUser,
    db: DbSession,
) -> dict:
    """Get the current status of the dependency analysis bot."""
    await _verify_org_membership(db, current_user.id, org_id)

    run = get_run(org_id)
    if run is None:
        return {
            "status": "idle",
            "startedAt": None,
            "completedAt": None,
            "currentStep": None,
            "steps": [],
            "progress": {"current": 0, "total": 0},
            "result": None,
            "error": None,
        }
    return run.to_dict()


@router.get(
    "/organizations/{org_id}/repo-dependency-graph",
    response_model=RepoGraphResponse,
)
async def get_repo_dependency_graph(
    org_id: UUID,
    current_user: CurrentUser,
    db: DbSession,
) -> RepoGraphResponse:
    """Get the inter-repo dependency graph for an organization."""
    await _verify_org_membership(db, current_user.id, org_id)

    # Get all repos for this org (deduplicated by full_name)
    repos_result = await db.execute(
        select(Repository).where(Repository.org_id == org_id)
    )
    all_repos = repos_result.scalars().all()

    # Deduplicate: keep only one repo per full_name (most recently updated)
    seen_names: dict[str, Repository] = {}
    for r in all_repos:
        key = r.full_name.lower()
        if key not in seen_names or (r.updated_at and (not seen_names[key].updated_at or r.updated_at > seen_names[key].updated_at)):
            seen_names[key] = r
    repos = list(seen_names.values())

    # Get all dependencies for this org
    deps_result = await db.execute(
        select(RepoDependency).where(RepoDependency.org_id == org_id)
    )
    deps = deps_result.scalars().all()

    # Build a set of valid repo IDs for filtering edges
    valid_repo_ids = {r.id for r in repos}

    nodes = [
        RepoGraphNode(
            id=r.id,
            name=r.name,
            full_name=r.full_name,
            language=r.language,
            description=r.description,
        )
        for r in repos
    ]

    edges = [
        RepoDependencyEdge(
            id=d.id,
            source_repo_id=d.source_repo_id,
            target_repo_id=d.target_repo_id,
            dependency_type=d.dependency_type,
            evidence=d.evidence,
            description=d.description,
            confidence=d.confidence,
        )
        for d in deps
        if d.source_repo_id in valid_repo_ids and d.target_repo_id in valid_repo_ids
    ]

    return RepoGraphResponse(nodes=nodes, edges=edges)
