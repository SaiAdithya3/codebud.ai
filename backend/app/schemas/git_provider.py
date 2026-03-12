"""Pydantic schemas for git provider endpoints."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from app.schemas import CAMEL_CONFIG


class GitProviderCreate(BaseModel):
    """Request schema for creating a git provider connection.

    Admin provides OAuth app credentials (client_id, client_secret) obtained
    by registering an OAuth App on the provider. No access_token needed --
    that is obtained automatically via the OAuth installation flow.
    """

    provider_type: str  # gitea, github
    display_name: str
    base_url: str
    client_id: str | None = None
    client_secret: str | None = None
    webhook_secret: str | None = None


class GitProviderRead(BaseModel):
    """Response schema for reading a git provider."""

    model_config = CAMEL_CONFIG

    id: UUID
    org_id: UUID
    provider_type: str
    display_name: str
    base_url: str
    is_active: bool
    installation_status: str
    last_synced_at: datetime | None = None
    created_at: datetime


class GitProviderUpdate(BaseModel):
    """Request schema for updating a git provider."""

    display_name: str | None = None
    base_url: str | None = None
    is_active: bool | None = None


class GitProviderTestResponse(BaseModel):
    """Response schema for testing provider connectivity."""

    connected: bool
    version: str | None = None
    error: str | None = None


class GitProviderInstallResponse(BaseModel):
    """Response with OAuth authorization URL for installation."""

    authorize_url: str
    provider_id: str
