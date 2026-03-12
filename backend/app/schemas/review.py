"""Pydantic schemas for Review endpoints."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel

from app.schemas import CAMEL_CONFIG


class ReviewRead(BaseModel):
    """Schema for reading review data."""

    model_config = CAMEL_CONFIG

    id: UUID
    pr_id: UUID
    commit_sha: str
    status: str
    started_at: datetime | None = None
    completed_at: datetime | None = None
    summary: str | None = None
    overall_score: float | None = None
    risk_level: str | None = None
    token_usage: dict | None = None
    created_at: datetime
    updated_at: datetime


class ReviewFindingRead(BaseModel):
    """Schema for reading a single review finding."""

    model_config = CAMEL_CONFIG

    id: UUID
    review_id: UUID
    agent_type: str
    severity: str
    category: str
    title: str
    description: str | None = None
    file_path: str | None = None
    start_line: int | None = None
    end_line: int | None = None
    suggestion: str | None = None
    confidence: float | None = None
    created_at: datetime


class ReviewDetailRead(ReviewRead):
    """Review with nested findings."""

    findings: list[ReviewFindingRead] = []
