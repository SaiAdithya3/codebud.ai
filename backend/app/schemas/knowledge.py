"""Pydantic schemas for the knowledge graph API."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel

from app.schemas import CAMEL_CONFIG


class KnowledgeNodeRead(BaseModel):
    """Response schema for a single knowledge graph node."""

    model_config = CAMEL_CONFIG

    id: UUID
    org_id: UUID
    repo_id: UUID | None = None
    parent_id: UUID | None = None
    node_type: str
    path: str
    name: str
    summary: str | None = None
    entities: dict | None = None
    dependencies: dict | None = None
    cross_repo_deps: dict | None = None
    content_hash: str | None = None
    is_stale: bool = False
    depth: int = 0
    child_count: int = 0
    language: str | None = None
    line_count: int | None = None
    created_at: datetime
    updated_at: datetime


class KnowledgeNodeBrief(BaseModel):
    """Compact summary of a knowledge node (for tree views)."""

    model_config = CAMEL_CONFIG

    id: UUID
    node_type: str
    path: str
    name: str
    summary: str | None = None
    child_count: int = 0
    language: str | None = None
    depth: int = 0


class KnowledgeTreeResponse(BaseModel):
    """Hierarchical tree of knowledge nodes."""

    model_config = CAMEL_CONFIG

    root: KnowledgeNodeRead
    children: list[KnowledgeNodeBrief] = []
    total_nodes: int = 0


class KnowledgeImpactResponse(BaseModel):
    """Response for PR impact analysis."""

    model_config = CAMEL_CONFIG

    changed_files: list[KnowledgeNodeBrief] = []
    affected_files: list[AffectedFileRead] = []
    cross_repo_impacts: list[CrossRepoImpactRead] = []
    folder_context: str = ""
    repo_context: str = ""
    org_context: str = ""
    blast_radius_summary: str = ""
    overall_risk: str = "low"


class AffectedFileRead(BaseModel):
    """A file affected by a PR change."""

    model_config = CAMEL_CONFIG

    path: str
    reason: str = ""
    risk: str = "medium"
    summary: str | None = None


class CrossRepoImpactRead(BaseModel):
    """A cross-repo impact from a PR change."""

    model_config = CAMEL_CONFIG

    repo: str
    repo_id: str
    file: str
    summary: str = ""
    reason: str = ""
    risk: str = "high"


class IndexRepositoryRequest(BaseModel):
    """Request to index a repository into the knowledge graph."""

    model_config = CAMEL_CONFIG

    full_reindex: bool = False


class IndexRepositoryResponse(BaseModel):
    """Response after indexing a repository."""

    model_config = CAMEL_CONFIG

    nodes_created: int
    repo_id: UUID
    status: str = "completed"


class IndexOrgRequest(BaseModel):
    """Request to index the org-level knowledge node."""

    model_config = CAMEL_CONFIG


class IndexOrgResponse(BaseModel):
    """Response after indexing the org."""

    model_config = CAMEL_CONFIG

    status: str = "completed"
    summary: str | None = None


class FactorScoreRead(BaseModel):
    """Score for a single scoring factor."""

    model_config = CAMEL_CONFIG

    name: str
    score: float
    weight: float
    details: str = ""


class RepoScoreResponse(BaseModel):
    """Repository health score response."""

    model_config = CAMEL_CONFIG

    repo_id: UUID
    overall_score: float
    rating: str
    factors: list[FactorScoreRead] = []
    total_files: int = 0
    total_entities: int = 0


# Fix forward reference — AffectedFileRead is used before definition in
# KnowledgeImpactResponse, but Python handles this fine at class level
# since both are in the same module.  We call model_rebuild to ensure
# Pydantic resolves the forward refs.
KnowledgeImpactResponse.model_rebuild()
