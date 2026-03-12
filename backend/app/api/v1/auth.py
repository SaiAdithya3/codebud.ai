"""Authentication routes: admin setup, email verification, login, JWT management."""

import logging
import secrets

from fastapi import APIRouter, Query
from jose import JWTError
from sqlalchemy import select

from app.api.deps import CurrentUser, DbSession
from app.core.auth import create_access_token, create_refresh_token, decode_token
from app.core.exceptions import AuthenticationError, AuthorizationError
from app.core.security import hash_password, verify_password
from app.models.organization import OrgMember, Organization
from app.models.user import User
from app.schemas.auth import (
    LoginRequest,
    RefreshRequest,
    ResendVerificationRequest,
    SetupRequest,
    SetupStatusResponse,
    TokenResponse,
    UserRead,
)
from app.config import settings
from app.services.email import email_service

logger = logging.getLogger(__name__)

router = APIRouter()


@router.get("/setup-status", response_model=SetupStatusResponse)
async def setup_status(db: DbSession) -> SetupStatusResponse:
    """Check whether the initial admin setup has been completed.

    Returns:
        Setup status and organization name if setup is done.
    """
    result = await db.execute(select(User).where(User.is_admin.is_(True)).limit(1))
    admin = result.scalar_one_or_none()

    if admin is None:
        return SetupStatusResponse(is_setup=False)

    # Find the admin's organization
    mem_result = await db.execute(
        select(Organization)
        .join(OrgMember, OrgMember.org_id == Organization.id)
        .where(OrgMember.user_id == admin.id)
        .limit(1)
    )
    org = mem_result.scalar_one_or_none()

    return SetupStatusResponse(
        is_setup=True,
        org_name=org.name if org else None,
    )


@router.post("/setup")
async def admin_setup(payload: SetupRequest, db: DbSession) -> dict:
    """First-time admin account setup.

    Creates the admin user, organization, and membership, then sends
    a verification email.

    Args:
        payload: Setup details (username, email, password, org_name).

    Returns:
        Success message prompting the user to verify their email.
    """
    # Guard: only allow setup if no admin exists yet
    result = await db.execute(select(User).where(User.is_admin.is_(True)).limit(1))
    existing_admin = result.scalar_one_or_none()
    if existing_admin is not None:
        raise AuthorizationError("Setup has already been completed")

    # Check email uniqueness
    email_result = await db.execute(select(User).where(User.email == payload.email).limit(1))
    if email_result.scalar_one_or_none() is not None:
        raise AuthenticationError("A user with this email already exists")

    # Create user
    verification_token = secrets.token_urlsafe(32)
    user = User(
        username=payload.username,
        email=payload.email,
        password_hash=hash_password(payload.password),
        is_admin=True,
        is_verified=False,
        verification_token=verification_token,
        is_active=True,
    )
    db.add(user)
    await db.flush()
    await db.refresh(user)

    # Create organization
    org = Organization(
        name=payload.org_name,
        description=payload.org_description,
    )
    db.add(org)
    await db.flush()
    await db.refresh(org)

    # Create membership
    membership = OrgMember(
        org_id=org.id,
        user_id=user.id,
        role="admin",
    )
    db.add(membership)
    await db.flush()

    # Send verification email
    sent = await email_service.send_verification_email(
        to=user.email,
        username=user.username,
        token=verification_token,
    )

    response: dict = {"message": "Account created. Check your email to verify."}
    if not sent and not settings.smtp_host:
        response["verificationLink"] = f"{settings.frontend_url}/auth/verify?token={verification_token}"
        response["message"] = (
            "Account created. SMTP is not configured — use the link below to verify your email."
        )
    return response


@router.get("/verify")
async def verify_email(db: DbSession, token: str = Query(...)) -> dict:
    """Verify a user's email address using the token from the verification email.

    Args:
        token: The verification token from the email link.

    Returns:
        Success message.
    """
    result = await db.execute(
        select(User).where(User.verification_token == token).limit(1)
    )
    user = result.scalar_one_or_none()

    if user is None:
        raise AuthenticationError("Invalid or expired verification token")

    user.is_verified = True
    user.verification_token = None
    await db.flush()

    # Send welcome email
    await email_service.send_welcome_email(to=user.email, username=user.username)

    return {"message": "Email verified. You can now log in."}


@router.post("/resend-verification")
async def resend_verification(payload: ResendVerificationRequest, db: DbSession) -> dict:
    """Resend the email verification link.

    Args:
        payload: Contains the user's email address.

    Returns:
        Success message (always returns success to avoid leaking account info).
    """
    result = await db.execute(select(User).where(User.email == payload.email).limit(1))
    user = result.scalar_one_or_none()

    response: dict = {"message": "If that email exists and is unverified, a new link has been sent."}
    if user is not None and not user.is_verified:
        new_token = secrets.token_urlsafe(32)
        user.verification_token = new_token
        await db.flush()

        sent = await email_service.send_verification_email(
            to=user.email,
            username=user.username,
            token=new_token,
        )
        if not sent and not settings.smtp_host:
            response["verificationLink"] = f"{settings.frontend_url}/auth/verify?token={new_token}"

    return response


@router.post("/login", response_model=TokenResponse)
async def login(payload: LoginRequest, db: DbSession) -> TokenResponse:
    """Authenticate with email and password.

    Args:
        payload: Login credentials (email, password).

    Returns:
        JWT access and refresh tokens plus user info.
    """
    result = await db.execute(select(User).where(User.email == payload.email).limit(1))
    user = result.scalar_one_or_none()

    if user is None or user.password_hash is None:
        raise AuthenticationError("Invalid email or password")

    if not verify_password(payload.password, user.password_hash):
        raise AuthenticationError("Invalid email or password")

    if not user.is_verified:
        raise AuthenticationError(
            "Email not verified. Please check your inbox or request a new verification link."
        )

    if not user.is_active:
        raise AuthenticationError("Account is deactivated")

    jwt_access = create_access_token(user.id)
    jwt_refresh = create_refresh_token(user.id)

    return TokenResponse(
        access_token=jwt_access,
        refresh_token=jwt_refresh,
        token_type="bearer",
        user=UserRead(
            id=str(user.id),
            username=user.username,
            email=user.email,
            avatar_url=user.avatar_url,
            is_admin=user.is_admin,
            is_verified=user.is_verified,
        ),
    )


@router.post("/refresh")
async def refresh_token(payload: RefreshRequest, db: DbSession) -> dict:
    """Refresh an expired JWT access token.

    Args:
        payload: Contains the refresh token.
        db: Database session.

    Returns:
        Dictionary with new access_token and token_type.
    """
    try:
        token_payload = decode_token(payload.refresh_token)
    except JWTError:
        raise AuthenticationError("Invalid or expired refresh token")

    if token_payload.get("type") != "refresh":
        raise AuthenticationError("Token is not a refresh token")

    user_id = token_payload.get("sub")
    if not user_id:
        raise AuthenticationError("Invalid token payload")

    from uuid import UUID

    result = await db.execute(select(User).where(User.id == UUID(user_id)))
    user = result.scalar_one_or_none()
    if user is None:
        raise AuthenticationError("User not found")

    new_access_token = create_access_token(user.id)
    return {
        "access_token": new_access_token,
        "token_type": "bearer",
    }


@router.get("/me")
async def get_current_user_info(current_user: CurrentUser, db: DbSession) -> dict:
    """Get the currently authenticated user's information.

    Args:
        current_user: The authenticated user from the JWT.
        db: Database session.

    Returns:
        User profile data including organizations.
    """
    result = await db.execute(
        select(Organization)
        .join(OrgMember, OrgMember.org_id == Organization.id)
        .where(OrgMember.user_id == current_user.id)
    )
    orgs = result.scalars().all()

    org_list = [
        {
            "id": str(org.id),
            "name": org.name,
            "gitea_id": org.gitea_id,
            "avatar_url": org.avatar_url,
            "description": org.description,
        }
        for org in orgs
    ]

    return {
        "id": str(current_user.id),
        "username": current_user.username,
        "email": current_user.email,
        "avatar_url": current_user.avatar_url,
        "is_admin": current_user.is_admin,
        "is_verified": current_user.is_verified,
        "is_active": current_user.is_active,
        "organizations": org_list,
    }
