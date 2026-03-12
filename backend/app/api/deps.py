"""Dependency injection for FastAPI routes."""

from typing import Annotated
from uuid import UUID

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.config import settings
from app.core.auth import decode_token
from app.database import get_async_session
from app.models.organization import OrgMember
from app.models.user import User

# When auth is disabled, do not require Bearer header (auto_error=False)
bearer_scheme = HTTPBearer(auto_error=not settings.auth_disabled)


async def get_db() -> AsyncSession:  # type: ignore[misc]
    """Yield a database session.

    Yields:
        An async SQLAlchemy session.
    """
    async for session in get_async_session():
        yield session


async def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> User:
    """Extract and validate the current user from the JWT bearer token, or use first user when auth is disabled."""
    if settings.auth_disabled and credentials is None:
        # No token: return first user that has at least one org (so org-scoped routes work)
        result = await db.execute(
            select(User)
            .join(OrgMember, OrgMember.user_id == User.id)
            .order_by(User.id)
            .limit(1)
        )
        user = result.scalar_one_or_none()
        if user is None:
            # No user with org yet (e.g. before first setup) — return first user or raise
            fallback = await db.execute(select(User).order_by(User.id).limit(1))
            user = fallback.scalar_one_or_none()
        if user is None:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="No user in database. Complete setup first.",
            )
        return user

    if credentials is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token",
        )

    try:
        payload = decode_token(credentials.credentials)
        user_id = UUID(payload["sub"])
    except (JWTError, KeyError, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token",
        ) from exc

    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found",
        )
    return user


# Type aliases for dependency injection
DbSession = Annotated[AsyncSession, Depends(get_db)]
CurrentUser = Annotated[User, Depends(get_current_user)]
