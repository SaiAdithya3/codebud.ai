"""Pydantic schemas for Repository endpoints."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from app.schemas import CAMEL_CONFIG


class RepositoryRead(BaseModel):
    """Schema for reading repository data."""

    model_config = CAMEL_CONFIG

    id: UUID
    org_id: UUID
    gitea_id: int | None = None
    name: str
    full_name: str
    description: str | None = None
    default_branch: str
    language: str | None = None
    languages: dict | None = None
    is_private: bool
    is_archived: bool
    complexity_score: float | None = None
    importance_score: float | None = None
    index_status: str
    last_indexed_at: str | None = None
    created_at: datetime
    updated_at: datetime


class RepositoryIndexResponse(BaseModel):
    """Response schema for triggering a repository index."""

    message: str
    task_id: str | None = None


class CodeEntityRead(BaseModel):
    """Schema for reading a code entity."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    repo_id: UUID
    entity_type: str
    name: str
    qualified_name: str
    file_path: str
    start_line: int | None = None
    end_line: int | None = None
    language: str | None = None
    signature: str | None = None
    docstring: str | None = None
    complexity: int | None = None


class DependencyGraphNode(BaseModel):
    """A node in the dependency graph."""

    id: UUID
    name: str
    entity_type: str
    file_path: str


class DependencyGraphEdge(BaseModel):
    """An edge in the dependency graph."""

    source: UUID
    target: UUID
    dependency_type: str


class DependencyGraphResponse(BaseModel):
    """Response schema for the dependency graph endpoint."""

    nodes: list[DependencyGraphNode]
    edges: list[DependencyGraphEdge]


class BlastRadiusResponse(BaseModel):
    """Response schema for blast radius analysis."""

    entity_ids: list[UUID]
    affected_nodes: list[DependencyGraphNode]
    affected_edges: list[DependencyGraphEdge]
    impact_score: float


# ---- Repo-level dependency graph (inter-repo) ----


class RepoDependencyEdge(BaseModel):
    """An edge in the repo-level dependency graph."""

    model_config = CAMEL_CONFIG

    id: UUID
    source_repo_id: UUID
    target_repo_id: UUID
    dependency_type: str
    evidence: dict | None = None
    description: str | None = None
    confidence: float


class RepoGraphNode(BaseModel):
    """A node in the repo-level dependency graph."""

    model_config = CAMEL_CONFIG

    id: UUID
    name: str
    full_name: str
    language: str | None = None
    description: str | None = None


class RepoGraphResponse(BaseModel):
    """Response schema for the repo-level dependency graph."""

    model_config = CAMEL_CONFIG

    nodes: list[RepoGraphNode]
    edges: list[RepoDependencyEdge]


class AnalyzeDependenciesResponse(BaseModel):
    """Response from triggering dependency analysis."""

    message: str
    repos_analyzed: int
    dependencies_found: int
    steps: list[str] = []
