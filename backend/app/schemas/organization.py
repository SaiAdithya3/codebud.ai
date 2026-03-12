"""Pydantic schemas for Organization endpoints."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel

from app.schemas import CAMEL_CONFIG


class OrganizationBase(BaseModel):
    """Base schema for organization data."""

    name: str
    description: str | None = None
    avatar_url: str | None = None


class OrganizationRead(OrganizationBase):
    """Schema for reading organization data."""

    model_config = CAMEL_CONFIG

    id: UUID
    gitea_id: int | None = None
    settings: dict | None = None
    indexed_at: str | None = None
    created_at: datetime
    updated_at: datetime


class OrganizationSettingsUpdate(BaseModel):
    """Schema for updating organization settings."""

    settings: dict


class OrgMemberRead(BaseModel):
    """Schema for reading organization member data."""

    model_config = CAMEL_CONFIG

    id: UUID
    org_id: UUID
    user_id: UUID
    role: str
    created_at: datetime


class OrganizationSyncResponse(BaseModel):
    """Response schema for triggering an organization sync."""

    message: str
    task_id: str | None = None
