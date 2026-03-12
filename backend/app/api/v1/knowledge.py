"""Knowledge graph API endpoints."""

from __future__ import annotations

from pathlib import Path
from uuid import UUID

from fastapi import APIRouter, Query

from app.api.deps import CurrentUser, DbSession
from app.core.exceptions import NotFoundError
from app.models.knowledge import KnowledgeNode
from app.models.repository import Repository
from app.schemas.knowledge import (
    AffectedFileRead,
    CrossRepoImpactRead,
    FactorScoreRead,
    IndexOrgResponse,
    IndexRepositoryRequest,
    IndexRepositoryResponse,
    KnowledgeImpactResponse,
    KnowledgeNodeBrief,
    KnowledgeNodeRead,
    KnowledgeTreeResponse,
    RepoScoreResponse,
)

from sqlalchemy import func, select

router = APIRouter()


# ------------------------------------------------------------------
# Browse the knowledge graph
# ------------------------------------------------------------------


@router.get(
    "/organizations/{org_id}/knowledge",
    response_model=list[KnowledgeNodeBrief],
)
async def list_knowledge_nodes(
    org_id: UUID,
    current_user: CurrentUser,
    db: DbSession,
    node_type: str | None = Query(None, description="Filter by node type"),
    repo_id: UUID | None = Query(None, description="Filter by repository"),
) -> list[KnowledgeNodeBrief]:
    """List knowledge nodes for an organization.

    Optionally filter by node_type (file/folder/repo/org) and repo_id.
    """
    stmt = select(KnowledgeNode).where(KnowledgeNode.org_id == org_id)
    if node_type:
        stmt = stmt.where(KnowledgeNode.node_type == node_type)
    if repo_id:
        stmt = stmt.where(KnowledgeNode.repo_id == repo_id)
    stmt = stmt.order_by(KnowledgeNode.depth, KnowledgeNode.path).limit(500)

    result = await db.execute(stmt)
    nodes = result.scalars().all()
    return [KnowledgeNodeBrief.model_validate(n) for n in nodes]


@router.get(
    "/organizations/{org_id}/knowledge/{node_id}",
    response_model=KnowledgeNodeRead,
)
async def get_knowledge_node(
    org_id: UUID,
    node_id: UUID,
    current_user: CurrentUser,
    db: DbSession,
) -> KnowledgeNodeRead:
    """Get a single knowledge node by ID."""
    result = await db.execute(
        select(KnowledgeNode).where(
            KnowledgeNode.id == node_id,
            KnowledgeNode.org_id == org_id,
        )
    )
    node = result.scalar_one_or_none()
    if node is None:
        raise NotFoundError("KnowledgeNode", str(node_id))
    return KnowledgeNodeRead.model_validate(node)


@router.get(
    "/repositories/{repo_id}/knowledge/tree",
    response_model=KnowledgeTreeResponse,
)
async def get_knowledge_tree(
    repo_id: UUID,
    current_user: CurrentUser,
    db: DbSession,
) -> KnowledgeTreeResponse:
    """Get the knowledge tree for a repository.

    Returns the repo-level node as root, with direct children.
    """
    # Get repo node
    result = await db.execute(
        select(KnowledgeNode).where(
            KnowledgeNode.repo_id == repo_id,
            KnowledgeNode.node_type == "repo",
        )
    )
    root = result.scalar_one_or_none()
    if root is None:
        raise NotFoundError("KnowledgeNode", f"repo:{repo_id}")

    # Get all nodes for this repo
    result = await db.execute(
        select(KnowledgeNode)
        .where(KnowledgeNode.repo_id == repo_id)
        .order_by(KnowledgeNode.depth, KnowledgeNode.path)
    )
    all_nodes = result.scalars().all()

    # Count total
    count_result = await db.execute(
        select(func.count()).where(KnowledgeNode.repo_id == repo_id)
    )
    total = count_result.scalar() or 0

    children = [
        KnowledgeNodeBrief.model_validate(n)
        for n in all_nodes
        if n.id != root.id
    ]

    return KnowledgeTreeResponse(
        root=KnowledgeNodeRead.model_validate(root),
        children=children,
        total_nodes=total,
    )


@router.get(
    "/repositories/{repo_id}/knowledge/node",
    response_model=KnowledgeNodeRead | None,
)
async def get_node_by_path(
    repo_id: UUID,
    current_user: CurrentUser,
    db: DbSession,
    path: str = Query(..., description="File or folder path"),
) -> KnowledgeNodeRead | None:
    """Look up a knowledge node by its path within a repository."""
    result = await db.execute(
        select(KnowledgeNode).where(
            KnowledgeNode.repo_id == repo_id,
            KnowledgeNode.path == path,
        )
    )
    node = result.scalar_one_or_none()
    if node is None:
        return None
    return KnowledgeNodeRead.model_validate(node)


# ------------------------------------------------------------------
# Indexing
# ------------------------------------------------------------------


@router.post(
    "/repositories/{repo_id}/knowledge/index",
    response_model=IndexRepositoryResponse,
)
async def index_repository(
    repo_id: UUID,
    current_user: CurrentUser,
    db: DbSession,
    body: IndexRepositoryRequest | None = None,
) -> IndexRepositoryResponse:
    """Trigger knowledge graph indexing for a repository.

    Requires the repository to be cloned locally. Pass full_reindex=true
    to clear existing nodes and rebuild from scratch.
    """
    from app.services.knowledge_indexer import KnowledgeIndexer

    # Verify repo exists
    result = await db.execute(
        select(Repository).where(Repository.id == repo_id)
    )
    repo = result.scalar_one_or_none()
    if repo is None:
        raise NotFoundError("Repository", str(repo_id))

    # Determine repo path — use clone_url-based path or a standard location
    repo_path = Path(f"/tmp/codebud/repos/{repo.full_name}")
    if not repo_path.exists():
        raise NotFoundError(
            "Repository clone",
            f"No local clone found at {repo_path}. Clone the repo first.",
        )

    indexer = KnowledgeIndexer(db)
    full_reindex = body.full_reindex if body else False
    count = await indexer.index_repository(
        repo_id=repo_id,
        repo_path=repo_path,
        full_reindex=full_reindex,
    )

    return IndexRepositoryResponse(
        nodes_created=count,
        repo_id=repo_id,
        status="completed",
    )


@router.post(
    "/organizations/{org_id}/knowledge/index",
    response_model=IndexOrgResponse,
)
async def index_organization(
    org_id: UUID,
    current_user: CurrentUser,
    db: DbSession,
) -> IndexOrgResponse:
    """Create/update the org-level knowledge node.

    Aggregates all repo-level summaries into an org-level summary.
    """
    from app.services.knowledge_indexer import KnowledgeIndexer

    indexer = KnowledgeIndexer(db)
    node = await indexer.index_org(org_id)

    return IndexOrgResponse(
        status="completed" if node else "no_repos",
        summary=node.summary if node else None,
    )


# ------------------------------------------------------------------
# PR Impact Analysis
# ------------------------------------------------------------------


@router.get(
    "/pull-requests/{pr_id}/knowledge/impact",
    response_model=KnowledgeImpactResponse,
)
async def get_pr_impact(
    pr_id: UUID,
    current_user: CurrentUser,
    db: DbSession,
) -> KnowledgeImpactResponse:
    """Get the knowledge-based impact analysis for a pull request.

    Returns affected files, cross-repo impacts, and context from the
    knowledge graph.
    """
    from app.agents.knowledge import KnowledgeAgent
    from app.agents.base import ReviewContext
    from app.models.pull_request import PullRequest
    from app.services.diff_parser import DiffParser, ParsedDiff

    # Get the PR
    result = await db.execute(
        select(PullRequest).where(PullRequest.id == pr_id)
    )
    pr = result.scalar_one_or_none()
    if pr is None:
        raise NotFoundError("PullRequest", str(pr_id))

    # Get the repo
    result = await db.execute(
        select(Repository).where(Repository.id == pr.repo_id)
    )
    repo = result.scalar_one_or_none()
    if repo is None:
        raise NotFoundError("Repository", str(pr.repo_id))

    # Build diff from diff_stats if available
    diff = ParsedDiff()
    if pr.diff_stats and isinstance(pr.diff_stats, dict):
        # diff_stats may contain file-level info from the webhook
        files = pr.diff_stats.get("files", [])
        if files:
            from app.services.diff_parser import FileDiff

            for f in files:
                diff.files.append(
                    FileDiff(
                        file_path=f.get("filename", f.get("path", "")),
                        status=f.get("status", "modified"),
                        additions=f.get("additions", 0),
                        deletions=f.get("deletions", 0),
                    )
                )
            diff.total_files_changed = len(diff.files)
            diff.total_additions = sum(f.additions for f in diff.files)
            diff.total_deletions = sum(f.deletions for f in diff.files)

    # Build a minimal ReviewContext
    context = ReviewContext(pr=pr, diff=diff, repo=repo)

    # Run the knowledge agent
    agent = KnowledgeAgent(db)
    agent_result = await agent.analyze(context)

    # Extract the knowledge context from repo_context
    knowledge = context.repo_context.get("knowledge", {})

    return KnowledgeImpactResponse(
        changed_files=[
            KnowledgeNodeBrief(
                id=UUID(int=0),
                node_type="file",
                path=c["path"],
                name=c["path"].split("/")[-1] if "/" in c["path"] else c["path"],
                summary=c.get("summary"),
            )
            for c in knowledge.get("changed_file_summaries", [])
        ],
        affected_files=[
            AffectedFileRead(**af)
            for af in knowledge.get("affected_files", [])
        ],
        cross_repo_impacts=[
            CrossRepoImpactRead(**xr)
            for xr in knowledge.get("cross_repo_impacts", [])
        ],
        folder_context=knowledge.get("folder_context", ""),
        repo_context=knowledge.get("repo_context", ""),
        org_context=knowledge.get("org_context", ""),
        blast_radius_summary=knowledge.get("blast_radius_summary", ""),
        overall_risk=knowledge.get("overall_risk", "low"),
    )


# ------------------------------------------------------------------
# Repo Score
# ------------------------------------------------------------------


@router.get(
    "/repositories/{repo_id}/knowledge/score",
    response_model=RepoScoreResponse,
)
async def get_repo_score(
    repo_id: UUID,
    current_user: CurrentUser,
    db: DbSession,
) -> RepoScoreResponse:
    """Get the health score for a repository (0-10 scale).

    Scores the repo across 5 factors: dependency health, security &
    financial risk, code complexity, cross-repo impact, and documentation.
    All computed from DB data — no LLM cost.
    """
    from app.services.repo_scorer import RepoScorer

    # Verify repo exists
    result = await db.execute(
        select(Repository).where(Repository.id == repo_id)
    )
    repo = result.scalar_one_or_none()
    if repo is None:
        raise NotFoundError("Repository", str(repo_id))

    scorer = RepoScorer(db)
    score = await scorer.score_repository(repo_id)

    return RepoScoreResponse(
        repo_id=score.repo_id,
        overall_score=score.overall_score,
        rating=score.rating,
        factors=[
            FactorScoreRead(
                name=f.name,
                score=f.score,
                weight=f.weight,
                details=f.details,
            )
            for f in score.factors
        ],
        total_files=score.total_files,
        total_entities=score.total_entities,
    )
