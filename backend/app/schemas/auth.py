"""Pydantic schemas for authentication endpoints."""

from pydantic import BaseModel, ConfigDict, Field

from app.schemas import CAMEL_CONFIG


class UserRead(BaseModel):
    """Schema for reading user data."""

    model_config = CAMEL_CONFIG

    id: str
    username: str
    email: str
    avatar_url: str | None = None
    is_admin: bool = False
    is_verified: bool = False


class SetupStatusResponse(BaseModel):
    """Response schema for checking if initial setup is complete."""

    model_config = CAMEL_CONFIG

    is_setup: bool
    org_name: str | None = None


class SetupRequest(BaseModel):
    """Request schema for first-time admin setup."""

    model_config = ConfigDict(populate_by_name=True)

    username: str
    email: str
    password: str
    org_name: str = Field(alias="orgName")
    org_description: str | None = Field(default=None, alias="orgDescription")


class LoginRequest(BaseModel):
    """Request schema for email/password login."""

    email: str
    password: str


class TokenResponse(BaseModel):
    """Response schema for login / token exchange."""

    model_config = CAMEL_CONFIG

    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    user: UserRead


class VerifyEmailRequest(BaseModel):
    """Request schema for email verification (query-param based)."""

    token: str


class ResendVerificationRequest(BaseModel):
    """Request schema for resending a verification email."""

    email: str


class RefreshRequest(BaseModel):
    """Request schema for refreshing an access token."""

    refresh_token: str
