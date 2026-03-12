"""Pydantic schemas for Pull Request endpoints."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel

from app.schemas import CAMEL_CONFIG


class PullRequestRead(BaseModel):
    """Schema for reading pull request data."""

    model_config = CAMEL_CONFIG

    id: UUID
    repo_id: UUID
    gitea_number: int
    title: str
    description: str | None = None
    author: str
    source_branch: str
    target_branch: str
    status: str
    diff_stats: dict | None = None
    complexity_score: float | None = None
    risk_score: float | None = None
    affected_entities: dict | None = None
    blast_radius: dict | None = None
    review_status: str = "pending"
    created_at: datetime
    updated_at: datetime


class PullRequestReviewTrigger(BaseModel):
    """Request schema to manually trigger a PR review."""

    commit_sha: str | None = None


class PullRequestReviewResponse(BaseModel):
    """Response schema for triggering a PR review."""

    model_config = CAMEL_CONFIG

    message: str
    review_id: UUID | None = None
    task_id: str | None = None
